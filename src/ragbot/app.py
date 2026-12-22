import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from .admin import LiveTelegramApi, TelegramAdmin, load_timezone
from .chatlog import ChatLog
from .embeddings import EmbeddingError
from .generation import GenerationError, LiveGeminiClient
from .guard import DailyBudget, MultiWindowLimiter, ValidationError, validate_message
from .knowledge import Knowledge
from .messages import OVERLOADED, PAUSED, detect_language
from .models import Turn
from .pipeline import MAX_HISTORY_TURNS, Assistant, ChatResult
from .topics import STARTERS, TOPICS

logger = logging.getLogger(__name__)

# Six turns of history in Cyrillic, JSON-escaped, fit comfortably.
MAX_BODY_BYTES = 40_000
RETRIEVED_CHUNKS = 12


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "POST":
            content_length = request.headers.get("content-length")
            if content_length is None:
                return JSONResponse({"detail": "Content-Length required."}, status_code=411)
            try:
                length = int(content_length)
            except ValueError:
                return JSONResponse({"detail": "Invalid Content-Length."}, status_code=400)
            if length < 0:
                return JSONResponse({"detail": "Invalid Content-Length."}, status_code=400)
            if length > MAX_BODY_BYTES:
                return JSONResponse({"detail": "Payload too large."}, status_code=413)
        return await call_next(request)


def client_key(request: Request) -> str:
    # Right-most X-Forwarded-For entry: it is the hop appended by the platform
    # proxy; left-most entries are client-supplied and spoofable.
    forwarded = request.headers.get("x-forwarded-for", "")
    entries = [e.strip() for e in forwarded.split(",") if e.strip()]
    if entries:
        return entries[-1]
    return request.client.host if request.client else "unknown"


def log_outcome(outcome: str) -> None:
    """One line per /chat. Never add the message text or the client address."""
    logger.info("chat outcome=%s", outcome)


def configure_logging() -> None:
    # basicConfig does nothing if the root logger already has handlers.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for noisy in ("httpx", "httpx2", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


SessionId = Annotated[str, Field(pattern=r"^[A-Za-z0-9-]{8,40}$")]


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class ChatRequest(BaseModel):
    message: str
    history: list[HistoryTurn] = []
    session: SessionId | None = None


class SourceLink(BaseModel):
    title: str
    url: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceLink] = []
    suggestions: list[str] = []
    id: int | None = None  # for /feedback; absent when conversations are not recorded


class CloseRequest(BaseModel):
    session: SessionId


class FeedbackRequest(BaseModel):
    session: SessionId
    id: int
    rating: Literal["up", "down"]


class WidgetInfo(BaseModel):
    starters: list[str]
    recorded: bool


