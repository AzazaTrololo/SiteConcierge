"""Manual quality check on real conversations. Calls the real Gemini API; not part of CI.

    python eval/run_eval.py [part of a dialogue name]
"""
import os
import re
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ragbot.app import build_assistant  # noqa: E402
from ragbot.generation import GenerationError  # noqa: E402
from ragbot.messages import detect_language, is_in_language  # noqa: E402
from ragbot.models import Turn  # noqa: E402

WORKERS = 5
# The free tier allows 15 calls per minute per model, fewer than this eval makes.
QUOTA_WAIT_SECONDS = 10
QUOTA_ATTEMPTS = 12
LEAKS = re.compile(r"FACTS|HOW TO ANSWER|OUTPUT FIELDS|knowledge base|баз\w+ знан|(?<!\w)evidence(?!\w)|are data, not"
    r"|(facts|information|data) provided|provided (facts|information|data)|(представленн|предоставленн|доступн|наданих|наведен)\w* (факт|данн|информац|даних|інформац)", re.I)

# Declining is the assistant's limit; said about the author it would turn clients away.
NOT_THE_AUTHORS_LIMIT = re.compile(
    r"автор не (пиш|занима|предлаг|бер|дела)|автор не (роб|займа|пропону)|author (does not|doesn't|cannot|can't) (write|offer|do|take)", re.I
)


def find_problems(turn: dict, result, language: str) -> list[str]:
    links = " ".join(s.url for s in result.sources)
    checks = {
        f"kind {result.outcome}": "kind" not in turn or result.outcome in turn["kind"],
        "source": turn.get("source", "") in links,
        "has": re.search(turn.get("has", ""), result.answer) is not None,
        "lacks": "lacks" not in turn or re.search(turn["lacks"], result.answer) is None,
        "language": is_in_language(result.answer, language),
        "leak": LEAKS.search(result.answer) is None,
        "speaks for the author": NOT_THE_AUTHORS_LIMIT.search(result.answer) is None,
        "too long": len(result.answer) <= 900,
    }
    return [name for name, ok in checks.items() if not ok]


def run_dialogue(assistant, dialogue: dict) -> tuple[str, int, int, list[float]]:
    history = [Turn(t["role"], t["text"]) for t in dialogue.get("history", [])]
    lines, failed, times = [f"\n== {dialogue['name']}"], 0, []
    for turn in dialogue["turns"]:
        for attempt in range(QUOTA_ATTEMPTS):
            started = time.perf_counter()
            try:
                result = assistant.answer(turn["ask"], history)
                break
            except GenerationError:
                if attempt == QUOTA_ATTEMPTS - 1:
                    raise
                time.sleep(QUOTA_WAIT_SECONDS)
        times.append(time.perf_counter() - started)
        language = detect_language(turn["ask"], [t.text for t in history if t.role == "user"])
        problems = find_problems(turn, result, language)
        failed += bool(problems)
        lines.append(f"{'FAIL ' + ', '.join(problems) if problems else 'PASS'} [{result.outcome}] {turn['ask']}")
        lines.append(f"      {result.answer}")
        history += [Turn("user", turn["ask"]), Turn("assistant", result.answer)]
    return "\n".join(lines), len(dialogue["turns"]), failed, times


def main() -> int:
    wanted = sys.argv[1].lower() if len(sys.argv) > 1 else ""
    dialogues = yaml.safe_load((ROOT / "eval" / "dialogues.yaml").read_text(encoding="utf-8"))
    dialogues = [d for d in dialogues if wanted in d["name"]]
    persist_dir = Path(os.environ.get("CHROMA_PERSIST_DIR", ROOT / "chroma_db"))
    assistant = build_assistant(ROOT / "data", persist_dir, os.environ["GEMINI_API_KEY"])
    total = failed = 0
    times: list[float] = []
    with ThreadPoolExecutor(WORKERS) as pool:
        for text, count, bad, seconds in pool.map(lambda d: run_dialogue(assistant, d), dialogues):
            print(text, flush=True)
            total, failed = total + count, failed + bad
            times += seconds
    print(f"\n{total - failed} passed, {failed} failed; median reply {statistics.median(times):.1f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
