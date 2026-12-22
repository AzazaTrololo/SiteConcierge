"""The owner's Telegram bot: statistics, transcripts and a few controls.

Only one person is served: the configured username, pinned to its numeric id at first contact."""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .chatlog import ChatLog, Session, Stats
from .guard import DailyBudget

logger = logging.getLogger(__name__)

IDLE_SECONDS = 15 * 60
# Long enough to survive a page reload or a "back" click.
CLOSED_SECONDS = 20
FLUSH_EVERY_SECONDS = 20
POLL_SECONDS = 25
MAX_DAILY_LIMIT = 5000

STATS, LAST, UNANSWERED, STATUS = "📊 Статистика", "💬 Диалоги", "❓ Без ответа", "⚙️ Управление"
KEYBOARD = {"keyboard": [[STATS, LAST], [UNANSWERED, STATUS]], "resize_keyboard": True}
OUTCOME_NAMES = {
    "site": "по базе", "general": "общие знания", "chat": "болтовня", "small_talk": "приветствия",
    "unknown": "нет данных", "unverified": "не прошло проверку", "refused": "попытки взлома",
    "budget": "лимит дня", "error": "ошибки", "paused": "на паузе",
}
HELP = (
    "Привет! Здесь статистика и переписки бота на сайте.\n\n"
    "Переписка приходит файлом, когда посетитель закрыл страницу или молчит 15 минут.\n\n"
    "/stats – статистика\n/last – последние диалоги\n/unanswered – вопросы без ответа\n"
    "/status – состояние и управление\n/limit 300 – дневной лимит вопросов"
)


class TelegramError(Exception):
    pass


class TelegramApi(Protocol):
    def call(self, method: str, **params: Any) -> Any: ...
    def send_file(self, chat_id: int, name: str, content: bytes, caption: str) -> None: ...


class LiveTelegramApi:
    """The token is part of every URL, so httpx errors are never logged or re-raised as they are."""

    def __init__(self, token: str):
        import httpx

        self._http = httpx.Client(base_url=f"https://api.telegram.org/bot{token}/", timeout=POLL_SECONDS + 10)

    def _post(self, method: str, **kwargs: Any) -> Any:
        try:
            data = self._http.post(method, **kwargs).json()
        except Exception as exc:
            raise TelegramError(f"{method}: {type(exc).__name__}") from None
        if not data.get("ok"):
            raise TelegramError(f"{method}: {data.get('error_code')} {data.get('description')}")
        return data["result"]

    def call(self, method: str, **params: Any) -> Any:
        return self._post(method, json=params)

    def send_file(self, chat_id: int, name: str, content: bytes, caption: str) -> None:
        self._post(
            "sendDocument",
            data={"chat_id": chat_id, "caption": caption},
            files={"document": (name, content, "text/plain")},
        )


def load_timezone(name: str) -> tzinfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} {few}"
    return f"{n} {many}"


def transcript(session: Session, tz: tzinfo) -> tuple[str, bytes, str]:
    """File name, contents and caption for one conversation."""
    def at(moment: float, fmt: str) -> str:
        return datetime.fromtimestamp(moment, tz).strftime(fmt)

    lines = [
        f"Диалог {session.id[:8]}",
        f"{at(session.started, '%d.%m.%Y %H:%M')} – {at(session.last, '%H:%M')}, язык: {session.language}",
        "",
    ]
    for e in session.exchanges:
        rating = {"up": "  [👍]", "down": "  [👎]"}.get(e.rating or "", "")
        lines += [
            f"[{at(e.at, '%H:%M:%S')}] Посетитель: {e.question}",
            f"Бот ({OUTCOME_NAMES.get(e.outcome, e.outcome)}){rating}: {e.answer}",
            "",
        ]
    missed = sum(e.outcome in ("unknown", "unverified") for e in session.exchanges)
    first = session.exchanges[0].question if session.exchanges else ""
    caption = f"💬 {plural(len(session.exchanges), 'вопрос', 'вопроса', 'вопросов')}, {session.language}"
    if missed:
        caption += f", без ответа: {missed}"
    caption += f"\n«{first[:150]}»"
    name = f"chat-{at(session.started, '%Y-%m-%d-%H%M')}-{session.id[:8]}.txt"
    # The BOM makes Windows Notepad and phone viewers pick UTF-8.
    return name, "\n".join(lines).encode("utf-8-sig"), caption


