"""The record of who, why, when and which kinds of data, and the one call that
erases a customer. The log must never hold a real value.

All values here are invented examples for the code.
"""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.audit import AuditLog, erase, preview_erase
from app.main import app, vault_at, wallet_at
from app.mask import mask, restore
from app.vault import Vault

PHONE = "01712345678"
NID = "1234567890123"


@pytest.fixture
def log(tmp_path):
    return AuditLog(tmp_path / "audit.db")


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path / "vault.db", Fernet.generate_key())


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PII_SHIELD_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("PII_SHIELD_DATA", str(tmp_path))
    vault_at.cache_clear()
    wallet_at.cache_clear()
    return TestClient(app)


def test_the_log_keeps_who_why_when_and_which_types(log):
    log.record("u1", "chat-1", "customer support chat", ["PHONE", "NID"])

    [event] = log.events_for("u1")

    assert event["user_id"] == "u1"
    assert event["conversation_id"] == "chat-1"
    assert event["purpose"] == "customer support chat"
    assert event["data_types"] == ["NID", "PHONE"]  # kept in a fixed order
    assert event["at"].startswith("20")


def test_the_log_holds_no_raw_value_after_a_real_chat(client, tmp_path):
    client.post("/chat", json={"conversation_id": "c1", "user_id": "u1",
                               "message": f"amar number {PHONE} ar NID {NID}"})

    written = (tmp_path / "audit.db").read_bytes()

    assert PHONE.encode() not in written
    assert NID.encode() not in written
    assert b"PHONE" in written  # the kind of data is recorded, the value is not


def test_a_chat_and_an_action_are_both_recorded(client, tmp_path):
    """Both steps are written down separately: what the model asked for, and
    what the customer agreed to. Who authorised a change is the question an
    audit log exists to answer."""
    client.post("/chat", json={"conversation_id": "c1", "user_id": "u1",
                               "message": f"amar notun number {PHONE}, update kore den"})
    client.post("/chat", json={"conversation_id": "c1", "user_id": "u1", "message": "yes"})

    purposes = [event["purpose"] for event in AuditLog(tmp_path / "audit.db").events_for("u1")]

    assert "customer support chat" in purposes
    assert "ask to update phone number" in purposes
    assert "update phone number, confirmed by the customer" in purposes


def test_erase_removes_the_vault_entries_and_the_log(log, vault):
    mask(f"amar number {PHONE}", "chat-1", vault, "u1")
    log.record("u1", "chat-1", "customer support chat", ["PHONE"])

    receipt = erase("u1", vault, log)

    assert receipt["erased"] == {"vault_entries": 1, "log_events": 1}
    assert log.events_for("u1") == []
    assert restore("[PHONE_1]", "chat-1", vault, "u1") == "[PHONE_1]"


def test_erase_leaves_another_customer_alone(log, vault):
    mask(f"amar number {PHONE}", "chat-1", vault, "u1")
    mask("amar number 01812345678", "chat-2", vault, "u2")
    log.record("u2", "chat-2", "customer support chat", ["PHONE"])

    erase("u1", vault, log)

    assert restore("[PHONE_1]", "chat-2", vault, "u2") == "01812345678"
    assert len(log.events_for("u2")) == 1


def test_the_receipt_says_what_cannot_be_erased(log, vault):
    receipt = erase("u1", vault, log)

    cannot = " ".join(receipt["cannot_be_erased"]).lower()

    assert "ai" in cannot
    assert receipt["user_id"] == "u1"
    assert receipt["at"].startswith("20")


def test_erasing_an_unknown_customer_is_not_an_error(log, vault):
    receipt = erase("nobody", vault, log)

    assert receipt["erased"] == {"vault_entries": 0, "log_events": 0}


def test_the_erase_endpoint_asks_before_it_erases(client):
    """Was one step, now two. Rewritten for the change, and made stricter: it
    now also proves the first call leaves everything where it was."""
    client.post("/chat", json={"conversation_id": "c1", "user_id": "u1",
                               "message": f"amar number {PHONE}"})

    asked = client.post("/erase", json={"user_id": "u1"})
    assert asked.status_code == 200
    assert asked.json()["confirmed"] is False
    assert asked.json()["would_erase"]["vault_entries"] == 1

    # Nothing has gone yet.
    assert client.post("/erase", json={"user_id": "u1"}).json()["would_erase"][
        "vault_entries"
    ] == 1

    done = client.post("/erase", json={"user_id": "u1", "confirm": True})
    assert done.status_code == 200
    assert done.json()["confirmed"] is True
    assert done.json()["erased"]["vault_entries"] == 1


def test_a_preview_removes_nothing(log, vault):
    vault.token_for("c1", "u1", "PHONE", "01712345678")
    log.record("u1", "c1", "customer support chat", ["PHONE"])

    answer = preview_erase("u1", vault, log)

    assert answer["confirmed"] is False
    assert answer["would_erase"] == {"vault_entries": 1, "log_events": 1}
    # Still all there.
    assert vault.count_for("u1") == 1
    assert log.count_for("u1") == 1


def test_a_preview_says_how_to_go_ahead(log, vault):
    assert "confirm" in preview_erase("u1", vault, log)["to_go_ahead"]


def test_a_preview_also_says_what_cannot_be_erased(log, vault):
    """Knowing what survives matters most before you decide, not after."""
    assert preview_erase("u1", vault, log)["cannot_be_erased"]


def test_counting_does_not_remove(log, vault):
    vault.token_for("c1", "u1", "PHONE", "01712345678")
    log.record("u1", "c1", "customer support chat", ["PHONE"])
    for _ in range(3):
        assert vault.count_for("u1") == 1
        assert log.count_for("u1") == 1
