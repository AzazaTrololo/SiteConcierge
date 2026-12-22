import math
import os
from functools import lru_cache
from typing import Callable

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
BATCH_SIZE = 100
REQUEST_TIMEOUT_MS = 10_000
EmbedFn = Callable[[list[str]], list[list[float]]]


class EmbeddingError(Exception):
    """Raised when the embedding API call fails or returns unexpected data."""


def _normalize(values) -> list[float]:
    vec = [float(x) for x in values]
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm else vec


def make_gemini_embedder(
    client,
    task_type: str,
    model: str = EMBEDDING_MODEL,
    dimensions: int = EMBEDDING_DIMENSIONS,
) -> EmbedFn:
    def embed(texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start : start + BATCH_SIZE]
            try:
                result = client.models.embed_content(
                    model=model,
                    contents=batch,
                    config={"task_type": task_type, "output_dimensionality": dimensions},
                )
                embeddings = result.embeddings
                if embeddings is None or len(embeddings) != len(batch):
                    raise EmbeddingError(
                        f"Expected {len(batch)} embeddings, got "
                        f"{0 if embeddings is None else len(embeddings)}."
                    )
                # Google recommends normalizing embeddings below 3072 dimensions.
                vectors.extend(_normalize(e.values) for e in embeddings)
            except EmbeddingError:
                raise
            except Exception as exc:
                raise EmbeddingError(f"Embedding request failed: {exc}") from exc
        return vectors

    return embed


@lru_cache(maxsize=None)
def get_embedder(task_type: str = "RETRIEVAL_DOCUMENT") -> EmbedFn:
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise EmbeddingError("GEMINI_API_KEY is not set.")
    client = genai.Client(
        api_key=api_key, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS)
    )
    return make_gemini_embedder(client, task_type)
