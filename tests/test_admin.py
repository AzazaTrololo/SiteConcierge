from datetime import timezone

import httpx
import pytest

from ragbot.admin import LAST, STATS, STATUS, UNANSWERED, LiveTelegramApi, TelegramAdmin, TelegramError, plural
from ragbot.chatlog import ChatLog
from ragbot.guard import DailyBudget

OWNER = {"id": 7, "username": "site_owner"}


class FakeApi:
    def __init__(self):
        self.calls, self.files, self.fail = [], [], False

    def call(self, method, **params):
        self.calls.append((method, params))

    def send_file(self, chat_id, name, content, caption):
        if self.fail:
            raise TelegramError("down")
        self.files.append((chat_id, name, content.decode("utf-8-sig"), caption))

    @property
    def last_text(self):
        return [p["text"] for m, p in self.calls if m == "sendMessage"][-1]


@pytest.fixture
def setup():
    api, log, budget = FakeApi(), ChatLog(":memory:"), DailyBudget(300)
    return api, log, budget, TelegramAdmin(api, log, budget, "@Site_Owner", timezone.utc)


def text(message, sender=OWNER, chat_type="private"):
    return {"update_id": 1, "message": {"text": message, "from": sender, "chat": {"id": sender["id"], "type": chat_type}}}


def button(data, sender=OWNER):
    return {"update_id": 1, "callback_query": {
        "id": "c", "data": data, "from": sender, "message": {"chat": {"id": sender["id"], "type": "private"}},
    }}


def test_strangers_and_groups_are_ignored_silently(setup):
    api, log, _, admin = setup
    log.record("session-1", "en", "q", "a", "site", now=1)

    admin.handle(text("/start", {"id": 666, "username": "evil"}))
    admin.handle(text("/start", {"id": 667}))
    admin.handle(text("/stats", OWNER, "group"))
    admin.handle(button("chat:session-1", {"id": 666, "username": "evil"}))

    assert api.calls == [] and api.files == []
    assert log.get("admin_id") == ""


def test_owner_is_pinned_by_id_so_a_reused_username_does_not_work(setup):
    api, log, _, admin = setup
    admin.handle(text("/start"))
    assert log.get("admin_id") == "7"
    count = len(api.calls)

    admin.handle(text("/stats", {"id": 8, "username": "site_owner"}))
    assert len(api.calls) == count
    admin.handle(text("/stats", {"id": 7, "username": "renamed"}))
    assert len(api.calls) == count + 1


def test_finished_conversation_arrives_once_as_a_text_file(setup):
    api, log, _, admin = setup
    first = log.record("abcdef123456", "ru", "Привет, есть опыт?", "Да.", "site", now=0)
    log.record("abcdef123456", "ru", "Сколько стоит?", "Не знаю.", "unknown", now=60)
    log.rate("abcdef123456", first, "up")

    admin.flush(now=10_000)
    assert api.files == []  # nobody to send to yet
    admin.handle(text("/start"))
    admin.flush(now=100)
    assert api.files == []  # still talking
    admin.flush(now=10_000)
    admin.flush(now=10_000)

    ((chat, name, content, caption),) = api.files
    assert chat == 7
    assert name == "chat-1970-01-01-0000-abcdef12.txt"
    assert "Посетитель: Привет, есть опыт?" in content and "[👍]: Да." in content
    assert "2 вопроса, ru, без ответа: 1" in caption


def test_failed_delivery_is_retried(setup):
    api, log, _, admin = setup
    admin.handle(text("/start"))
    log.record("abcdef123456", "en", "q", "a", "site", now=0)
    api.fail = True
    with pytest.raises(TelegramError):
        admin.flush(now=10_000)
    api.fail = False
    admin.flush(now=10_000)
    assert len(api.files) == 1


def test_menu_reports(setup):
    api, log, budget, admin = setup
    admin.handle(text(STATS))
    assert "пока пусто" in api.last_text
    log.record("abcdef123456", "uk", "Скільки коштує?", "a", "unknown")

    admin.handle(text(STATS))
    assert "Диалогов: 1, вопросов: 1" in api.last_text and "Без ответа: 1 (100%)" in api.last_text
    admin.handle(text(UNANSWERED))
    assert "Скільки коштує?" in api.files[-1][2]
    admin.handle(text(LAST))
    row = api.calls[-1][1]["reply_markup"]["inline_keyboard"][0][0]
    assert "Скільки коштує?" in row["text"] and len(row["callback_data"].encode()) <= 64
    admin.handle(button(row["callback_data"]))
    assert len(api.files) == 2


def test_controls_persist(setup):
    api, log, budget, admin = setup
    admin.handle(text(STATUS))
    assert "отвечает" in api.last_text and not admin.paused

    admin.handle(button("paused:1"))
    admin.handle(button("transcripts:0"))
    admin.handle(text("/limit 50"))
    for bad in ("/limit", "/limit 0", "/limit x", "/limit 999999"):
        admin.handle(text(bad))

    assert admin.paused and not admin.transcripts_on
    assert budget.daily_limit == 50
    log.record("abcdef123456", "en", "q", "a", "site", now=0)
    admin.flush(now=10_000)
    assert api.files == []
    fresh = DailyBudget(300)
    assert TelegramAdmin(api, log, fresh, "x").paused and fresh.daily_limit == 50


def test_longest_session_id_fits_into_callback_data():
    # The widget sends 32 characters; Telegram allows 64 bytes including the "chat:" prefix.
    assert len("chat:" + "f" * 32) <= 64


@pytest.mark.parametrize("handler", [
    lambda request: httpx.Response(401, json={"ok": False, "error_code": 401, "description": "Unauthorized"}),
    lambda request: (_ for _ in ()).throw(httpx.ConnectError(f"cannot reach {request.url}")),
    lambda request: httpx.Response(502, text="bad gateway"),
])
def test_token_never_appears_in_errors(handler):
    api = LiveTelegramApi("123:SECRET")
    api._http = httpx.Client(base_url="https://api.telegram.org/bot123:SECRET/", transport=httpx.MockTransport(handler))

    with pytest.raises(TelegramError) as info:
        api.call("getMe")

    assert "SECRET" not in str(info.value)
    assert info.value.__cause__ is None


def test_plural():
    assert [plural(n, "вопрос", "вопроса", "вопросов") for n in (1, 3, 5, 11, 21, 112)] == [
        "1 вопрос", "3 вопроса", "5 вопросов", "11 вопросов", "21 вопрос", "112 вопросов",
    ]
