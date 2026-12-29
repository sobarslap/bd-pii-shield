"""Tests for the Ollama model.

Every one of these answers from a stub. No test here starts Ollama, reaches a
network or needs a model to be installed, because GitHub Actions has none of
those and a test that needs them is a test that gets switched off.
"""

import json

import httpx
import pytest

from app.llm import FakeModel, ModelUnavailable, OllamaModel, first_call
from app.main import get_model, model_named


def answering(payload: dict, status: int = 200) -> OllamaModel:
    """An OllamaModel wired to a stub that always gives this one answer."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload)

    return OllamaModel(
        "stub",
        client=httpx.Client(transport=httpx.MockTransport(handler), base_url="http://stub"),
    )


def test_a_plain_answer_comes_back_as_text():
    model = answering({"message": {"content": "  Thik ache.  "}})

    assert model.reply("Amar balance koto?") == model.reply("Amar balance koto?")
    assert model.reply("Amar balance koto?").text == "Thik ache."
    assert model.reply("Amar balance koto?").tool_call is None


def test_an_action_the_model_asked_for_is_passed_on():
    model = answering(
        {
            "message": {
                "content": "",
                "tool_calls": [
                    {"function": {"name": "update_phone", "arguments": {"new_phone": "[PHONE_1]"}}}
                ],
            }
        }
    )

    call = model.reply("notun number [PHONE_1]").tool_call

    assert call is not None
    assert call.name == "update_phone"
    assert call.arguments == {"new_phone": "[PHONE_1]"}


def test_the_masked_message_is_what_gets_sent_and_nothing_else():
    """The prompt must go out exactly as the shield wrote it."""
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "ok"}})

    model = OllamaModel(
        "stub",
        client=httpx.Client(transport=httpx.MockTransport(handler), base_url="http://stub"),
    )
    model.reply("Amar number [PHONE_1] update korun")

    assert sent["messages"][-1]["content"] == "Amar number [PHONE_1] update korun"
    assert sent["stream"] is False, "a split reply could cut a token in half"
    assert sent["model"] == "stub"


def test_arguments_sent_as_a_string_are_still_understood():
    """Some models answer with the arguments as JSON text rather than an object."""
    message = {
        "tool_calls": [
            {"function": {"name": "update_phone", "arguments": '{"new_phone": "[PHONE_1]"}'}}
        ]
    }

    call = first_call(message)

    assert call is not None
    assert call.arguments == {"new_phone": "[PHONE_1]"}


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("no calls at all", {"content": "hello"}),
        ("empty list", {"tool_calls": []}),
        ("nonsense arguments", {"tool_calls": [{"function": {"name": "x", "arguments": "{{{"}}]}),
        ("no name", {"tool_calls": [{"function": {"arguments": {}}}]}),
    ],
)
def test_a_reply_we_cannot_read_asks_for_nothing(name, message):
    """A confused model must not be able to make something happen by accident."""
    assert first_call(message) is None, name


def test_a_model_that_is_not_running_says_so_without_quoting_the_message():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    model = OllamaModel(
        "stub",
        client=httpx.Client(transport=httpx.MockTransport(handler), base_url="http://stub"),
    )

    with pytest.raises(ModelUnavailable) as problem:
        model.reply("Amar number [PHONE_1]")

    assert "[PHONE_1]" not in str(problem.value)
    assert "Ollama" in str(problem.value)


def test_an_error_from_ollama_never_quotes_the_message_back():
    """Ollama puts the request in some error bodies, and the request holds the
    customer's message."""
    model = answering({"error": "bad request: Amar number [PHONE_1]"}, status=400)

    with pytest.raises(ModelUnavailable) as problem:
        model.reply("Amar number [PHONE_1]")

    assert "[PHONE_1]" not in str(problem.value)


def test_the_fake_model_is_the_default(monkeypatch):
    """If this ever flips, GitHub Actions starts trying to reach a model."""
    monkeypatch.delenv("PII_SHIELD_MODEL", raising=False)
    model_named.cache_clear()

    assert isinstance(get_model(), FakeModel)


def test_naming_a_model_switches_to_ollama(monkeypatch):
    monkeypatch.setenv("PII_SHIELD_MODEL", "qwen3:4b")
    model_named.cache_clear()

    model = get_model()

    assert isinstance(model, OllamaModel)
    assert model.name == "qwen3:4b"
    model_named.cache_clear()
