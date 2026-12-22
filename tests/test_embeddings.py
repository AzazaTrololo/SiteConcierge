import math
from types import SimpleNamespace

import pytest

from ragbot.embeddings import BATCH_SIZE, EmbeddingError, get_embedder, make_gemini_embedder


class FakeModels:
    def __init__(self, fail=False, drop=0):
        self.calls = []
        self.fail = fail
        self.drop = drop

    def embed_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": list(contents), "config": config})
        if self.fail:
            raise RuntimeError("boom")
        n = len(contents) - self.drop
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[3.0, 4.0, 0.0]) for _ in range(n)]
        )


def make_client(**kw):
    models = FakeModels(**kw)
    return SimpleNamespace(models=models), models


def test_batches_texts_in_groups_of_batch_size():
    client, models = make_client()
    embed = make_gemini_embedder(client, "RETRIEVAL_DOCUMENT")

    out = embed([f"t{i}" for i in range(250)])

    assert BATCH_SIZE == 100
    assert [len(c["contents"]) for c in models.calls] == [100, 100, 50]
    assert len(out) == 250


def test_passes_model_task_type_and_dimensions():
    client, models = make_client()
    embed = make_gemini_embedder(client, "RETRIEVAL_QUERY")

    embed(["hi"])

    call = models.calls[0]
    assert call["model"] == "gemini-embedding-001"
    assert call["config"] == {"task_type": "RETRIEVAL_QUERY", "output_dimensionality": 768}


def test_custom_model_and_dimensions():
    client, models = make_client()
    embed = make_gemini_embedder(client, "X", model="m", dimensions=5)

    embed(["hi"])

    assert models.calls[0]["model"] == "m"
    assert models.calls[0]["config"]["output_dimensionality"] == 5


def test_vectors_are_unit_length_plain_floats():
    client, _ = make_client()
    embed = make_gemini_embedder(client, "RETRIEVAL_DOCUMENT")

    (vec,) = embed(["hi"])

    assert isinstance(vec, list) and all(type(x) is float for x in vec)
    assert math.isclose(math.sqrt(sum(x * x for x in vec)), 1.0)
    assert vec == pytest.approx([0.6, 0.8, 0.0])


def test_empty_input_makes_no_call():
    client, models = make_client()

    assert make_gemini_embedder(client, "RETRIEVAL_DOCUMENT")([]) == []
    assert models.calls == []


def test_client_exception_becomes_embedding_error():
    client, _ = make_client(fail=True)

    with pytest.raises(EmbeddingError) as info:
        make_gemini_embedder(client, "RETRIEVAL_DOCUMENT")(["hi"])

    assert isinstance(info.value.__cause__, RuntimeError)


def test_count_mismatch_becomes_embedding_error():
    client, _ = make_client(drop=1)

    with pytest.raises(EmbeddingError):
        make_gemini_embedder(client, "RETRIEVAL_DOCUMENT")(["a", "b"])


def test_get_embedder_raises_embedding_error_when_key_is_missing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    get_embedder.cache_clear()

    with pytest.raises(EmbeddingError, match="GEMINI_API_KEY"):
        get_embedder("RETRIEVAL_QUERY")


def test_get_embedder_sets_a_timeout(monkeypatch):
    import google.genai

    seen = {}
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(google.genai, "Client", lambda **kw: seen.update(kw))
    get_embedder.cache_clear()

    get_embedder("RETRIEVAL_QUERY")
    get_embedder.cache_clear()

    assert seen["http_options"].timeout == 10_000
