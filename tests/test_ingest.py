from ragbot.ingest import build_collection, chunk_markdown, load_markdown_files
from ragbot.store import COLLECTION_NAME, get_client


def fake_embed(texts: list[str]) -> list[list[float]]:
    return [[float(i), 0.0, 0.0] for i, _ in enumerate(texts)]


def test_chunk_markdown_splits_on_headings():
    text = (
        "# Title\n\nIntro text.\n\n"
        "## Section A\n\nSome content about A.\n\n"
        "## Section B\n\nContent B."
    )
    chunks = chunk_markdown(text, source="about.md")
    assert all(c.source == "about.md" for c in chunks)
    assert any("Section A" in c.text for c in chunks)
    assert any("Section B" in c.text for c in chunks)


def test_chunk_markdown_splits_long_section_by_paragraph():
    paragraphs = [f"Paragraph {i} with some words here to add length." for i in range(10)]
    long_section = "# Title\n\n" + "\n\n".join(paragraphs)

    chunks = chunk_markdown(long_section, source="about.md", max_chars=150)

    assert len(chunks) > 1
    joined = " ".join(c.text for c in chunks)
    for i in range(10):
        assert f"Paragraph {i}" in joined
    assert all(len(c.text) <= 300 for c in chunks)  # generous: a single oversized paragraph is kept whole


def test_load_markdown_files_reads_about_and_articles(tmp_path):
    (tmp_path / "about.md").write_text("# About\n\nBio text.", encoding="utf-8")
    articles_dir = tmp_path / "articles"
    articles_dir.mkdir()
    (articles_dir / "post-one.md").write_text("# Post One\n\nBody.", encoding="utf-8")

    files = load_markdown_files(tmp_path)

    sources = {source for source, _ in files}
    assert "about.md" in sources
    assert "articles/post-one.md" in sources


def test_build_collection_indexes_all_chunks(tmp_path):
    (tmp_path / "about.md").write_text(
        "# About\n\nBio text about automation.", encoding="utf-8"
    )
    persist_dir = tmp_path / "chroma_db"

    build_collection(data_dir=tmp_path, persist_dir=persist_dir, embed=fake_embed)

    collection = get_client(persist_dir).get_collection(COLLECTION_NAME)
    assert collection.count() == 1


def test_build_collection_embedding_failure_keeps_existing_collection(tmp_path):
    import pytest

    (tmp_path / "about.md").write_text("# About\n\nBio text about automation.", encoding="utf-8")
    persist_dir = tmp_path / "chroma_db"
    build_collection(data_dir=tmp_path, persist_dir=persist_dir, embed=fake_embed)

    def failing_embed(texts):
        raise RuntimeError("embedding API down")

    with pytest.raises(RuntimeError):
        build_collection(data_dir=tmp_path, persist_dir=persist_dir, embed=failing_embed)

    collection = get_client(persist_dir).get_collection(COLLECTION_NAME)
    assert collection.count() == 1
