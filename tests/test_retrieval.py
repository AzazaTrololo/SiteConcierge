import uuid

import chromadb

from ragbot.models import RetrievedChunk
from ragbot.retrieval import retrieve


def fake_embed(texts: list[str]) -> list[list[float]]:
    return [[1.0, 0.0, 0.0] for _ in texts]


def make_populated_collection():
    client = chromadb.EphemeralClient()
    collection = client.create_collection(str(uuid.uuid4()), metadata={"hnsw:space": "cosine"})
    collection.add(
        ids=["about.md:0", "articles/building-an-antidetect-browser.md:0"],
        documents=[
            "Experience with Chromium patches.",
            "WebRTC leaks past a SOCKS5 proxy.",
        ],
        metadatas=[
            {"source": "about.md"},
            {"source": "articles/building-an-antidetect-browser.md"},
        ],
        embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
    )
    return collection


def test_retrieve_returns_closest_chunk_first():
    collection = make_populated_collection()

    results = retrieve("chromium patches", collection, embed=fake_embed, k=2)

    assert isinstance(results[0], RetrievedChunk)
    assert results[0].source == "about.md"
    assert results[0].score > results[1].score


def test_retrieve_respects_k():
    collection = make_populated_collection()

    results = retrieve("chromium patches", collection, embed=fake_embed, k=1)

    assert len(results) == 1
