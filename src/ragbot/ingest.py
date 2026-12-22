from pathlib import Path

from .embeddings import EmbedFn
from .models import Chunk


def split_sections(text: str) -> list[str]:
    """Split markdown text into sections, each starting at a heading line."""
    lines = text.splitlines()
    sections: list[str] = []
    current: list[str] = []
    for line in lines:
        if line.startswith("#") and current:
            sections.append("\n".join(current).strip())
            current = [line]
        else:
            current.append(line)
    if current:
        sections.append("\n".join(current).strip())
    return [s for s in sections if s]


def split_long_section(section: str, max_chars: int) -> list[str]:
    if len(section) <= max_chars:
        return [section]
    paragraphs = [p for p in section.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for paragraph in paragraphs:
        candidate = f"{buf}\n\n{paragraph}" if buf else paragraph
        if len(candidate) > max_chars and buf:
            chunks.append(buf)
            buf = paragraph
        else:
            buf = candidate
    if buf:
        chunks.append(buf)
    return chunks


def chunk_markdown(text: str, source: str, max_chars: int = 1200) -> list[Chunk]:
    chunks: list[Chunk] = []
    idx = 0
    for section in split_sections(text):
        for piece in split_long_section(section, max_chars):
            chunks.append(Chunk(text=piece, source=source, chunk_index=idx))
            idx += 1
    return chunks


def load_markdown_files(data_dir: Path) -> list[tuple[str, str]]:
    """Return (relative_source_path, text) for about.md and every file
    under articles/*.md, using forward slashes in the source path."""
    files = [data_dir / "about.md", *sorted((data_dir / "articles").glob("*.md"))]
    result = []
    for path in files:
        if not path.exists():
            continue
        relative = path.relative_to(data_dir).as_posix()
        result.append((relative, path.read_text(encoding="utf-8")))
    return result


def build_collection(
    data_dir: Path,
    persist_dir: Path,
    embed: EmbedFn,
    collection_name: str | None = None,
) -> None:
    # Imported here so that reading the markdown files does not load chromadb.
    from .store import COLLECTION_NAME, get_client

    collection_name = collection_name or COLLECTION_NAME
    all_chunks: list[Chunk] = []
    for source, text in load_markdown_files(data_dir):
        all_chunks.extend(chunk_markdown(text, source))

    # Embed everything first: a failure here must leave an existing collection untouched.
    embeddings = embed([c.text for c in all_chunks]) if all_chunks else []

    client = get_client(persist_dir)
    try:
        client.delete_collection(collection_name)
    except Exception:
        pass
    collection = client.create_collection(collection_name, metadata={"hnsw:space": "cosine"})

    if not all_chunks:
        return

    collection.add(
        ids=[f"{c.source}:{c.chunk_index}" for c in all_chunks],
        documents=[c.text for c in all_chunks],
        metadatas=[{"source": c.source} for c in all_chunks],
        embeddings=embeddings,
    )
