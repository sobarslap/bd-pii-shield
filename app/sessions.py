"""Who is signed in, and how we know.

Until now `/chat` believed whatever `user_id` it was handed, so anyone who
could reach the server could act as anyone, and `/erase` would wipe any
customer you cared to name. That is the largest hole in the project and it is
worth being exact about what closes it and what does not.

Two separate things:

  The API key says which application is calling. It lives in .env and is
  shared with the one app allowed to use this service. A stranger on the
  internet has no key, so they cannot reach these endpoints at all.

  A session token says which customer that application has signed in. The app
  asks for a token for a user, and from then on the token decides whose
  account is touched. The caller never names a user again.

So this trusts the calling application to tell the truth about who is signed
in. That is the usual arrangement for a service sitting behind someone else's
app, and it is a real boundary: it stops outsiders, and it stops the model,
which is the thing the rest of the project is about. It is NOT the customer
proving who they are. A real deployment verifies the customer at the front
door, with a password or an OTP, before asking for a token here.

Tokens are stored as a hash. Someone who steals the database still cannot sign
in as anybody, because what is in there is not what you send.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.db import connect

TABLE = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL,
    expires_at TEXT NOT NULL
)
"""

LIFETIME = timedelta(hours=24)


def fingerprint(token: str) -> str:
    """What we store. Never the token itself."""
    return hashlib.sha256(token.encode()).hexdigest()


class Sessions:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with connect(self.path) as connection:
            connection.execute(TABLE)

    def create(self, user_id: str, lifetime: timedelta = LIFETIME) -> str:
        token = secrets.token_urlsafe(32)
        with connect(self.path) as connection:
            connection.execute(
                "INSERT INTO sessions VALUES (?, ?, ?)",
                (fingerprint(token), user_id, (datetime.now(UTC) + lifetime).isoformat()),
            )
        return token

    def user_for(self, token: str) -> str | None:
        """Who this token belongs to, or None if it is unknown or out of date."""
        if not token:
            return None
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT user_id, expires_at FROM sessions WHERE token_hash = ?",
                (fingerprint(token),),
            ).fetchone()
        if row is None:
            return None
        if datetime.fromisoformat(row[1]) <= datetime.now(UTC):
            return None
        return row[0]

    def forget(self, user_id: str) -> int:
        """Signs a customer out everywhere. Part of erasing them."""
        with connect(self.path) as connection:
            return connection.execute(
                "DELETE FROM sessions WHERE user_id = ?", (user_id,)
            ).rowcount