def create_app(
    assistant: Assistant,
    *,
    allowed_origin: str,
    budget: DailyBudget,
    per_minute_limit: int,
    per_day_per_ip_limit: int,
    chat_log: ChatLog | None = None,
    admin: TelegramAdmin | None = None,
    static_dir: str = "static",
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if admin:
            admin.start()
        yield
        if admin:
            admin.stop()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[allowed_origin],
        allow_methods=["POST"],
        allow_headers=["*"],
    )

    limiter = MultiWindowLimiter([(per_minute_limit, 60), (per_day_per_ip_limit, 86400)])
    # Closing a page and rating an answer are cheap, but they still write to the disk.
    event_limiter = MultiWindowLimiter([(30, 60)])

    @app.post("/chat", response_model=ChatResponse)
    def chat(payload: ChatRequest, request: Request) -> ChatResponse:
        if not limiter.allow(client_key(request)):
            log_outcome("limited")
            raise HTTPException(status_code=429, detail="Too many requests — please slow down.")

        try:
            message = validate_message(payload.message)
        except ValidationError as exc:
            log_outcome("invalid")
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        history = [Turn(t.role, t.text) for t in payload.history[-MAX_HISTORY_TURNS:]]
        language = detect_language(message, [t.text for t in history if t.role == "user"])
        if admin and admin.paused:
            result = ChatResult(PAUSED[language], "paused")
        else:
            try:
                result = assistant.answer(message, history, budget_check=budget.try_consume)
            except (GenerationError, EmbeddingError):
                result = ChatResult(OVERLOADED[language], "error")
            except Exception:
                log_outcome("error")
                raise
        log_outcome(result.outcome)
        exchange = None
        if chat_log and payload.session:
            try:
                exchange = chat_log.record(payload.session, language, message, result.answer, result.outcome)
            except sqlite3.Error:
                # The visitor still gets the answer.
                logger.exception("Could not record the exchange")
        return ChatResponse(
            answer=result.answer,
            sources=[SourceLink(title=s.title, url=s.url) for s in result.sources],
            suggestions=result.suggestions,
            id=exchange,
        )

    @app.post("/close", status_code=204)
    def close(payload: CloseRequest, request: Request) -> None:
        if chat_log and event_limiter.allow(client_key(request)):
            chat_log.close(payload.session)

    @app.post("/feedback", status_code=204)
    def feedback(payload: FeedbackRequest, request: Request) -> None:
        if not chat_log or not event_limiter.allow(client_key(request)):
            raise HTTPException(status_code=429, detail="Too many requests — please slow down.")
        if not chat_log.rate(payload.session, payload.id, payload.rating):
            raise HTTPException(status_code=404, detail="Unknown message.")

    @app.get("/widget", response_model=WidgetInfo)
    def widget(lang: Literal["en", "uk", "ru"] = "en") -> WidgetInfo:
        return WidgetInfo(starters=[TOPICS[t][lang] for t in STARTERS], recorded=chat_log is not None)

    app.mount("/", StaticFiles(directory=static_dir, html=True, check_dir=False), name="static")
    return app


def build_assistant(data_dir: Path, persist_dir: Path, api_key: str) -> Assistant:
    knowledge = Knowledge.load(data_dir)
    select_facts = None
    if not knowledge.fits_in_prompt:
        # Imported here: chromadb costs about 70 MB of memory that a small knowledge base does not need.
        from .embeddings import get_embedder
        from .retrieval import get_collection, retrieve

        collection, embed = get_collection(persist_dir), get_embedder("RETRIEVAL_QUERY")

        def select_facts(query: str) -> str:
            return "\n\n".join(c.text for c in retrieve(query, collection, embed=embed, k=RETRIEVED_CHUNKS))

    return Assistant(knowledge, LiveGeminiClient(api_key), select_facts)


def create_default_app() -> FastAPI:
    configure_logging()
    env = os.environ
    assistant = build_assistant(
        Path(env.get("DATA_DIR", "data")), Path(env.get("CHROMA_PERSIST_DIR", "chroma_db")), env["GEMINI_API_KEY"]
    )
    budget = DailyBudget(daily_limit=int(env.get("DAILY_LLM_LIMIT", "300")))
    chat_log = admin = None
    # Conversations are recorded only when there is an owner's bot to deliver them to.
    if token := env.get("TELEGRAM_BOT_TOKEN"):
        chat_log = ChatLog(env.get("CHAT_DB", "chats.db"))
        admin = TelegramAdmin(
            LiveTelegramApi(token),
            chat_log,
            budget,
            username=env["TELEGRAM_ADMIN_USERNAME"],
            tz=load_timezone(env.get("ADMIN_TIMEZONE", "Europe/Kyiv")),
        )
    return create_app(
        assistant,
        allowed_origin=env.get("ALLOWED_ORIGIN", "http://localhost:8000"),
        budget=budget,
        per_minute_limit=int(env.get("PER_MINUTE_LIMIT", "10")),
        per_day_per_ip_limit=int(env.get("PER_DAY_PER_IP_LIMIT", "100")),
        chat_log=chat_log,
        admin=admin,
    )
