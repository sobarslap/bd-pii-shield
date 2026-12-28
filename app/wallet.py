"""HishabPay: a pretend mobile wallet, so the demo has something real to change.

The name is invented on purpose. This is not bKash, Nagad or any real service,
no real money ever moves, and the only thing stored is a phone number per
customer. Project 1 needs exactly one action: change a customer's number.
"""

from pathlib import Path

from app.db import connect

TABLE = "CREATE TABLE IF NOT EXISTS users (user_id TEXT PRIMARY KEY, phone TEXT NOT NULL)"


class UnknownUser(Exception):
    """Raised instead of quietly creating an account for a customer we never saw."""


class Wallet:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with connect(self.path) as connection:
            connection.execute(TABLE)

    def create(self, user_id: str, phone: str) -> None:
        with connect(self.path) as connection:
            connection.execute("INSERT OR REPLACE INTO users VALUES (?, ?)", (user_id, phone))

    def phone_of(self, user_id: str) -> str | None:
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT phone FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row[0] if row else None

    def set_phone(self, user_id: str, phone: str) -> None:
        with connect(self.path) as connection:
            changed = connection.execute(
                "UPDATE users SET phone = ? WHERE user_id = ?", (phone, user_id)
            ).rowcount
        if changed == 0:
            # A typed or guessed customer id must not quietly make a new account.
            raise UnknownUser(user_id)
