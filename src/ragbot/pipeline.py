"""One visitor message in, one checked reply out."""
import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from .generation import LANGUAGE_NAMES, GeminiClient, Reply, build_prompt, generate_reply
from .guard import looks_like_injection
from .knowledge import Knowledge, Source
from .messages import BUDGET, FALLBACK, REFUSAL, detect_language, is_in_language, small_talk_reply
from .models import Turn
from .topics import suggestions, topic_of

logger = logging.getLogger(__name__)

MAX_HISTORY_TURNS = 6
MAX_HISTORY_CHARS = 1000
# Models garble numbers they spell out: "Chrome 159" once became "the forty-ninth version".
_NUMBER_WORDS = re.compile(
    r"\b(?:двадцат|тридцат|сорок|п[ія]т[ьи]?десят|шест[ьи]десят|сем[ьи]десят|вос[ье]м[ьи]десят|девяност|сотн|сто\b"
    r"|двадцят|тридцят|п['’]ятдесят|шістдесят|сімдесят|вісімдесят|дев['’]яност"
    r"|twent[yi]|thirt[yi]|fort[yi]|fift[yi]|sixt[yi]|sevent[yi]|eight[yi]|ninet[yi]|hundred)",
    re.IGNORECASE,
)


@dataclass
class ChatResult:
    answer: str
    # small_talk / refused / budget / unverified, or the kind of the model's reply
    outcome: str
    sources: list[Source] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


def trim_history(history: list[Turn]) -> list[Turn]:
    """The last few turns, each cut to a sane length. Gemini wants a user turn first."""
    turns = [Turn(t.role, t.text[:MAX_HISTORY_CHARS]) for t in history if t.text.strip()]
    turns = turns[-MAX_HISTORY_TURNS:]
    while turns and turns[0].role != "user":
        turns.pop(0)
    return turns


def find_problem(reply: Reply, knowledge: Knowledge, language: str, asked: str = "") -> str | None:
    if not is_in_language(reply.answer, language):
        return "wrong language"
    if reply.kind == "site" and not reply.evidence:
        return "no evidence"
    if any(knowledge.find_quote(quote) is None for quote in reply.evidence):
        return "evidence is not in the facts"
    if reply.kind == "site":
        if _NUMBER_WORDS.search(reply.answer):
            return "a number is spelled out, write it in digits"
        known = set(re.findall(r"\d+", f"{knowledge.full_text()} {asked}"))
        if any(number not in known for number in re.findall(r"\d{2,}", reply.answer)):
            return "a number is not in the facts"
    return None


class Assistant:
    def __init__(
        self,
        knowledge: Knowledge,
        client: GeminiClient,
        select_facts: Callable[[str], str] | None = None,
    ):
        """`select_facts` narrows the facts for a query; by default the model gets all of them."""
        self._knowledge = knowledge
        self._client = client
        self._select_facts = select_facts
        # Answers to our own buttons: they never change until the next deploy.
        self._cache: dict[tuple[str, str], ChatResult] = {}

    def answer(
        self, question: str, history: list[Turn] | None = None, budget_check: Callable[[], bool] | None = None
    ) -> ChatResult:
        history = trim_history(history or [])
        asked = [t.text for t in history if t.role == "user"]
        language = detect_language(question, asked)

        def finish(
            answer: str, outcome: str, picked: Sequence[str] = (), sources: Sequence[Source] = ()
        ) -> ChatResult:
            return ChatResult(answer, outcome, list(sources), suggestions(list(picked), [*asked, question], language))

        if looks_like_injection(question):
            return finish(REFUSAL[language], "refused")
        # Mid-conversation the model reacts better than a canned line.
        if not history and (reply := small_talk_reply(question)) is not None:
            return finish(reply, "small_talk")

        topic = topic_of(question)
        if topic and (cached := self._cache.get((topic, language))):
            return ChatResult(
                cached.answer, cached.outcome, cached.sources, suggestions([], [*asked, question], language)
            )
        if budget_check is not None and not budget_check():
            return finish(BUDGET[language], "budget")

        # A button is a complete question; without history its answer can be cached for everyone.
        turns = [*([] if topic else history), Turn("user", question)]
        checked = self._ask(turns, language)
        if checked is None:
            return finish(FALLBACK[language], "unverified")
        names = dict.fromkeys(self._knowledge.find_quote(quote) for quote in checked.evidence)
        result = finish(
            checked.answer, checked.kind, checked.next, [self._knowledge.source(n) for n in names if n]
        )
        if topic and checked.kind == "site":
            self._cache[(topic, language)] = result
        return result

    def _ask(self, turns: list[Turn], language: str) -> Reply | None:
        if self._select_facts is None:
            facts = self._knowledge.full_text()
        else:
            facts = self._select_facts("\n".join(t.text for t in turns[-3:] if t.role == "user"))
        prompt = build_prompt(facts, language)
        reminded = [*turns[:-1], Turn("user", f"{turns[-1].text}\n\n(Answer in {LANGUAGE_NAMES[language]}.)")]
        # After a change of language the model tends to stay with the earlier one.
        if any(not is_in_language(t.text, language) for t in turns[:-1]):
            turns = reminded
        reply = generate_reply(self._client, prompt, turns)
        asked = " ".join(t.text for t in turns if t.role == "user")
        problem = find_problem(reply, self._knowledge, language, asked)
        if problem is None:
            return reply
        logger.info("Reply rejected (%s), asking again", problem)
        reply = generate_reply(self._client, f"{prompt}\n\nYour previous draft was rejected: {problem}.", reminded)
        return reply if find_problem(reply, self._knowledge, language, asked) is None else None
