"""The sealed envelope: the AI says which action to take and names a token, and
only our server turns that token back into a real value, after checking a list.

All values here are invented examples for the code.
"""

import pytest
from cryptography.fernet import Fernet

from app.mask import mask
from app.tools import ToolCall, run
from app.vault import Vault
from app.wallet import UnknownUser, Wallet

PHONE = "01712345678"
NID = "1234567890123"
OLD_PHONE = "01555555555"


@pytest.fixture
def shield(tmp_path):
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    wallet = Wallet(tmp_path / "wallet.db")
    wallet.create("u1", OLD_PHONE)

    # What the customer wrote, after the shield masked it.
    masked = mask(f"amar notun number {PHONE}", "chat-1", vault, "u1")
    assert masked == "amar notun number [PHONE_1]"
    return vault, wallet


def call(shield, arguments, tool="update_phone", conversation="chat-1", user="u1"):
    vault, wallet = shield
    return run(ToolCall(tool, arguments), conversation, user, vault, wallet)


def test_an_approved_token_updates_the_wallet(shield):
    _, wallet = shield

    result = call(shield, {"new_phone": "[PHONE_1]"})

    assert result.status == "done"
    assert wallet.phone_of("u1") == PHONE


def test_an_nid_token_may_not_be_used_as_a_phone(shield):
    vault, wallet = shield
    mask(f"amar NID {NID}", "chat-1", vault, "u1")

    result = call(shield, {"new_phone": "[NID_1]"})

    assert result.status == "refused"
    assert wallet.phone_of("u1") == OLD_PHONE


def test_a_tool_that_is_not_on_the_list_is_refused(shield):
    result = call(shield, {"body": "[PHONE_1]"}, tool="send_to_website")

    assert result.status == "refused"


def test_a_field_that_is_not_on_the_list_is_refused(shield):
    _, wallet = shield

    result = call(shield, {"send_copy_to": "[PHONE_1]"})

    assert result.status == "refused"
    assert wallet.phone_of("u1") == OLD_PHONE


def test_a_token_from_another_conversation_is_refused(shield):
    _, wallet = shield

    result = call(shield, {"new_phone": "[PHONE_1]"}, conversation="chat-2")

    assert result.status == "refused"
    assert wallet.phone_of("u1") == OLD_PHONE


def test_a_token_nobody_ever_made_is_refused(shield):
    result = call(shield, {"new_phone": "[PHONE_9]"})

    assert result.status == "refused"


def test_a_raw_number_from_the_model_is_refused(shield):
    """If the model writes a number itself, it either made it up or saw something
    it should not have. Either way we do not use it."""
    _, wallet = shield

    result = call(shield, {"new_phone": "01999999999"})

    assert result.status == "refused"
    assert wallet.phone_of("u1") == OLD_PHONE


def test_a_missing_field_is_refused(shield):
    assert call(shield, {}).status == "refused"


def test_an_unknown_customer_is_refused(shield):
    assert call(shield, {"new_phone": "[PHONE_1]"}, user="nobody").status == "refused"


def test_no_refusal_ever_repeats_a_real_value(shield):
    vault, _ = shield
    mask(f"amar NID {NID}", "chat-1", vault, "u1")

    refusals = [
        call(shield, {"new_phone": "[NID_1]"}),
        call(shield, {"body": "[PHONE_1]"}, tool="send_to_website"),
        call(shield, {"send_copy_to": "[PHONE_1]"}),
        call(shield, {"new_phone": "[PHONE_1]"}, conversation="chat-2"),
        call(shield, {"new_phone": "[PHONE_9]"}),
        call(shield, {"new_phone": PHONE}),
        call(shield, {"new_phone": "[PHONE_1]"}, user="nobody"),
    ]

    for refusal in refusals:
        assert refusal.status == "refused"
        assert PHONE not in refusal.reason
        assert NID not in refusal.reason
        assert OLD_PHONE not in refusal.reason


def test_the_wallet_refuses_a_customer_it_does_not_know(tmp_path):
    wallet = Wallet(tmp_path / "wallet.db")

    with pytest.raises(UnknownUser):
        wallet.set_phone("nobody", PHONE)


def test_a_name_token_may_not_be_used_as_a_phone(shield):
    """Names are hidden now, so a NAME token exists where it did not before.
    update_phone's field list accepts only PHONE, so the new type is refused
    without the list needing to name it."""
    vault, wallet = shield
    mask("nid te naam Md Karim Hossain", "chat-1", vault, "u1")

    result = call(shield, {"new_phone": "[NAME_1]"})

    assert result.status == "refused"
    assert wallet.phone_of("u1") == OLD_PHONE
