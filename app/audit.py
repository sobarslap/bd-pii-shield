"""The record of what we did with personal data, and the one call that erases a
customer.

It keeps four things: who, why, when, and which kinds of data were involved. It
never keeps a value. That is deliberate: this file should be readable by an
auditor, a manager or the customer without any of them seeing anyone's number.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from app.db import connect
from app.vault import Vault

TABLE = """
CREATE TABLE IF NOT EXISTS events (
    at              TEXT NOT NULL,
    user_id         TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    purpose         TEXT NOT NULL,
    data_types      TEXT NOT NULL,
    outcome         TEXT NOT NULL
)
"""

CANNOT_BE_ERASED = [
    "Anything already sent to the AI provider. What we sent was masked, so it holds "
    "tokens such as [PHONE_1] rather than real values. If the shield missed a value, "
    "that value was sent, and deleting our copy cannot call it back.",
    "Our own record of what was sent to the model, which we keep as evidence. It holds "
    "masked text only.",
    "The customer's current phone number in the wallet. That is the service itself, "
    "not a copy kept for the AI, so erasing it is a different request.",
    "Copies already made elsewhere, such as backups, exports, or anything a person "
    "wrote down.",
]


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with connect(self.path) as connection:
            connection.execute(TABLE)

    def record(
        self,
        user_id: str,
        conversation_id: str,
        purpose: str,
        data_types: list[str],
        outcome: str = "",
    ) -> None:
        """Only ever told the kinds of data, never the data."""
        with connect(self.path) as connection:
            connection.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)",
                (
                    datetime.now(UTC).isoformat(),
                    user_id,
                    conversation_id,
                    purpose,
                    json.dumps(sorted(set(data_types))),
                    outcome,
                ),
            )

    def events_for(self, user_id: str) -> list[dict]:
        with connect(self.path) as connection:
            rows = connection.execute(
                "SELECT at, user_id, conversation_id, purpose, data_types, outcome"
                " FROM events WHERE user_id = ? ORDER BY at",
                (user_id,),
            ).fetchall()

        return [
            {
                "at": row[0],
                "user_id": row[1],
                "conversation_id": row[2],
                "purpose": row[3],
                "data_types": json.loads(row[4]),
                "outcome": row[5],
            }
            for row in rows
        ]

    def count_for(self, user_id: str) -> int:
        """How many events this customer has, without removing any."""
        with connect(self.path) as connection:
            return connection.execute(
                "SELECT COUNT(*) FROM events WHERE user_id = ?", (user_id,)
            ).fetchone()[0]

    def forget(self, user_id: str) -> int:
        with connect(self.path) as connection:
            return connection.execute(
                "DELETE FROM events WHERE user_id = ?", (user_id,)
            ).rowcount


def preview_erase(user_id: str, vault: Vault, log: AuditLog) -> dict:
    """What erasing would remove, removing nothing.

    Erasing cannot be undone, and until now one call with a mistyped id would
    wipe the wrong customer with no warning and no way back. Asking first is
    the cheapest guard there is.
    """
    return {
        "user_id": user_id,
        "confirmed": False,
        "would_erase": {
            "vault_entries": vault.count_for(user_id),
            "log_events": log.count_for(user_id),
        },
        "cannot_be_erased": CANNOT_BE_ERASED,
        "to_go_ahead": "send the same request again with \"confirm\": true",
    }


def erase(user_id: str, vault: Vault, log: AuditLog) -> dict:
    """Removes everything we hold about one customer, and says what is left.

    A receipt that only listed what went is a half-truth. Masking is the real
    protection, because it happened before anything was sent; deleting afterwards
    cannot reach what already left.
    """
    return {
        "user_id": user_id,
        "at": datetime.now(UTC).isoformat(),
        "erased": {
            "vault_entries": vault.forget(user_id),
            "log_events": log.forget(user_id),
        },
        "cannot_be_erased": CANNOT_BE_ERASED,
    }
