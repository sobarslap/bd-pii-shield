"""The record of who, why, when and which kinds of data, and the one call that
erases a customer. The log must never hold a real value.

All values here are invented examples for the code.
"""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.audit import AuditLog, erase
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


def test_the_erase_endpoint_returns_the_receipt(client):
    client.post("/chat", json={"conversation_id": "c1", "user_id": "u1",
                               "message": f"amar number {PHONE}"})

    response = client.post("/erase", json={"user_id": "u1"})

    assert response.status_code == 200
    assert response.json()["erased"]["vault_entries"] == 1
