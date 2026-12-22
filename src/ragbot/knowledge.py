"""The markdown knowledge base: what the model may say, and where it came from."""
import re
from dataclasses import dataclass, field
from pathlib import Path

from .ingest import load_markdown_files
from .site import ABOUT_URL, ARTICLE_URL, ARTICLES_URL

# About 30k tokens. Below this the model simply gets every file; above it, retrieval picks chunks.
MAX_FULL_CONTEXT_CHARS = 100_000
# Shorter "quotes" match by accident.
MIN_QUOTE_CHARS = 8
MIN_NEAR_COPY_WORDS = 8
NEAR_COPY_SHARE = 0.6
# Not a file: the generated list of articles.
ARTICLE_LIST = "articles"


@dataclass(frozen=True)
class Source:
    title: str
    url: str


def _normalize(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text.lower()).strip()


def _triples(words: list[str]) -> set[tuple[str, ...]]:
    return set(zip(words, words[1:], words[2:]))


@dataclass
class Knowledge:
    files: list[tuple[str, str]]
    _normalized: dict[str, str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._normalized = {name: _normalize(text) for name, text in self.files}
        # Last, so that a quoted title links to its own article.
        self._normalized[ARTICLE_LIST] = _normalize(self._article_list())

    @classmethod
    def load(cls, data_dir: Path) -> "Knowledge":
        files = load_markdown_files(data_dir)
        if not files:
            raise RuntimeError(f"No markdown files under {data_dir}")
        return cls(files)

    @property
    def fits_in_prompt(self) -> bool:
        return sum(len(text) for _, text in self.files) <= MAX_FULL_CONTEXT_CHARS

    def full_text(self) -> str:
        return "\n\n".join([*(text for _, text in self.files), self._article_list()]).strip()

    def find_quote(self, quote: str) -> str | None:
        """Name of the file this quote comes from, ignoring case and punctuation.

        Models like to shorten a long sentence, so a near-copy counts too, but only if every
        word of it is in the file: an invented city or number never is."""
        needle = _normalize(quote)
        if len(needle) < MIN_QUOTE_CHARS:
            return None
        for name, text in self._normalized.items():
            if f" {needle} " in f" {text} ":
                return name
        words = needle.split()
        if len(words) < MIN_NEAR_COPY_WORDS:
            return None
        for name, text in self._normalized.items():
            source_words = text.split()
            known = _triples(source_words)
            triples = _triples(words)
            if set(words) <= set(source_words) and len(triples & known) >= NEAR_COPY_SHARE * len(triples):
                return name
        return None

    def source(self, name: str) -> Source:
        stem = Path(name).stem
        if name == "about.md":
            return Source("About", ABOUT_URL)
        if name == ARTICLE_LIST:
            return Source("Articles", ARTICLES_URL)
        return Source(self._title(name), ARTICLE_URL.format(stem=stem))

    def _title(self, name: str) -> str:
        lines = dict(self.files)[name].splitlines()
        return next((line.lstrip("# ").strip() for line in lines if line.startswith("#")), Path(name).stem)

    def _article_list(self) -> str:
        """So that "how many articles are there?" has an answer in the facts."""
        titles = [self._title(name) for name, _ in self.files if name.startswith("articles/")]
        if not titles:
            return ""
        return "\n".join([f"# All articles\n\nThe site has {len(titles)} articles:\n", *(f"- {t}" for t in titles)])
