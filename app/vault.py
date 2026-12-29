"""Keeps the real values, encrypted, with a time limit.

The AI never sees anything in here. The shield puts a token such as [PHONE_1]
into the message, and only this vault can turn that token back into the real
value. Each token belongs to one conversation, so a token from another
conversation means nothing here.
"""

import hmac
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.db import connect

DEFAULT_LIFETIME = timedelta(hours=24)

TABLE = """
CREATE TABLE IF NOT EXISTS vault (
    conversation_id TEXT NOT NULL,
    user_id         TEXT NOT NULL,
    token           TEXT NOT NULL,
    type            TEXT NOT NULL,
    value_hash      TEXT NOT NULL,
    secret          BLOB NOT NULL,
    expires_at      TEXT NOT NULL,
    PRIMARY KEY (conversation_id, token)
)
"""


class Vault:
    def __init__(self, path: str | Path, key: bytes, lifetime: timedelta = DEFAULT_LIFETIME):
        self.path = str(path)
        self.key = key
        self.fernet = Fernet(key)
        self.lifetime = lifetime
        with connect(self.path) as connection:
            connection.execute(TABLE)

    def _hash(self, type_: str, value: str) -> str:
        """Lets us spot a value we have already stored without keeping it in the
        clear. It needs the key, so the database alone cannot be searched."""
        return hmac.new(self.key, f"{type_}:{value}".encode(), "sha256").hexdigest()

    def token_for(self, conversation_id: str, user_id: str, type_: str, value: str) -> str:
        """The token for this value, the same one every time within a conversation.

        The customer is written down too, so erasing them later cannot miss a row."""
        value_hash = self._hash(type_, value)
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT token FROM vault WHERE conversation_id = ? AND value_hash = ?",
                (conversation_id, value_hash),
            ).fetchone()
            if row is not None:
                return row[0]

            already_used = connection.execute(
                "SELECT COUNT(*) FROM vault WHERE conversation_id = ? AND type = ?",
                (conversation_id, type_),
            ).fetchone()[0]
            token = f"[{type_}_{already_used + 1}]"

            connection.execute(
                "INSERT INTO vault VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    conversation_id,
                    user_id,
                    token,
                    type_,
                    value_hash,
                    self.fernet.encrypt(value.encode()),
                    (datetime.now(UTC) + self.lifetime).isoformat(),
                ),
            )
            return token

    def value_for(self, conversation_id: str, user_id: str, token: str) -> str | None:
        """The real value, or None if that token is not this customer's in this
        conversation, or the entry has expired. None is always safe: the caller
        leaves the token in place rather than guessing.

        The customer is checked as well as the conversation. Without that, a
        conversation id worked like a password: anyone who guessed another
        customer's id could send it with their own request and read the values.
        """
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT secret, expires_at FROM vault"
                " WHERE conversation_id = ? AND user_id = ? AND token = ?",
                (conversation_id, user_id, token),
            ).fetchone()

        if row is None or datetime.fromisoformat(row[1]) <= datetime.now(UTC):
            return None
        try:
            return self.fernet.decrypt(row[0]).decode()
        except InvalidToken:
            return None  # wrong key: we cannot read it, and we must not guess

    def count_for(self, user_id: str) -> int:
        """How many entries this customer has, without touching them.

        Erasing is final, so it has to be possible to see what would go first.
        """
        with connect(self.path) as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM vault WHERE user_id = ?", (user_id,)
            ).fetchone()[0]

    def forget(self, user_id: str) -> int:
        """Removes every entry belonging to one customer. Returns how many went."""
        with connect(self.path) as connection:
            return connection.execute(
                "DELETE FROM vault WHERE user_id = ?", (user_id,)
            ).rowcount


class MemoryVault:
    """The same two methods as Vault, but nothing is written anywhere and the
    whole thing is thrown away when the request ends.

    The demo page uses this, so the demo stores nothing and needs no key.
    """

    def __init__(self) -> None:
        self._tokens: dict[tuple[str, str], str] = {}
        self._values: dict[str, str] = {}

    def token_for(self, conversation_id: str, user_id: str, type_: str, value: str) -> str:
        key = (type_, value)
        if key not in self._tokens:
            same_type = sum(1 for existing, _ in self._tokens if existing == type_)
            token = f"[{type_}_{same_type + 1}]"
            self._tokens[key] = token
            self._values[token] = value
        return self._tokens[key]

    def value_for(self, conversation_id: str, user_id: str, token: str) -> str | None:
        return self._values.get(token)
