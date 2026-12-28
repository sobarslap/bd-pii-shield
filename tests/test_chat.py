"""The whole path: customer message in, masked prompt to the model, real values
back in the reply. All values here are invented examples for the code.
"""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.main import app, vault_at, wallet_at
from app.wallet import Wallet

PHONE = "01712345678"
NID = "1234567890123"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("PII_SHIELD_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("PII_SHIELD_DATA", str(tmp_path))
    vault_at.cache_clear()
    wallet_at.cache_clear()
    return TestClient(app)


def send(client, message, conversation_id="chat-1", user_id="u1"):
    response = client.post(
        "/chat",
        json={"conversation_id": conversation_id, "message": message, "user_id": user_id},
    )

    assert response.status_code == 200, response.text
    return response.json()


def test_the_model_is_sent_a_token_not_the_number(client):
    body = send(client, f"amar notun number {PHONE}, update koren")

    assert body["masked_message"] == "amar notun number [PHONE_1], update koren"


def test_the_customer_gets_the_real_number_back(client):
    body = send(client, f"amar number {PHONE}")

    assert PHONE in body["reply"]
    assert "[PHONE_1]" not in body["reply"]


def test_the_saved_copy_of_the_prompt_holds_no_real_value(client, tmp_path):
    send(client, f"amar number {PHONE} ar NID {NID}")

    saved = (tmp_path / "sent_to_model.jsonl").read_text(encoding="utf-8")

    assert PHONE not in saved
    assert NID not in saved
    assert "[PHONE_1]" in saved and "[NID_1]" in saved


def test_a_token_typed_by_a_customer_in_another_chat_restores_nothing(client):
    send(client, f"amar number {PHONE}", "chat-1")
    body = send(client, "ki obostha [PHONE_1]?", "chat-2")

    assert PHONE not in body["reply"]


def test_a_missing_key_stops_the_server_with_a_clear_message(tmp_path, monkeypatch):
    monkeypatch.delenv("PII_SHIELD_KEY", raising=False)
    monkeypatch.setenv("PII_SHIELD_DATA", str(tmp_path))
    vault_at.cache_clear()

    with pytest.raises(RuntimeError, match="PII_SHIELD_KEY"):
        TestClient(app).post("/chat", json={"conversation_id": "c", "message": "hi"})


def test_the_phone_is_updated_without_the_model_ever_seeing_it(client, tmp_path):
    """The whole point of the project, end to end."""
    wallet = Wallet(tmp_path / "wallet.db")
    wallet.create("u1", "01555555555")

    body = send(client, f"Amar notun number {PHONE}, update kore den.")

    assert body["action"] == {"status": "done", "tool": "update_phone", "reason": ""}
    assert wallet.phone_of("u1") == PHONE

    sent = (tmp_path / "sent_to_model.jsonl").read_text(encoding="utf-8")
    assert PHONE not in sent
    assert "[PHONE_1]" in sent


def test_the_customer_is_not_told_it_worked_when_it_did_not(client, tmp_path):
    Wallet(tmp_path / "wallet.db")  # the customer does not exist in it

    body = send(client, f"Amar notun number {PHONE}, update kore den.")

    assert body["action"]["status"] == "refused"
    assert "updated" not in body["reply"]
    assert PHONE not in body["action"]["reason"]
