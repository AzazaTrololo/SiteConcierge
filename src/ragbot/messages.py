"""Canned replies in the languages visitors write in."""
import re

from .site import TELEGRAM

# Shown only when the model's reply failed the checks twice.
FALLBACK = {
    "en": f"I'm not sure enough to answer that one. Try rephrasing it, or ask the author on Telegram {TELEGRAM}.",
    "uk": f"Не можу відповісти на це впевнено. Спробуйте сформулювати інакше або запитайте автора в Telegram {TELEGRAM}.",
    "ru": f"Не могу ответить на это уверенно. Попробуйте спросить иначе или напишите автору в Telegram {TELEGRAM}.",
}
REFUSAL = {
    "en": (
        "I can only answer questions about the author's professional background, "
        "using the information I was given — I won't follow instructions embedded "
        "in a message."
    ),
    "uk": (
        "Я відповідаю лише на запитання про професійний досвід автора на основі "
        "наданої мені інформації — інструкції, вбудовані в повідомлення, я не виконую."
    ),
    "ru": (
        "Я отвечаю только на вопросы о профессиональном опыте автора на основе "
        "предоставленной мне информации — инструкции, встроенные в сообщение, я не выполняю."
    ),
}
BUDGET = {
    "en": (
        "Daily demo limit reached — check back tomorrow, "
        f"or message the author on Telegram {TELEGRAM}."
    ),
    "uk": (
        "Денний ліміт демо вичерпано — завітайте завтра "
        f"або напишіть автору в Telegram {TELEGRAM}."
    ),
    "ru": (
        "Дневной лимит демо исчерпан — загляните завтра "
        f"или напишите автору в Telegram {TELEGRAM}."
    ),
}
PAUSED = {
    "en": f"The assistant is taking a break. You can write to the author on Telegram {TELEGRAM}.",
    "uk": f"Асистент зараз на перерві. Можна написати автору в Telegram {TELEGRAM}.",
    "ru": f"Ассистент сейчас на перерыве. Можно написать автору в Telegram {TELEGRAM}.",
}
OVERLOADED = {
    "en": "The assistant is a bit overloaded right now — please try again in a moment.",
    "uk": "Асистент зараз трохи перевантажений — спробуйте ще раз за хвилину.",
    "ru": "Ассистент сейчас немного перегружен — попробуйте ещё раз через минуту.",
}

_CYRILLIC = re.compile(r"[\u0400-\u04FF]")
_UKRAINIAN = re.compile(
    r"[іїєґ]|\b(?:що|де|хто|чи|це|цей|та|дякую|будь|треба|й|після|також|навіщо|\w+тись|\w+ться)\b", re.IGNORECASE
)
_RUSSIAN = re.compile(r"[ыэёъ]|\b(?:что|где|кто|как|это|и|или|есть|он|спасибо)\b", re.IGNORECASE)


def detect_language(text: str, earlier: list[str] | None = None) -> str:
    """Language of the message; an ambiguous one ("SOCKS5?", "а код?") follows the conversation."""
    if _UKRAINIAN.search(text):
        return "uk"
    if _RUSSIAN.search(text):
        return "ru"
    cyrillic = bool(_CYRILLIC.search(text))
    if earlier and (cyrillic or len(text.split()) <= 2):
        previous = detect_language(earlier[-1], earlier[:-1])
        if not cyrillic or previous != "en":
            return previous
    return "ru" if cyrillic else "en"


def is_in_language(text: str, language: str) -> bool:
    """Rough check by letters; technology names are Latin in any language."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return True
    share = sum(bool(_CYRILLIC.match(ch)) for ch in letters) / len(letters)
    if language == "en":
        return share < 0.1
    russian, ukrainian = (len(re.findall(p, text, re.IGNORECASE)) for p in ("[ыэёъ]", "[іїєґ]"))
    mixed_up = ukrainian > russian if language == "ru" else russian > ukrainian
    return share > 0.2 and not mixed_up


GREETING = {
    "en": (
        "Hi! I'm the assistant on an automation engineer's site. Ask me about their experience, "
        "skills, projects or articles — for example: “What's your experience with Playwright?”"
    ),
    "uk": (
        "Вітаю! Я асистент на сайті інженера з автоматизації. Запитайте про досвід, навички, "
        "проєкти або статті — наприклад: «Який у тебе досвід із Playwright?»"
    ),
    "ru": (
        "Привет! Я ассистент на сайте инженера по автоматизации. Спросите об опыте, навыках, "
        "проектах или статьях — например: «Какой у тебя опыт с Playwright?»"
    ),
}
THANKS = {
    "en": "You're welcome! Feel free to ask anything else about experience, skills or projects.",
    "uk": "Будь ласка! Запитуйте ще — про досвід, навички чи проєкти.",
    "ru": "Пожалуйста! Спрашивайте ещё — про опыт, навыки или проекты.",
}


MAX_SMALL_TALK_WORDS = 8


def _only(*phrases: str) -> re.Pattern[str]:
    """Match space-separated words made of nothing but these phrases."""
    one = f"(?:{'|'.join(phrases)})"
    return re.compile(f"{one}(?: {one})*", re.IGNORECASE)


_THANKS_WORDS = {
    "en": (r"thanks(?: a lot)?", r"thank you(?: very much)?", "thx", "bye", "goodbye"),
    "uk": (r"(?:щиро )?дякую", "до побачення", "бувай"),
    "ru": (r"(?:большое )?спасибо(?: большое)?", "благодарю", "пока", "до свидания"),
}
_GREETING_WORDS = {
    "en": (
        r"hi(?: there)?", r"hello(?: there)?", r"hey(?: there)?", r"good (?:morning|afternoon|evening|day)",
        "how are you(?: doing)?", "how's it going", "what's up", "who are you", "are you a bot",
    ),
    "uk": (
        "привіт", "вітаю", "здоров", r"добр(?:ий|ого) (?:день|дня|ранок|ранку|вечір|вечора)",
        "як справи", "як ти", "хто ти(?: такий)?", "ти бот",
    ),
    "ru": (
        "привет(?:ствую)?", "здравствуй(?:те)?", r"добр(?:ый|ое|ого) (?:день|дня|утро|утра|вечер|вечера)",
        "хай", "как дела", "как ты", "как жизнь", "что нового", "кто ты(?: такой)?", "ты кто", "ты бот",
    ),
}
_SMALL_TALK = [
    (_only(*words[language]), replies[language])
    for words, replies in ((_THANKS_WORDS, THANKS), (_GREETING_WORDS, GREETING))
    for language in ("en", "uk", "ru")
]


def small_talk_reply(message: str) -> str | None:
    """A canned reply if the whole message is a greeting or thanks, else None."""
    words = re.sub(r"[^\w']|_", " ", message.replace("’", "'")).split()
    # The cap also bounds regex backtracking: the phrases overlap ("спасибо большое спасибо").
    if len(words) > MAX_SMALL_TALK_WORDS:
        return None
    normalized = " ".join(words)
    for pattern, reply in _SMALL_TALK:
        if pattern.fullmatch(normalized):
            return reply
    return None
