"""The customer's second yes, before anything touches their account.

Why this exists. Every other guard in this project checks that an action is
*permitted*: the tool is on the list, the field may hold that type, the token
belongs to this conversation. None of them checks that the customer actually
*wanted* it. On a small model that gap is real. qwen2.5:3b, asked "Ki vabe amar
number change korbo?" (how do I change my number?), calls update_phone anyway,
and every permission check passes, because the request is perfectly formed. It
is simply an answer to a question nobody asked.

So an account change now happens in two steps. The model can ask for one. Only
the customer can let it happen, and only by saying yes to the specific change
in their own next message. The model cannot say yes on their behalf: the yes is
read from what the customer typed, never from what the model wrote.

That makes this guard independent of the model. A better model asks for fewer
silly changes; it does not get to skip the yes.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.db import connect

# A confirmation is short. Requiring that stops a yes being read out of the
# middle of a longer sentence, such as "ok but send it to another number".
# Failing to notice a yes is safe: nothing happens and the customer is asked
# again. Reading one that was not there is not safe.
MOST_WORDS = 6

# Split on spaces and strip punctuation, rather than matching "word
# characters". Python counts a Bangla combining mark as a non-word character,
# so a pattern like \w+ tears "হ্যাঁ" into pieces and the yes is never seen.
PUNCTUATION = "!?.,;:()[]{}'\"“”‘’-–—।|/\\"


def words_in(message: str) -> list[str]:
    found = (piece.strip(PUNCTUATION).lower() for piece in message.split())
    return [word for word in found if word]

YES = frozenset(
    """
    yes yeah yep yup ok okay okey confirm confirmed correct right sure please
    ha haa hae hya hyan hain ji jee accha achha acha thik thikache
    হ্যাঁ হা হ্যা জি জী ঠিক আচ্ছা নিশ্চিত করুন কর
    """.split()
)

# Checked first. "no" beats "yes" in the same message, always.
NO = frozenset(
    """
    no nope nah cancel stop dont don wait wrong
    na nai thamun thamo bad baad lagbe_na
    না নাই বাতিল থামুন বন্ধ ভুল
    """.split()
)

# Long enough for a customer to read a number and answer, short enough that an
# abandoned conversation cannot be finished by someone else later.
LIFETIME = timedelta(minutes=10)


def is_confirmation(message: str) -> bool:
    """Did the customer say yes to what they were just asked?

    Give this the message the CUSTOMER typed. Never anything the model wrote:
    the whole point is that the model cannot agree on their behalf.
    """
    words = words_in(message)
    if not words or len(words) > MOST_WORDS:
        return False
    if any(word in NO for word in words):
        return False
    return any(word in YES for word in words)


@dataclass(frozen=True)
class Waiting:
    tool: str
    field: str
    token: str


class Confirmations:
    """Changes asked for but not yet agreed to, one per conversation.

    Only the token is kept, never the value. The value stays in the vault, and
    is looked up again when the customer says yes, so a change that is agreed
    to is checked a second time against a vault that may have expired.
    """

    def __init__(self, path: str, lifetime: timedelta = LIFETIME):
        self._path = path
        self._lifetime = lifetime
        with connect(self._path) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS waiting (
                       conversation_id TEXT NOT NULL,
                       user_id TEXT NOT NULL,
                       tool TEXT NOT NULL,
                       field TEXT NOT NULL,
                       token TEXT NOT NULL,
                       expires_at TEXT NOT NULL,
                       PRIMARY KEY (conversation_id, user_id))"""
            )

    def remember(
        self, conversation_id: str, user_id: str, tool: str, field: str, token: str
    ) -> None:
        """Keeps one change per conversation. A new request replaces the old,
        so a stale yes can never land on something the customer forgot about."""
        expires = (datetime.now(UTC) + self._lifetime).isoformat()
        with connect(self._path) as db:
            db.execute(
                """INSERT INTO waiting
                   (conversation_id, user_id, tool, field, token, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (conversation_id, user_id) DO UPDATE SET
                     tool = excluded.tool, field = excluded.field,
                     token = excluded.token, expires_at = excluded.expires_at""",
                (conversation_id, user_id, tool, field, token, expires),
            )

    def waiting_for(self, conversation_id: str, user_id: str) -> Waiting | None:
        with connect(self._path) as db:
            row = db.execute(
                """SELECT tool, field, token FROM waiting
                   WHERE conversation_id = ? AND user_id = ? AND expires_at > ?""",
                (conversation_id, user_id, datetime.now(UTC).isoformat()),
            ).fetchone()
        return Waiting(*row) if row else None

    def forget(self, conversation_id: str, user_id: str) -> None:
        with connect(self._path) as db:
            db.execute(
                "DELETE FROM waiting WHERE conversation_id = ? AND user_id = ?",
                (conversation_id, user_id),
            )
