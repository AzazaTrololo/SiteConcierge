"""Questions the widget offers as buttons. Every one is answerable from data/, so the model
picks them by id instead of inventing its own."""

TOPICS: dict[str, dict[str, str]] = {
    "who": {
        "en": "Who is the author, in short?", "uk": "Хто автор, якщо коротко?", "ru": "Кто автор, если коротко?",
    },
    "browser": {
        "en": "What browser automation experience is there?",
        "uk": "Який досвід в автоматизації браузерів?",
        "ru": "Какой опыт в автоматизации браузеров?",
    },
    "mobile": {
        "en": "Tell me about the phone farms", "uk": "Розкажи про ферми телефонів", "ru": "Расскажи про фермы телефонов",
    },
    "marlin": {"en": "What is Marlin Browser?", "uk": "Що таке Marlin Browser?", "ru": "Что такое Marlin Browser?"},
    "proxy_tools": {
        "en": "What proxy tooling has the author built?",
        "uk": "Які інструменти для проксі зробив автор?",
        "ru": "Какие инструменты для прокси сделал автор?",
    },
    "stack": {
        "en": "Which languages and tools are in the stack?",
        "uk": "Які мови та інструменти у стеку?",
        "ru": "Какие языки и инструменты в стеке?",
    },
    "zenno": {
        "en": "Is there ZennoPoster experience?", "uk": "Чи є досвід із ZennoPoster?", "ru": "Есть ли опыт с ZennoPoster?",
    },
    "cdp": {
        "en": "Which CDP traps still catch Playwright?",
        "uk": "Які CDP-пастки досі ловлять Playwright?",
        "ru": "Какие CDP-ловушки ещё ловят Playwright?",
    },
    "ja4": {
        "en": "Does a proxy change the JA4 fingerprint?",
        "uk": "Чи змінює проксі відбиток JA4?",
        "ru": "Меняет ли прокси отпечаток JA4?",
    },
    "contact": {"en": "How do I get in touch?", "uk": "Як зв'язатися з автором?", "ru": "Как связаться с автором?"},
    "webrtc": {
        "en": "Why does WebRTC leak my IP behind SOCKS5?",
        "uk": "Чому WebRTC видає IP за SOCKS5?",
        "ru": "Почему WebRTC выдаёт IP за SOCKS5?",
    },
    "webrtc_fix": {
        "en": "How can a WebRTC leak be stopped?",
        "uk": "Як зупинити витік через WebRTC?",
        "ru": "Как остановить утечку через WebRTC?",
    },
    "checker": {
        "en": "How do checkers catch a spoofed browser?",
        "uk": "Як чекери ловлять підроблений браузер?",
        "ru": "Как чекеры ловят поддельный браузер?",
    },
    "canvas": {
        "en": "How is canvas noise detected?", "uk": "Як виявляють шум у canvas?", "ru": "Как обнаруживают шум в canvas?",
    },
    "antidetect": {
        "en": "How is an antidetect browser built?",
        "uk": "Як роблять антидетект-браузер?",
        "ru": "Как делают антидетект-браузер?",
    },
    "js_vs_engine": {
        "en": "Why patch Chromium instead of using JavaScript?",
        "uk": "Навіщо патчити Chromium, а не підміняти через JavaScript?",
        "ru": "Зачем патчить Chromium, а не подменять через JavaScript?",
    },
}
STARTERS = ("who", "marlin", "mobile", "webrtc")
MAX_SUGGESTIONS = 3


def _key(text: str) -> str:
    return " ".join(text.lower().split())


_BY_TEXT = {_key(text): topic for topic, texts in TOPICS.items() for text in texts.values()}


def topic_of(message: str) -> str | None:
    """The topic id if the message is exactly one of our own buttons."""
    return _BY_TEXT.get(_key(message))


def suggestions(picked: list[str], asked: list[str], language: str) -> list[str]:
    """Button texts for the picked topics, without the ones already asked, topped up from the list."""
    used = {topic for topic in map(topic_of, asked) if topic}
    result: list[str] = []
    for topic in [*picked, *STARTERS, *TOPICS]:
        if topic in TOPICS and topic not in used:
            used.add(topic)
            result.append(TOPICS[topic][language])
        if len(result) == MAX_SUGGESTIONS:
            break
    return result
