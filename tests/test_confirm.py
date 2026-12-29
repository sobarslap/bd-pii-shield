"""The customer's second yes.

Two things are tested here: that a yes is read from the customer and nobody
else, and that anything short of a clear yes changes nothing.
"""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.confirm import Confirmations, is_confirmation
from app.main import app, get_wallet, vault_at, waiting_at, wallet_at

PHONE = "01712345678"
OTHER = "01998887766"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PII_SHIELD_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("PII_SHIELD_DATA", str(tmp_path))
    vault_at.cache_clear()
    wallet_at.cache_clear()
    waiting_at.cache_clear()
    return TestClient(app)


def say(client, message, conversation_id="c1", user_id="u1"):
    answer = client.post(
        "/chat",
        json={"conversation_id": conversation_id, "message": message, "user_id": user_id},
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.mark.parametrize(
    "message",
    ["yes", "YES", "ok", "Ha", "ji", "thik ache", "yes please", "হ্যাঁ", "আচ্ছা", "confirm"],
)
def test_a_clear_yes_is_understood(message):
    assert is_confirmation(message) is True, message


@pytest.mark.parametrize(
    "message",
    [
        "no",
        "na",
        "cancel",
        "ok but send it to another number instead please",  # too long to be a yes
        "no thanks",
        "yes no",  # no wins
        "",
        "what do you mean?",
        "amar onno number ta use korun",
    ],
)
def test_anything_short_of_a_yes_is_not_one(message):
    """Missing a yes is safe: the customer is asked again. Inventing one is not."""
    assert is_confirmation(message) is False, message


def test_the_number_does_not_change_until_the_customer_says_yes(client):
    get_wallet().create("u1", PHONE)

    say(client, f"amar notun number {OTHER}, update kore den")

    assert get_wallet().phone_of("u1") == PHONE, "asked for, not agreed to"

    say(client, "yes")

    assert get_wallet().phone_of("u1") == OTHER


def test_saying_no_leaves_the_number_alone(client):
    get_wallet().create("u1", PHONE)
    say(client, f"amar notun number {OTHER}, update kore den")

    say(client, "na, thak")

    assert get_wallet().phone_of("u1") == PHONE


def test_a_later_yes_cannot_finish_an_abandoned_change(client):
    """Anything that is not a yes cancels it, so a yes to something else
    entirely can never land on a change the customer has moved on from."""
    get_wallet().create("u1", PHONE)
    say(client, f"amar notun number {OTHER}, update kore den")

    say(client, "what are your opening hours?")
    say(client, "yes")

    assert get_wallet().phone_of("u1") == PHONE


def test_another_customer_cannot_confirm_your_change(client):
    get_wallet().create("u1", PHONE)
    get_wallet().create("u2", "01555555555")
    say(client, f"amar notun number {OTHER}, update kore den", user_id="u1")

    say(client, "yes", user_id="u2")

    assert get_wallet().phone_of("u1") == PHONE
    assert get_wallet().phone_of("u2") == "01555555555"


def test_a_yes_with_nothing_waiting_changes_nothing(client):
    get_wallet().create("u1", PHONE)

    body = say(client, "yes")

    assert body["action"] is None
    assert get_wallet().phone_of("u1") == PHONE


def test_the_customer_is_shown_the_real_number_before_agreeing(client):
    get_wallet().create("u1", PHONE)

    body = say(client, f"amar notun number {OTHER}, update kore den")

    assert OTHER in body["reply"], "they cannot agree to a number they cannot see"
    assert "[PHONE_" not in body["reply"]


def test_a_change_waiting_too_long_expires(tmp_path):
    from datetime import timedelta

    waiting = Confirmations(str(tmp_path / "w.db"), lifetime=timedelta(seconds=-1))
    waiting.remember("c1", "u1", "update_phone", "new_phone", "[PHONE_1]")

    assert waiting.waiting_for("c1", "u1") is None


def test_a_new_request_replaces_the_one_before_it(tmp_path):
    waiting = Confirmations(str(tmp_path / "w.db"))
    waiting.remember("c1", "u1", "update_phone", "new_phone", "[PHONE_1]")
    waiting.remember("c1", "u1", "update_phone", "new_phone", "[PHONE_2]")

    held = waiting.waiting_for("c1", "u1")

    assert held is not None
    assert held.token == "[PHONE_2]"  # noqa: S105  (a placeholder, never a secret)
