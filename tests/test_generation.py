import json

import httpx
import httpx2
import pytest
from google.genai import errors as genai_errors

from fakes import FakeGemini, reply
from ragbot.generation import MODELS, GenerationError, LiveGeminiClient, build_prompt, generate_reply, parse_reply
from ragbot.models import Turn

TURNS = [Turn("user", "q?")]


def api_error(cls, code):
    return cls(code, {"error": {"code": code, "message": "x", "status": "STATUS"}})


def test_prompt_contains_facts_with_braces_topics_and_language():
    prompt = build_prompt("Facts with {braces} and {facts}", "uk")

    assert "Facts with {braces} and {facts}" in prompt
    assert "marlin = What is Marlin Browser?" in prompt
    assert "Write the answer in Ukrainian" in prompt
    assert "{telegram}" not in prompt and "{topics}" not in prompt


@pytest.mark.parametrize(
    "error",
    [
        httpx.ReadTimeout("slow"),
        httpx2.ReadTimeout("slow"),
        httpx2.ConnectError("no route"),
        TimeoutError("slow"),
        api_error(genai_errors.ServerError, 503),
        api_error(genai_errors.ClientError, 429),
        GenerationError("empty"),
        "not json",
    ],
)
def test_trouble_with_the_first_model_switches_to_the_second(error):
    client = FakeGemini(error, reply("From the backup."))

    assert generate_reply(client, "sys", TURNS).answer == "From the backup."
    assert [model for _, _, model in client.calls] == list(MODELS)


@pytest.mark.parametrize("error", [api_error(genai_errors.ClientError, 400), RuntimeError("bug")])
def test_permanent_errors_do_not_waste_a_second_call(error):
    client = FakeGemini(error)

    with pytest.raises(GenerationError):
        generate_reply(client, "sys", TURNS)
    assert len(client.calls) == 1


def test_error_when_every_model_fails():
    client = FakeGemini(api_error(genai_errors.ServerError, 503))

    with pytest.raises(GenerationError):
        generate_reply(client, "sys", TURNS)
    assert len(client.calls) == len(MODELS)


@pytest.mark.parametrize(
    "raw",
    ["", "[]", "{}", '{"evidence": null, "kind": "site", "answer": "x"}', reply(answer="  "), reply(kind="other")],
)
def test_parse_reply_rejects_malformed_output(raw):
    with pytest.raises(GenerationError):
        parse_reply(raw)


def test_live_client_request(monkeypatch):
    import google.genai

    seen = {}

    class FakeClient:
        def __init__(self, **kwargs):
            seen["client"] = kwargs
            self.models = self

        def generate_content(self, **kwargs):
            seen["call"] = kwargs
            return type("Resp", (), {"text": seen.get("text", "hi")})()

    monkeypatch.setattr(google.genai, "Client", FakeClient)
    client = LiveGeminiClient(api_key="k")

    assert client.generate("sys", [Turn("user", "a"), Turn("assistant", "b"), Turn("user", "c")], "m") == "hi"
    assert seen["client"]["http_options"].timeout == 14_000
    assert [c.role for c in seen["call"]["contents"]] == ["user", "model", "user"]
    config = seen["call"]["config"]
    assert config.system_instruction == "sys"
    assert config.max_output_tokens == 900
    assert config.response_mime_type == "application/json"

    seen["text"] = None
    with pytest.raises(GenerationError):
        client.generate("sys", TURNS, "m")


def test_reply_fields_are_parsed():
    parsed = parse_reply(json.dumps({"evidence": ["e"], "kind": "site", "answer": " a ", "next": ["who"]}))
    assert (parsed.evidence, parsed.kind, parsed.answer, parsed.next) == (["e"], "site", "a", ["who"])
