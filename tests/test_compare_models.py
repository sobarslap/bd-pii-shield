"""Checks the model comparison script.

It talks to a model, so almost all of it is tested by running it. What is
tested here is the part that got the first run wrong: giving up must be
recorded, not thrown.
"""

import httpx
import pytest

from evals.compare_models import MESSAGES, ask


def test_a_model_that_runs_out_of_time_is_recorded_not_raised(monkeypatch):
    """The first run of this script crashed on the twentieth of twenty calls
    and threw away the nineteen before it. A slow model is a finding."""

    def slow(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "post", slow)

    got = ask("any-model", "hello", "http://localhost:11434", timeout=1.0)

    assert got["failed"] == "ReadTimeout"
    assert got["seconds"] >= 0


def test_a_refusal_from_the_server_is_recorded_too(monkeypatch):
    def refuse(*args, **kwargs):
        return httpx.Response(404, json={"error": "model not found"}, request=httpx.Request("POST", "http://x"))

    monkeypatch.setattr(httpx, "post", refuse)

    got = ask("missing-model", "hello", "http://localhost:11434", timeout=1.0)

    assert got["failed"] == "HTTP 404"


@pytest.mark.parametrize(("name", "text", "should_act", "token"), MESSAGES)
def test_every_message_that_should_act_names_the_token_it_expects(name, text, should_act, token):
    """A message cannot ask for an action without saying which token is right,
    or the 'named right token' column would be meaningless."""
    if should_act:
        assert token is not None, name
        assert token in text, name
    else:
        assert token is None, name


def test_the_comparison_asks_the_same_ollama_as_the_service():
    """A second hardcoded address here meant moving Ollama broke the
    comparison while the service kept working."""
    import app.llm
    import evals.compare_models as compare

    assert compare.OLLAMA_URL == app.llm.OLLAMA_URL
