from pathlib import Path

import chromadb
from chromadb.config import Settings

COLLECTION_NAME = "ragbot"


def get_client(persist_dir: Path) -> chromadb.ClientAPI:
    return chromadb.PersistentClient(
        path=str(persist_dir), settings=Settings(anonymized_telemetry=False)
    )
