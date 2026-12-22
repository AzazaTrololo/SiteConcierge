from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    text: str
    source: str
    chunk_index: int


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    source: str
    score: float


@dataclass(frozen=True)
class Turn:
    role: str  # "user" or "assistant"
    text: str
