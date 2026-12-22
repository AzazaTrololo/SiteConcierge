from pathlib import Path

import pytest

from fakes import FILES
from ragbot.knowledge import MAX_FULL_CONTEXT_CHARS, Knowledge
from ragbot.site import ABOUT_URL, ARTICLE_URL
from ragbot.topics import STARTERS, TOPICS, suggestions, topic_of


def test_quotes_match_ignoring_case_and_punctuation():
    knowledge = Knowledge(FILES)

    assert knowledge.find_quote("drove browsers via PLAYWRIGHT, in 150–200") == "about.md"
    assert knowledge.find_quote("do not send UDP through SOCKS5") == "articles/proxy-post.md"


@pytest.mark.parametrize("quote", ["lives in Kyiv, Ukraine", "", "UDP", "rove browsers via", "Ukraine Drove browsers"])
def test_invented_short_or_partial_quotes_are_not_found(quote):
    assert Knowledge(FILES).find_quote(quote) is None


def test_sources_have_human_titles_and_links():
    knowledge = Knowledge(FILES)

    assert knowledge.source("about.md").url == ABOUT_URL
    article = knowledge.source("articles/proxy-post.md")
    assert article.title == "What your proxy {really} carries"
    assert article.url == ARTICLE_URL.format(stem="proxy-post")


def test_large_knowledge_base_does_not_fit():
    assert Knowledge(FILES).fits_in_prompt
    assert not Knowledge([("about.md", "x" * (MAX_FULL_CONTEXT_CHARS + 1))]).fits_in_prompt


def test_empty_data_directory_is_an_error(tmp_path):
    with pytest.raises(RuntimeError):
        Knowledge.load(tmp_path)


def test_the_real_knowledge_base_loads_and_fits():
    assert Knowledge.load(Path(__file__).resolve().parent.parent / "data").fits_in_prompt


def test_every_topic_is_translated_and_recognised():
    for topic, texts in TOPICS.items():
        assert set(texts) == {"en", "uk", "ru"}
        assert all(topic_of(f" {text.upper()} ") == topic for text in texts.values())
    assert set(STARTERS) <= set(TOPICS)


def test_suggestions_skip_asked_and_unknown_topics_and_top_up():
    result = suggestions(["marlin", "bogus", "canvas"], ["Что такое Marlin Browser?"], "ru")

    assert result == [TOPICS["canvas"]["ru"], TOPICS["who"]["ru"], TOPICS["mobile"]["ru"]]


def test_no_suggestions_left_when_everything_was_asked():
    assert suggestions([], [texts["en"] for texts in TOPICS.values()], "en") == []


def test_near_copies_are_accepted_but_not_with_invented_words():
    article = (
        "The fingerprint spans five layers that all have to tell the same story:\nnetwork (IP, ASN, geolocation), "
        "the TLS handshake (JA3/JA4) and behaviour (mouse/typing patterns).\n\nThere are three ways to change it."
    )
    farm = "- Ran a 30-device Android farm (ADB, WebView, mitmproxy traffic\n  interception). Lives in Lviv."
    knowledge = Knowledge([("about.md", farm), ("articles/a.md", article)])
    shortened = (
        "There are five layers that all have to tell the same story: network (IP, ASN, geolocation), "
        "the TLS handshake (JA3/JA4), behaviour (mouse/typing patterns)."
    )
    assert knowledge.find_quote(shortened) == "articles/a.md"
    assert knowledge.find_quote("Ran a 30-device Android farm in Kyiv (ADB, WebView, mitmproxy traffic interception)") is None
    assert knowledge.find_quote("Ran a 90-device Android farm (ADB, WebView, mitmproxy traffic interception)") is None


def test_the_number_of_articles_is_a_fact_with_a_link():
    knowledge = Knowledge(FILES)

    assert "The site has 1 articles:" in knowledge.full_text()
    assert knowledge.source(knowledge.find_quote("The site has 1 articles")).title == "Articles"
    assert knowledge.find_quote("What your proxy {really} carries") == "articles/proxy-post.md"
    assert "The site has" not in Knowledge([("about.md", "# About")]).full_text()
