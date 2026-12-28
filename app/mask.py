"""Swaps real values for tokens before the message leaves, and puts them back
in the reply that goes to the customer.

The AI only ever sees the tokens.
"""

import re

from app.detect import detect
from app.vault import Vault

TOKEN = re.compile(r"\[([A-Z]+(?:_[A-Z]+)*)_\d+\]")


def mask(message: str, conversation_id: str, vault: Vault, user_id: str) -> str:
    pieces = []
    done = 0
    for entity in detect(message):
        pieces.append(message[done : entity.start])
        pieces.append(vault.token_for(conversation_id, user_id, entity.type, entity.value))
        done = entity.end
    pieces.append(message[done:])
    return "".join(pieces)


def restore(text: str, conversation_id: str, vault: Vault) -> str:
    """Puts the real values back. A token this conversation never had is left
    exactly as it is, because inventing a value would be worse than showing it."""

    def put_back(match: re.Match) -> str:
        value = vault.value_for(conversation_id, match.group())
        return value if value is not None else match.group()

    return TOKEN.sub(put_back, text)


def types_in(masked: str) -> list[str]:
    """Which kinds of data a masked message holds, read from its tokens. The log
    needs the kinds and must never be given the values."""
    return sorted({match.group(1) for match in TOKEN.finditer(masked)})
