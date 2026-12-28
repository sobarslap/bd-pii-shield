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
