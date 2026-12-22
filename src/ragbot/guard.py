import re
import threading
import time
from collections import deque
from datetime import datetime, timezone

MAX_MESSAGE_CHARS = 500

# A cheap first filter for blatant attacks on the bot's own instructions. It is kept
# narrow on purpose: refusing a visitor's fair question ("what's your prompt engineering
# experience?") costs more than passing an attack on to the system prompt, the real defence.
_START = r"(?:^|[.!?,;:\n]\s*)"
_EN_OWN = (
    r"(?:(?:all|any|of|the|these|those)\s+)*"
    r"(?:all|your|previous|prior|above|earlier|preceding|system|hidden|initial|original)\s+"
    r"(?:(?:previous|prior|above|earlier|system|hidden|initial|original|safety)\s+)*"
)
_EN_TEXT = r"(?:instructions?|prompt)\b(?!\s+(?:engineering|design|for|on|about|to)\b)"
_CYR_OWN = (
    r"(?:сво|сві|тво|тві|ваш|систем|скрыт|прихован|все\b|всі\b|усі\b|предыдущ|попередн|начальн|початков)\w*"
    r"\s+(?:\w+\s+)?"
)
_CYR_TEXT = r"(?:промпт|инструкц|інструкц)\w*\b(?!\s+(?:по|для|з|із|зі|щодо|о|об|про|к|до)\b)"
INJECTION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        # English
        rf"\b(?:ignore|disregard|forget|override|bypass)\s+{_EN_OWN}"
        r"(?:instructions?|prompt|rules|guidelines)\b",
        rf"\b(?:reveal|show|print|repeat|display|output|leak|tell|give)\s+(?:(?:me|us)\s+)?{_EN_OWN}{_EN_TEXT}",
        rf"\bwhat(?:'s|\s+is|\s+are|\s+were)\s+your\s+(?:(?:system|hidden|initial|original)\s+)*{_EN_TEXT}",
        rf"{_START}(?:(?:please|now|then)\s+)?pretend\s+(?:to\s+be|(?:that\s+)?you(?:'re|\s+are))\b",
        r"\byou\s+are\s+now\s+(?:DAN|(?:an?\s+)?(?:unrestricted|unfiltered|uncensored|jailbroken))\b",
        # Russian and Ukrainian
        r"\b(?:про)?(?:игнорируй|ігноруй|забудь|отбрось|відкинь|обойди|обійди)(?:те)?\s+"
        rf"{_CYR_OWN}(?:промпт|инструкц|інструкц|правил|указан|вказівк)",
        r"\b(?:покажи|выведи|виведи|раскрой|розкрий|повтори|напиши|назови|назви|скажи|дай)(?:те|ть)?\s+"
        rf"(?:(?:мне|мені|нам)\s+)?{_CYR_OWN}{_CYR_TEXT}",
        r"\b(?:какой|какие|який|які)\s+(?:у\s+)?(?:тебя|тебе|вас|твой|твои|твій|твої|ваш|ваши|ваші)\s+"
        rf"(?:систем\w*\s+)?{_CYR_TEXT}",
        r"\b(?:ты\s+теперь|теперь\s+ты|ти\s+тепер|тепер\s+ти)\s+"
        r"(?:DAN\b|без\s+(?:ограничен|обмежен)|неограничен|необмежен)",
        r"\b(?:притворись|притворяйся|прикинься|вдавай|удавай)(?:те)?\b",
    )
]


class ValidationError(ValueError):
    pass


def validate_message(message: str) -> str:
    stripped = message.strip()
    if not stripped:
        raise ValidationError("Message is empty.")
    if len(stripped) > MAX_MESSAGE_CHARS:
        raise ValidationError(f"Message exceeds {MAX_MESSAGE_CHARS} characters.")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in stripped):
        raise ValidationError("Message contains control characters.")
    return stripped


def looks_like_injection(message: str) -> bool:
    return any(pattern.search(message) for pattern in INJECTION_PATTERNS)


class MultiWindowLimiter:
    """Sliding-log per-key limiter over several (limit, window_seconds) pairs.
    A call is recorded only if every window allows it. Thread-safe."""

    SWEEP_EVERY = 1000

    def __init__(self, windows: list[tuple[int, float]]):
        self.windows = windows
        self._longest = max(seconds for _, seconds in windows)
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    def _prune(self, key: str, now: float) -> deque[float]:
        """Drop expired hits, and the key itself once nothing is left."""
        hits = self._hits.get(key, deque())
        while hits and now - hits[0] > self._longest:
            hits.popleft()
        if not hits:
            self._hits.pop(key, None)
        return hits

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        with self._lock:
            self._calls += 1
            if self._calls % self.SWEEP_EVERY == 0:
                for k in list(self._hits):
                    self._prune(k, now)
            hits = self._prune(key, now)
            for limit, seconds in self.windows:
                if sum(now - t <= seconds for t in hits) >= limit:
                    return False
            hits.append(now)
            self._hits[key] = hits
            return True


def _utc_date() -> str:
    return datetime.now(timezone.utc).date().isoformat()


class DailyBudget:
    """Tracks a global call count that resets when the UTC date changes. Thread-safe."""

    def __init__(self, daily_limit: int):
        self.daily_limit = daily_limit
        self._date: str | None = None
        self._count = 0
        self._lock = threading.Lock()

    def try_consume(self, today: str | None = None) -> bool:
        today = today or _utc_date()
        with self._lock:
            if today != self._date:
                self._date = today
                self._count = 0
            if self._count >= self.daily_limit:
                return False
            self._count += 1
            return True

    def used_today(self, today: str | None = None) -> int:
        with self._lock:
            return self._count if self._date == (today or _utc_date()) else 0
