"""Swaps real values for tokens before the message leaves, and puts them back
in the reply that goes to the customer.

The AI only ever sees the tokens.
"""

import re

from app.detect import detect
from app.vault import Vault

TOKEN = re.compile(r"\[([A-Z]+(?:_[A-Z]+)*)_\d+\]")

# shortcut: catches a web address with a scheme or a leading www. A bare
# "evil.example/path" is not caught. Upgrade if the model is ever allowed to
# write addresses the customer can click.
LINK = re.compile(r"(?:[a-z][a-z0-9+.-]*://|www\.)\S+", re.IGNORECASE)


def mask(message: str, conversation_id: str, vault: Vault, user_id: str) -> str:
    pieces = []
    done = 0
    for entity in detect(message):
        pieces.append(message[done : entity.start])
        pieces.append(vault.token_for(conversation_id, user_id, entity.type, entity.value))
        done = entity.end
    pieces.append(message[done:])
    return "".join(pieces)


def restore(text: str, conversation_id: str, vault: Vault, user_id: str) -> str:
    """Puts the real values back, for this customer and this conversation only.

    A token inside a web address is left alone. If the model can be talked into
    writing a token into a link, restoring it would hand the real value to
    whoever owns that address as soon as the customer clicks.

    A token this conversation never had is also left exactly as it is, because
    inventing a value would be worse than showing a token.
    """
    links = [link.span() for link in LINK.finditer(text)]

    def put_back(match: re.Match) -> str:
        if any(start < match.end() and match.start() < end for start, end in links):
            return match.group()

        value = vault.value_for(conversation_id, user_id, match.group())
        return value if value is not None else match.group()

    return TOKEN.sub(put_back, text)


def types_in(masked: str) -> list[str]:
    """Which kinds of data a masked message holds, read from its tokens. The log
    needs the kinds and must never be given the values."""
    return sorted({match.group(1) for match in TOKEN.finditer(masked)})
