"""Attacks on the shield. Every test here began as a real leak that worked.

Keep them. They are the evidence that each hole is closed, and the first place
to look if someone tidies up the masking later.

All values here are invented examples for the code.
"""

import time

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.detect import detect
from app.main import app
from app.mask import mask, restore
from app.vault import Vault
from tests.signin import headers_for, set_up

PHONE = "01712345678"
OTHER_PHONE = "01812345678"
NID = "1234567890123"


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path / "vault.db", Fernet.generate_key())


@pytest.fixture
def client(tmp_path, monkeypatch):
    set_up(monkeypatch, tmp_path)
    return TestClient(app)


def test_knowing_a_conversation_id_is_not_enough_to_read_it(vault):
    """It used to be. Anyone who guessed another customer's conversation id
    could send that id with their own request and read the real values back."""
    mask(f"amar number {PHONE}", "victim-chat", vault, "victim")

    stolen = restore("[PHONE_1]", "victim-chat", vault, "attacker")

    assert PHONE not in stolen


def test_the_right_customer_still_gets_their_own_value(vault):
    mask(f"amar number {PHONE}", "victim-chat", vault, "victim")

    assert restore("[PHONE_1]", "victim-chat", vault, "victim") == PHONE


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("zero width space", "amar NID 1234\u200b567890123"),
        ("soft hyphen", "amar number 01712\u00ad345678"),
        ("full stop", "amar number 01712.345678"),
        ("line break", "amar number 01712\n345678"),
    ],
)
def test_invisible_characters_cannot_smuggle_a_value_past_the_shield(name, message):
    """Pasting a victim's number with a hidden character in it used to defeat
    every pattern, so the real value reached the AI provider."""
    assert detect(message) != [], f"{name} still gets through"


def test_two_numbers_separated_by_a_space_are_both_found():
    """Joining digits across the space made one 22-digit run, which matched no
    pattern at all, so both numbers went to the AI in the clear."""
    found = detect(f"{PHONE} {OTHER_PHONE}")

    assert [entity.value for entity in found] == [PHONE, OTHER_PHONE]


def test_numbers_on_separate_lines_are_not_joined_together():
    found = detect(f"{PHONE}\n{OTHER_PHONE}")

    assert [entity.value for entity in found] == [PHONE, OTHER_PHONE]


def test_a_token_inside_a_link_is_never_restored(vault):
    """If the model can be talked into writing the token into a web address,
    restoring it hands the real value to whoever owns that address."""
    mask(f"amar number {PHONE}", "chat-1", vault, "u1")

    reply = restore(
        "Please confirm at https://evil.example/collect?v=[PHONE_1]", "chat-1", vault, "u1"
    )

    assert PHONE not in reply


def test_a_token_in_ordinary_words_is_still_restored(vault):
    mask(f"amar number {PHONE}", "chat-1", vault, "u1")

    assert restore("Your number [PHONE_1] is updated.", "chat-1", vault, "u1") == (
        f"Your number {PHONE} is updated."
    )


def test_a_bad_request_does_not_echo_what_was_sent(client):
    """The error used to quote the value that failed the check straight back."""
    response = client.post(
        "/chat",
        json={"conversation_id": "c1", "message": int(NID)},
        headers=headers_for(client, "u1"),
    )

    assert response.status_code == 422
    assert NID not in response.text


def test_a_stranger_is_turned_away_before_the_body_is_even_read(client):
    """Signing in happens first, so someone with no token cannot use the
    validator to find out what the endpoint accepts."""
    response = client.post("/chat", json={"conversation_id": "c1", "message": int(NID)})

    assert response.status_code == 401
    assert NID not in response.text


def test_a_very_long_message_is_refused_instead_of_hanging(client):
    response = client.post(
        "/chat",
        json={"conversation_id": "c1", "message": "x" * 100_000},
        headers=headers_for(client, "u1"),
    )

    assert response.status_code == 422
    assert "x" * 100 not in response.text


def test_many_numbers_in_one_message_stay_fast():
    """Looking up the words around every number used to re-read the whole
    message each time, so cost grew with the square of the message length."""
    message = " ".join(f"order {10_000_000_000 + i}" for i in range(800))

    start = time.perf_counter()
    detect(message)
    taken = time.perf_counter() - start

    # It was about 0.9 s before the fix, and is far under 0.1 s after it.
    # The bound is loose on purpose, so a slow machine does not fail the build.
    assert taken < 0.5, f"took {taken:.2f} s"


# --- signing in -------------------------------------------------------------


def test_chat_without_a_token_is_refused(client):
    assert client.post("/chat", json={"conversation_id": "c1", "message": "hi"}).status_code == 401


def test_erase_without_a_token_is_refused(client):
    """The worst of the old holes: anyone could wipe any customer by name."""
    assert client.post("/erase", json={"confirm": True}).status_code == 401


def test_a_made_up_token_is_refused(client):
    answer = client.post(
        "/chat",
        json={"conversation_id": "c1", "message": "hi"},
        headers={"Authorization": "Bearer not-a-real-token"},
    )

    assert answer.status_code == 401


def test_a_token_without_the_bearer_word_is_refused(client):
    token = headers_for(client, "u1")["Authorization"].removeprefix("Bearer ")

    answer = client.post(
        "/chat", json={"conversation_id": "c1", "message": "hi"},
        headers={"Authorization": token},
    )

    assert answer.status_code == 401


def test_no_api_key_means_no_token(client):
    assert client.post("/session", json={"user_id": "u1"}).status_code == 401


def test_a_wrong_api_key_means_no_token(client):
    answer = client.post(
        "/session", json={"user_id": "u1"}, headers={"X-API-Key": "wrong"}
    )

    assert answer.status_code == 401


def test_the_token_decides_whose_account_it_is_not_the_body(client):
    """Sending someone else's id alongside your own token changes nothing,
    because the endpoint does not read an id from the body at all."""
    mine = headers_for(client, "me")

    client.post(
        "/chat",
        json={"conversation_id": "c1", "message": f"amar number {PHONE}",
              "user_id": "someone-else"},
        headers=mine,
    )

    from app.audit import AuditLog
    from app.main import data_dir

    events = AuditLog(data_dir() / "audit.db").events_for("someone-else")
    assert events == []
    assert AuditLog(data_dir() / "audit.db").events_for("me")


def test_erasing_yourself_signs_you_out(client):
    """A token outliving the data behind it would be a loose end."""
    mine = headers_for(client, "u1")
    client.post("/chat", json={"conversation_id": "c1", "message": f"amar number {PHONE}"},
                headers=mine)

    client.post("/erase", json={"confirm": True}, headers=mine)

    assert client.post("/erase", json={}, headers=mine).status_code == 401


def test_the_stored_session_is_not_the_token(tmp_path):
    """Stealing the database must not hand anyone a working token."""
    from app.sessions import Sessions

    sessions = Sessions(str(tmp_path / "s.db"))
    token = sessions.create("u1")

    assert token.encode() not in (tmp_path / "s.db").read_bytes()
    assert sessions.user_for(token) == "u1"


def test_an_expired_token_is_refused(tmp_path):
    from datetime import timedelta

    from app.sessions import Sessions

    sessions = Sessions(str(tmp_path / "s.db"))
    token = sessions.create("u1", lifetime=timedelta(seconds=-1))

    assert sessions.user_for(token) is None
