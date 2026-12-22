import time

import pytest

from ragbot.messages import (
    BUDGET,
    FALLBACK,
    OVERLOADED,
    PAUSED,
    REFUSAL,
    detect_language,
    is_in_language,
    small_talk_reply,
)


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("What do you do?", "en"),
        ("Який у тебе досвід?", "uk"),
        ("ҐРУНТ", "uk"),
        ("Какой у тебя опыт?", "ru"),
        ("Расскажи про Playwright", "ru"),
        ("123 ???", "en"),
        ("де подивитись код?", "uk"),
        ("долго его делал?", "ru"),
        ("¿Qué haces?", "en"),
    ],
)
def test_detect_language(text, language):
    assert detect_language(text) == language


@pytest.mark.parametrize("texts", [FALLBACK, REFUSAL, BUDGET, OVERLOADED, PAUSED])
def test_every_canned_text_has_all_languages(texts):
    assert set(texts) == {"en", "uk", "ru"}
    assert len(set(texts.values())) == 3


@pytest.mark.parametrize(
    ("message", "start"),
    [
        ("привет", "Привет!"),
        ("Привет, как дела?", "Привет!"),
        ("как дела", "Привет!"),
        ("Добрый день!", "Привет!"),
        ("кто ты?", "Привет!"),
        ("спасибо 🙂", "Пожалуйста!"),
        ("Привіт!", "Вітаю!"),
        ("як справи", "Вітаю!"),
        ("Добрий день", "Вітаю!"),
        ("дякую", "Будь ласка!"),
        ("Hi", "Hi!"),
        ("Hello there, how are you?", "Hi!"),
        ("Who are you?", "Hi!"),
        ("thanks!", "You're welcome!"),
    ],
)
def test_small_talk_gets_a_friendly_reply_in_the_same_language(message, start):
    assert small_talk_reply(message).startswith(start)


@pytest.mark.parametrize(
    "message",
    [
        "Привет, какой у тебя опыт с Playwright?",
        "как дела с iOS-фермой?",
        "Hi, do you know Kubernetes?",
        "How are you handling proxies?",
        "Що ти вмієш?",
        "history",
        "???",
    ],
)
def test_real_questions_are_not_small_talk(message):
    assert small_talk_reply(message) is None


@pytest.mark.parametrize("unit", ["спасибо большое ", "hi there ", "привет", "! ", "_"])
def test_long_repetitive_messages_are_rejected_quickly(unit):
    message = (unit * 500)[:498] + "xq"

    started = time.perf_counter()
    assert small_talk_reply(message) is None
    assert time.perf_counter() - started < 0.1


@pytest.mark.parametrize(
    ("text", "earlier", "language"),
    [
        ("SOCKS5?", ["привет, как дела"], "ru"),
        ("а код?", ["Чим він займається?"], "uk"),
        ("а код?", ["What does he do?"], "ru"),
        ("ok", ["Чим він займається?", "а код?"], "uk"),
        ("What about proxies then?", ["привет"], "en"),
        ("Расскажи про это", ["Чим він займається?"], "ru"),
    ],
)
def test_ambiguous_messages_follow_the_conversation(text, earlier, language):
    assert detect_language(text, earlier) == language


def test_is_in_language_tolerates_technology_names():
    assert is_in_language("Автор использует Playwright, CDP и curl_cffi.", "ru")
    assert is_in_language("Playwright and CDP.", "en")
    assert is_in_language("Автор живе в Україні.", "uk")
    assert not is_in_language("Сайт не містить таких даних. Напишіть автору.", "ru")
    assert not is_in_language("На сайте есть четыре статьи, это все данные.", "uk")
    assert not is_in_language("The author uses Playwright.", "ru")
    assert not is_in_language("об этом нет данных. The author uses Docker.", "en")