def format_stats(title: str, stats: Stats) -> str:
    if not stats.questions:
        return f"{title}: пока пусто"
    outcomes = ", ".join(
        f"{OUTCOME_NAMES.get(o, o)} {n}" for o, n in sorted(stats.outcomes.items(), key=lambda item: -item[1])
    )
    languages = ", ".join(f"{language} {n}" for language, n in stats.languages.items())
    return (
        f"{title}\n"
        f"Диалогов: {stats.sessions}, вопросов: {stats.questions} (в среднем {stats.questions / stats.sessions:.1f})\n"
        f"Без ответа: {stats.unanswered} ({stats.unanswered / stats.questions:.0%})\n"
        f"Оценки: 👍 {stats.up}  👎 {stats.down}\n"
        f"Типы: {outcomes}\nЯзыки: {languages}"
    )


class TelegramAdmin:
    def __init__(self, api: TelegramApi, log: ChatLog, budget: DailyBudget, username: str, tz: tzinfo = timezone.utc):
        self._api = api
        self._log = log
        self._budget = budget
        self._username = username.lstrip("@").lower()
        self._tz = tz
        self._stop = threading.Event()
        self._started = time.time()
        if saved := log.get("daily_limit"):
            budget.daily_limit = int(saved)

    # --- background work

    def start(self) -> None:
        for target in (self._poll_forever, self._flush_forever):
            threading.Thread(target=target, name=target.__name__, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _poll_forever(self) -> None:
        offset = 0
        while not self._stop.is_set():
            try:
                updates = self._api.call(
                    "getUpdates", offset=offset, timeout=POLL_SECONDS, allowed_updates=["message", "callback_query"]
                )
            except TelegramError as exc:
                logger.warning("Telegram: %s", exc)
                self._stop.wait(10)
                continue
            for update in updates:
                offset = update["update_id"] + 1
                try:
                    self.handle(update)
                except Exception as exc:
                    logger.warning("Telegram update failed: %s %s", type(exc).__name__, exc)

    def _flush_forever(self) -> None:
        ticks = 0
        while not self._stop.wait(FLUSH_EVERY_SECONDS):
            try:
                self.flush()
                if ticks % 1000 == 0:
                    self._log.purge()
            except Exception as exc:
                logger.warning("Transcript delivery failed: %s %s", type(exc).__name__, exc)
            ticks += 1

    def flush(self, now: float | None = None) -> None:
        """Send finished conversations. Unsent ones stay due and are retried on the next round."""
        chat = self._admin_id()
        if chat is None or not self.transcripts_on:
            return
        for session_id in self._log.due(IDLE_SECONDS, CLOSED_SECONDS, now=now):
            self._send_transcript(chat, session_id)

    def _send_transcript(self, chat: int, session_id: str) -> None:
        session = self._log.session(session_id)
        if session is None:
            return
        self._api.send_file(chat, *transcript(session, self._tz))
        self._log.mark_sent(session_id, session.last)

    # --- settings

    def _admin_id(self) -> int | None:
        saved = self._log.get("admin_id")
        return int(saved) if saved else None

    @property
    def paused(self) -> bool:
        return self._log.get("paused") == "1"

    @property
    def transcripts_on(self) -> bool:
        return self._log.get("transcripts", "1") == "1"

    # --- commands

    def _is_admin(self, sender: dict) -> bool:
        admin = self._admin_id()
        if admin is not None:
            return sender.get("id") == admin
        return (sender.get("username") or "").lower() == self._username

    def handle(self, update: dict) -> None:
        callback = update.get("callback_query")
        message = (callback or update).get("message") or {}
        sender = (callback or message).get("from") or {}
        chat = message.get("chat") or {}
        # Strangers get no answer at all, so the bot does not reveal what it is.
        if chat.get("type") != "private" or not self._is_admin(sender):
            return
        if self._admin_id() is None:
            self._log.set("admin_id", str(sender["id"]))
            logger.info("Telegram admin is set")
        if callback:
            self._api.call("answerCallbackQuery", callback_query_id=callback["id"])
            self._on_button(chat["id"], callback.get("data") or "")
        else:
            self._on_text(chat["id"], (message.get("text") or "").strip())

    def _say(self, chat: int, text: str, markup: dict | None = None) -> None:
        self._api.call("sendMessage", chat_id=chat, text=text[:4000], reply_markup=markup or KEYBOARD)

    def _on_text(self, chat: int, text: str) -> None:
        command = text.split()[0].split("@")[0].lower() if text.startswith("/") else text
        if command in ("/stats", STATS):
            self._say(chat, self._stats_text())
        elif command in ("/last", LAST):
            self._send_latest(chat)
        elif command in ("/unanswered", UNANSWERED):
            self._send_unanswered(chat)
        elif command in ("/status", STATUS):
            self._send_status(chat)
        elif command == "/limit":
            self._set_limit(chat, text.split()[1:])
        else:
            self._say(chat, HELP)

    def _on_button(self, chat: int, data: str) -> None:
        action, _, value = data.partition(":")
        if action == "chat":
            if self._log.session(value) is None:
                self._say(chat, "Этот диалог уже удалён.")
            else:
                self._send_transcript(chat, value)
        elif action in ("paused", "transcripts") and value in ("0", "1"):
            self._log.set(action, value)
            self._send_status(chat)

    def _stats_text(self) -> str:
        midnight = datetime.now(self._tz).replace(hour=0, minute=0, second=0, microsecond=0)
        periods = (
            ("Сегодня", midnight.timestamp()),
            ("За 7 дней", (midnight - timedelta(days=6)).timestamp()),
            ("За 90 дней", 0.0),
        )
        return "\n\n".join(format_stats(title, self._log.stats(since)) for title, since in periods)

    def _send_latest(self, chat: int) -> None:
        sessions = self._log.latest()
        if not sessions:
            self._say(chat, "Диалогов пока нет.")
            return
        rows = [
            [{
                "text": f"{datetime.fromtimestamp(s.last, self._tz):%d.%m %H:%M} · {len(s.exchanges)} · "
                        f"{s.exchanges[0].question[:30] if s.exchanges else ''}",
                "callback_data": f"chat:{s.id}",
            }]
            for s in sessions
        ]
        self._say(chat, "Последние диалоги, нажми, чтобы получить файл:", {"inline_keyboard": rows})

    def _send_unanswered(self, chat: int) -> None:
        missed = self._log.unanswered()
        if not missed:
            self._say(chat, "Вопросов без ответа нет 👍")
            return
        lines = [f"{datetime.fromtimestamp(e.at, self._tz):%d.%m.%Y %H:%M}  {e.question}" for e in missed]
        self._api.send_file(
            chat, "unanswered.txt", "\n".join(lines).encode("utf-8-sig"),
            f"❓ {plural(len(missed), 'вопрос', 'вопроса', 'вопросов')} без ответа. Ответы на них стоит добавить в базу.",
        )

    def _send_status(self, chat: int) -> None:
        uptime = timedelta(seconds=int(time.time() - self._started))
        text = (
            f"Бот на сайте: {'⏸ на паузе' if self.paused else '✅ отвечает'}\n"
            f"Переписки сюда: {'включены' if self.transcripts_on else 'выключены'}\n"
            f"Запросов сегодня: {self._budget.used_today()} из {self._budget.daily_limit} (сменить: /limit 300)\n"
            f"Работает без перезапуска: {uptime}"
        )
        pause, files = self.paused, self.transcripts_on
        self._say(chat, text, {"inline_keyboard": [
            [{"text": "▶️ Включить бота" if pause else "⏸ Поставить на паузу", "callback_data": f"paused:{int(not pause)}"}],
            [{"text": "Не присылать переписки" if files else "Присылать переписки",
              "callback_data": f"transcripts:{int(not files)}"}],
        ]})

    def _set_limit(self, chat: int, args: list[str]) -> None:
        if len(args) != 1 or not args[0].isdecimal() or not 0 < int(args[0]) <= MAX_DAILY_LIMIT:
            self._say(chat, f"Напиши число от 1 до {MAX_DAILY_LIMIT}, например: /limit 300")
            return
        self._log.set("daily_limit", str(int(args[0])))
        self._budget.daily_limit = int(args[0])
        self._say(chat, f"Дневной лимит теперь {int(args[0])}.")
