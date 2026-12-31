"""The demo page. It masks a message and stores nothing at all, so it needs no
key and keeps nothing after the request. All values here are invented examples.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

PHONE = "01712345678"


@pytest.fixture
def client(tmp_path, monkeypatch):
    # No key on purpose: the demo must work without one.
    monkeypatch.delenv("PII_SHIELD_KEY", raising=False)
    monkeypatch.setenv("PII_SHIELD_DATA", str(tmp_path))
    return TestClient(app)


def show(client, message):
    response = client.post("/demo/mask", json={"message": message})

    assert response.status_code == 200, response.text
    return response.json()


def test_the_page_opens(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "do not enter real" in response.text.lower()


def test_the_page_keeps_every_element_its_script_reaches_for(client):
    """A restyle is the easy way to break this page: rename or drop one id and
    the masking panel quietly stops updating, with no error anywhere. These are
    every id the script queries."""
    page = client.get("/").text

    for element_id in ("message", "masked", "found", "example",
                       "number", "say", "line", "tryit", "restart", "chat"):
        assert f'id="{element_id}"' in page, element_id


def test_the_page_never_writes_untrusted_text_as_html(client):
    """The message is echoed back to the page. Rendering it as HTML would turn
    the demo into the leak it exists to prevent."""
    page = client.get("/").text

    assert ".innerHTML" not in page
    assert "textContent" in page


def test_the_number_form_can_shrink_on_a_phone(client):
    """With a plain 1fr column the page was 19px too wide at 375px, found on the live demo."""
    assert ".split { grid-template-columns: minmax(0, 1fr); }" in client.get("/").text


def test_the_number_is_replaced_with_a_token(client):
    body = show(client, f"amar number {PHONE}")

    assert body["masked"] == "amar number [PHONE_1]"


def test_it_says_what_it_found_and_how_sure_it_is(client):
    body = show(client, "ei ta 1234567890 hobe")

    assert body["found"] == [{"type": "NUMBER", "score": 0.5}]


def test_the_same_number_twice_gets_the_same_token(client):
    body = show(client, f"{PHONE} ar {PHONE}")

    assert body["masked"] == "[PHONE_1] ar [PHONE_1]"


def test_an_empty_message_is_fine(client):
    assert show(client, "") == {"masked": "", "found": []}


def test_nothing_is_written_to_disk(client, tmp_path):
    show(client, f"amar number {PHONE} ar NID 1234567890123")

    assert list(tmp_path.iterdir()) == []


def test_each_request_starts_the_numbering_again(client):
    """Nothing is remembered between requests, so there is nothing to leak."""
    show(client, f"amar number {PHONE}")
    body = show(client, "amar number 01812345678")

    assert body["masked"] == "amar number [PHONE_1]"


def test_the_demo_shows_the_two_steps(client):
    """The page must show what the whole project is for: the AI asks, the
    customer agrees, and the AI never sees the number either time."""
    body = client.post(
        "/demo/chat",
        json={"messages": [f"Amar notun number {PHONE}, update kore den.", "yes"]},
    ).json()
    asked, agreed = body["turns"]

    assert asked["ai_saw"] == "Amar notun number [PHONE_1], update kore den."
    assert PHONE not in asked["ai_saw"]
    assert asked["status"] == "waiting for your yes"
    assert PHONE in asked["reply"], "the customer must see what they are agreeing to"

    assert agreed["status"] == "changed"
    assert body["number"] == PHONE


def test_the_demo_number_does_not_change_without_a_yes(client):
    body = client.post(
        "/demo/chat",
        json={"messages": [f"Amar notun number {PHONE}, update kore den."]},
    ).json()

    assert body["number"] != PHONE
    assert body["waiting"] is True


def test_the_demo_drops_the_change_if_the_answer_is_not_a_yes(client):
    body = client.post(
        "/demo/chat",
        json={"messages": [f"Amar notun number {PHONE}, update kore den.", "no thanks"]},
    ).json()

    assert body["number"] != PHONE
    assert body["waiting"] is False


def test_the_demo_refuses_a_very_long_conversation(client):
    answer = client.post("/demo/chat", json={"messages": ["hi"] * 50})

    assert answer.status_code == 422
    assert "hi" not in answer.text


def test_the_demo_chat_writes_nothing_to_disk(client, tmp_path):
    """The page promises it stores nothing. That has to stay true now that it
    holds a conversation."""
    before = sorted(p.name for p in tmp_path.iterdir())

    client.post("/demo/chat", json={"messages": [f"amar number {PHONE}", "yes"]})

    assert sorted(p.name for p in tmp_path.iterdir()) == before
