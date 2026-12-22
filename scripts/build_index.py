"""Build (or rebuild) the Chroma index. Needed only when data/ is too big for the prompt."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ragbot.embeddings import get_embedder  # noqa: E402
from ragbot.ingest import build_collection  # noqa: E402
from ragbot.knowledge import Knowledge  # noqa: E402
from ragbot.retrieval import get_collection  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    if Knowledge.load(ROOT / "data").fits_in_prompt:
        print("data/ fits in the prompt: no index needed")
        sys.exit()
    persist_dir = Path(os.environ.get("CHROMA_PERSIST_DIR", ROOT / "chroma_db"))
    build_collection(data_dir=ROOT / "data", persist_dir=persist_dir, embed=get_embedder("RETRIEVAL_DOCUMENT"))
    print(f"Index built at {persist_dir}: {get_collection(persist_dir).count()} chunks")
