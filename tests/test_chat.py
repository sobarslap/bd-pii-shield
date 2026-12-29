"""The whole path: customer message in, masked prompt to the model, real values
back in the reply. All values here are invented examples for the code.
"""

import pytest
from fastapi.testclient import TestClient

from app.llm import PHONE_TOKEN, ModelReply, ToolCall
from app.main import (
    NOTHING_CHANGED,
    PLEASE_WRITE_IN,
    app,
    get_model,
    get_wallet,
    vault_at,
)
from app.wallet import Wallet
from tests.signin import headers_for, set_up

PHONE = "01712345678"
NID = "1234567890123"


@pytest.fixture
def client(tmp_path, monkeypatch):
    set_up(monkeypatch, tmp_path)
    return TestClient(app)


def send(client, message, conversation_id="chat-1", user_id="u1"):
    response = client.post(
        "/chat",
        json={"conversation_id": conversation_id, "message": message},
        headers=headers_for(client, user_id),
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
    """The whole point of the project, end to end, in the two steps it takes."""
    wallet = Wallet(tmp_path / "wallet.db")
    wallet.create("u1", "01555555555")

    asked = send(client, f"Amar notun number {PHONE}, update kore den.")

    assert asked["action"]["status"] == "allowed"
    assert wallet.phone_of("u1") == "01555555555", "nothing may change before the customer agrees"
    assert PHONE in asked["reply"], "the customer must see the number they are agreeing to"

    done = send(client, "yes")

    assert done["action"] == {"status": "done", "tool": "update_phone", "reason": ""}
    assert wallet.phone_of("u1") == PHONE

    sent = (tmp_path / "sent_to_model.jsonl").read_text(encoding="utf-8")
    assert PHONE not in sent
    assert "[PHONE_1]" in sent


def test_the_customer_is_not_told_it_worked_when_it_did_not(client, tmp_path):
    Wallet(tmp_path / "wallet.db")  # the customer does not exist in it

    send(client, f"Amar notun number {PHONE}, update kore den.")
    body = send(client, "yes")

    assert body["action"]["status"] == "refused"
    assert "changed" not in body["reply"]
    assert PHONE not in body["action"]["reason"]


class SilentModel:
    """A model that acts but says nothing.

    Not invented for the test: qwen3:4b does this on nearly every tool call,
    because it spends its whole turn reasoning and then calls the tool.
    """

    name = "silent"
    handles_banglish = True

    def reply(self, prompt: str) -> ModelReply:
        token = PHONE_TOKEN.search(prompt)
        assert token is not None
        return ModelReply(
            text="", tool_call=ToolCall("update_phone", {"new_phone": token.group()})
        )


def test_an_action_with_no_words_still_gets_an_answer(client):
    """An empty reply looks broken to the customer, even when the change worked."""
    get_wallet().create("u1", "01555555555")
    app.dependency_overrides[get_model] = SilentModel

    try:
        body = send(client, f"amar notun number {PHONE}, update koren")
    finally:
        app.dependency_overrides.clear()

    assert body["action"]["status"] == "allowed"
    assert body["reply"].strip() != ""

    using(SilentModel)
    try:
        done = send(client, "yes")
    finally:
        app.dependency_overrides.clear()

    assert done["action"]["status"] == "done"
    assert done["reply"].strip() != ""
    assert get_wallet().phone_of("u1") == PHONE


class DoesNothingModel:
    """Answers politely and takes no action.

    This is exactly what qwen2.5:3b did with a Banglish request to change a
    number, four times out of four. See evals/compare_models.py.
    """

    name = "does-nothing"
    handles_banglish = False  # stands for qwen2.5:3b

    def reply(self, prompt: str) -> ModelReply:
        return ModelReply(text="Thik ache, ami dekhchi.", tool_call=None)


def using(model_class):
    app.dependency_overrides[get_model] = model_class


def test_a_change_that_silently_did_not_happen_is_owned_up_to(client):
    """The worst outcome is a customer believing their number changed."""
    using(DoesNothingModel)
    try:
        body = send(client, f"Amar notun number {PHONE}, update kore den.")
    finally:
        app.dependency_overrides.clear()

    assert body["action"] is None
    assert body["notice"] is not None
    assert "not changed" in body["notice"]


def test_no_notice_when_the_change_actually_happened(client):
    get_wallet().create("u1", "01555555555")
    using(SilentModel)
    try:
        body = send(client, f"amar notun number {PHONE}, update koren")
    finally:
        app.dependency_overrides.clear()

    assert body["action"]["status"] == "allowed"
    assert body["notice"] is None


def test_no_notice_for_a_message_that_asked_for_nothing(client):
    using(DoesNothingModel)
    try:
        body = send(client, "Hello, what are your opening hours?")
    finally:
        app.dependency_overrides.clear()

    assert body["notice"] is None


def test_nothing_changed_is_not_said_when_no_change_was_asked_for(client):
    """Renamed and split after the Banglish list was fixed.

    This used to assert there was no notice at all, and it passed only because
    the word list could not see that "amar number ..., eta ki thik ache?" is
    Banglish. It is. The two notices were always separate: one says a change
    was ignored, the other says the model is poor at this language. Only the
    first depends on a change having been asked for, so only the first is
    absent here. Asserting both sides is stricter than the original.
    """
    using(DoesNothingModel)
    try:
        body = send(client, f"amar number {PHONE}, eta ki thik ache?")
    finally:
        app.dependency_overrides.clear()

    assert NOTHING_CHANGED not in (body["notice"] or "")
    assert PLEASE_WRITE_IN in body["notice"]


def test_a_banglish_message_is_told_which_languages_work(client):
    """With a model that misses Banglish, the customer hears both things:
    nothing changed, and why it is likely to happen again."""
    using(DoesNothingModel)
    try:
        body = send(client, f"Amar notun number {PHONE}, update kore den.")
    finally:
        app.dependency_overrides.clear()

    assert "not changed" in body["notice"]
    assert "Bangla or English" in body["notice"]


def test_a_capable_model_never_asks_anyone_to_change_language(client):
    get_wallet().create("u1", "01555555555")
    using(SilentModel)
    try:
        body = send(client, f"Amar notun number {PHONE}, update kore den.")
    finally:
        app.dependency_overrides.clear()

    assert body["action"]["status"] == "allowed"
    assert body["notice"] is None


def test_an_english_message_is_never_asked_to_change_language(client):
    using(DoesNothingModel)
    try:
        body = send(client, f"Please change my phone number to {PHONE}.")
    finally:
        app.dependency_overrides.clear()

    assert "not changed" in body["notice"]
    assert "Bangla or English" not in body["notice"]


def test_erase_without_confirm_only_says_what_would_go(client):
    who = headers_for(client, "u1")
    client.post("/chat", json={"conversation_id": "c1",
                               "message": "my number is 01712345678"}, headers=who)

    answer = client.post("/erase", json={}, headers=who).json()

    assert answer["confirmed"] is False
    assert answer["would_erase"]["vault_entries"] >= 1
    # Nothing went: asking again still reports the same thing to erase.
    again = client.post("/erase", json={}, headers=who).json()
    assert again["would_erase"] == answer["would_erase"]


def test_erase_with_confirm_actually_erases(client):
    who = headers_for(client, "u1")
    client.post("/chat", json={"conversation_id": "c1",
                               "message": "my number is 01712345678"}, headers=who)

    receipt = client.post("/erase", json={"confirm": True}, headers=who).json()

    assert receipt["confirmed"] is True
    assert receipt["erased"]["vault_entries"] >= 1
    assert client.post("/erase", json={}, headers=headers_for(client, "u1")).json()[
        "would_erase"
    ] == {
        "vault_entries": 0, "log_events": 0
    }
