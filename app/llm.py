"""The model the shield talks to.

Tests and GitHub Actions use the fake model, so they cost nothing and need no
key. A real local model through Ollama comes later; nothing here reaches the
internet yet.

A reply can carry an action the model wants taken. The model names a token, not
a value, because a token is all it ever saw. Whether that action is allowed is
not decided here: see `tools.py`.
"""

import re
from dataclasses import dataclass

PHONE_TOKEN = re.compile(r"\[PHONE_\d+\]")
UPDATE_WORDS = ("update", "notun", "change", "bodol", "নতুন", "পরিবর্তন")


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, str]


@dataclass(frozen=True)
class ModelReply:
    text: str
    tool_call: ToolCall | None = None


class FakeModel:
    """Stands in for a real model.

    Asked to change a number, it does what a real model would: it asks for
    `update_phone` and names the token. Otherwise it repeats the prompt back,
    which proves the masking and the restoring both work without paying anyone.
    """

    name = "fake"

    def reply(self, prompt: str) -> ModelReply:
        token = PHONE_TOKEN.search(prompt)
        if token and any(word in prompt.lower() for word in UPDATE_WORDS):
            return ModelReply(
                text=f"Your number {token.group()} is updated.",
                tool_call=ToolCall("update_phone", {"new_phone": token.group()}),
            )
        return ModelReply(text=f"Noted: {prompt}")
