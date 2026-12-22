import json

from ragbot.knowledge import Knowledge
from ragbot.pipeline import Assistant

ABOUT = "# About\n\nDrove browsers via Playwright in 150-200 parallel threads. Location: Ukraine, remote."
PROXY = "# What your proxy {really} carries\n\nStock browsers do not send UDP through SOCKS5."
FILES = [("about.md", ABOUT), ("articles/proxy-post.md", PROXY)]


def reply(answer="An answer.", kind="general", evidence=(), next=("marlin",)) -> str:
    return json.dumps({"evidence": list(evidence), "kind": kind, "answer": answer, "next": list(next)})


class FakeGemini:
    """Plays back replies in order, repeating the last one; exceptions are raised."""

    def __init__(self, *replies):
        self.replies = list(replies or [reply()])
        self.calls = []

    def generate(self, system_prompt, turns, model):
        self.calls.append((system_prompt, turns, model))
        item = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(item, Exception):
            raise item
        return item


def make_assistant(*replies, **kwargs):
    client = FakeGemini(*replies)
    return Assistant(Knowledge(list(FILES)), client, **kwargs), client
