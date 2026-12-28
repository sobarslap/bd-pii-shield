"""All values here are invented examples for the code, not test-set messages."""

from datetime import timedelta

import pytest
from cryptography.fernet import Fernet

from app.mask import mask, restore
from app.vault import Vault

PHONE = "01712345678"
OTHER_PHONE = "01812345678"


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path / "vault.db", Fernet.generate_key())


def test_a_phone_number_becomes_a_token(vault):
    assert mask(f"amar number {PHONE}", "chat-1", vault, "u1") == "amar number [PHONE_1]"


def test_the_real_value_is_not_in_the_masked_message(vault):
    masked = mask(f"NID 1234567890123 ar phone {PHONE}", "chat-1", vault, "u1")

    assert PHONE not in masked
    assert "1234567890123" not in masked


def test_the_same_number_twice_gets_the_same_token(vault):
    masked = mask(f"{PHONE} ei number ta, abar {PHONE}", "chat-1", vault, "u1")

    assert masked == "[PHONE_1] ei number ta, abar [PHONE_1]"


def test_two_different_numbers_get_different_tokens(vault):
    masked = mask(f"amar {PHONE} ar bou er {OTHER_PHONE}", "chat-1", vault, "u1")

    assert masked == "amar [PHONE_1] ar bou er [PHONE_2]"


def test_each_type_counts_on_its_own(vault):
    masked = mask(f"NID 1234567890123, phone {PHONE}", "chat-1", vault, "u1")

    assert masked == "NID [NID_1], phone [PHONE_1]"


def test_the_reply_gets_the_real_number_back(vault):
    mask(f"amar number {PHONE}", "chat-1", vault, "u1")

    assert restore("Your number [PHONE_1] is updated", "chat-1", vault, "u1") == (
        f"Your number {PHONE} is updated"
    )


def test_a_token_from_another_conversation_is_not_restored(vault):
    mask(f"amar number {PHONE}", "chat-1", vault, "u1")

    assert restore("[PHONE_1]", "chat-2", vault, "u1") == "[PHONE_1]"


def test_an_unknown_token_is_left_alone(vault):
    assert restore("see [PHONE_9]", "chat-1", vault, "u1") == "see [PHONE_9]"


def test_an_expired_entry_is_not_restored(tmp_path):
    expired = Vault(tmp_path / "v.db", Fernet.generate_key(), lifetime=timedelta(seconds=-1))
    mask(f"amar number {PHONE}", "chat-1", expired, "u1")

    assert restore("[PHONE_1]", "chat-1", expired, "u1") == "[PHONE_1]"


def test_the_database_file_never_holds_the_raw_value(tmp_path):
    path = tmp_path / "vault.db"
    store = Vault(path, Fernet.generate_key())
    mask(f"amar number {PHONE}", "chat-1", store, "u1")

    assert PHONE.encode() not in path.read_bytes()


def test_a_message_with_nothing_to_hide_is_unchanged(vault):
    assert mask("order 1234567890 kothay?", "chat-1", vault, "u1") == "order 1234567890 kothay?"
