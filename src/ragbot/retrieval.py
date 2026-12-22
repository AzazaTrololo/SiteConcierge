from pathlib import Path

from .embeddings import EmbedFn, get_embedder
from .models import RetrievedChunk
from .store import COLLECTION_NAME, get_client


def get_collection(persist_dir: Path, collection_name: str = COLLECTION_NAME):
    return get_client(persist_dir).get_collection(collection_name)


def retrieve(
    query: str,
    collection,
    embed: EmbedFn | None = None,
    k: int = 4,
) -> list[RetrievedChunk]:
    embed = embed or get_embedder("RETRIEVAL_QUERY")
    query_embedding = embed([query])[0]
    result = collection.query(query_embeddings=[query_embedding], n_results=k)

    chunks: list[RetrievedChunk] = []
    docs = result["documents"][0]
    metas = result["metadatas"][0]
    dists = result["distances"][0]
    for doc, meta, dist in zip(docs, metas, dists):
        chunks.append(RetrievedChunk(text=doc, source=meta["source"], score=1 - dist))
    return chunks
