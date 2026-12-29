"""The model the shield talks to.

Tests and GitHub Actions use the fake model, so they cost nothing, need no key
and reach no network. `OllamaModel` talks to a model running on this machine,
so the masked text still never leaves it.

A reply can carry an action the model wants taken. The model names a token, not
a value, because a token is all it ever saw. Whether that action is allowed is
not decided here: see `tools.py`.
"""

import json
import os
import re
from dataclasses import dataclass

import httpx

PHONE_TOKEN = re.compile(r"\[PHONE_\d+\]")
UPDATE_WORDS = ("update", "notun", "change", "bodol", "নতুন", "পরিবর্তন")


def asked_to_change_a_number(masked: str) -> bool:
    """Does this message look like someone asking to change their number?

    Only used to notice when a model ignored such a request. It is a rough
    guess on purpose, and it is allowed to be wrong: the worst it can do is
    tell a customer their number was not changed, which is true either way.

    Give it the MASKED message. It reads words and a token, never a value.
    """
    if not PHONE_TOKEN.search(masked):
        return False
    return any(word in masked.lower() for word in UPDATE_WORDS)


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
    handles_banglish = True

    def reply(self, prompt: str) -> ModelReply:
        token = PHONE_TOKEN.search(prompt)
        if token and any(word in prompt.lower() for word in UPDATE_WORDS):
            return ModelReply(
                text=f"Your number {token.group()} is updated.",
                tool_call=ToolCall("update_phone", {"new_phone": token.group()}),
            )
        return ModelReply(text=f"Noted: {prompt}")


OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")

# Measured, not guessed: see evals/compare_models.py. qwen2.5:3b answered a
# Banglish request to change a number politely and did nothing, four times out
# of four, while qwen3:4b got it right every time. A model is assumed to cope
# until it is shown not to, because wrongly nagging a customer costs more than
# staying quiet.
WEAK_AT_BANGLISH = frozenset({"qwen2.5:3b"})

SYSTEM = """You are a support agent for HishabPay, a mobile wallet in Bangladesh.

Personal data is replaced with a token such as [PHONE_1] or [NID_1] before the
message reaches you. A token stands for a real value that you are not allowed
to see, and that you do not need.

Rules:
- Never invent, guess or write out a phone number, NID or any other personal
  value. To refer to one, write its token exactly as it appears.
- Only ever use a token that appears in the customer's message. Never write a
  token that is not there.
- To change the customer's phone number, call update_phone with the token.
- update_phone takes exactly one field: new_phone. Never send any other field.
  You do not know the customer's old number and do not need it.
- Never put a token in a web address.
- Reply in the language the customer wrote in. Two sentences at most.
"""
# The two rules about tokens and fields are not decoration. Without them
# qwen2.5:3b invented a second token, [PHONE_2], that was never in the message,
# and sent it as an old_phone field, every single time. The tool list refused
# it, so nothing happened to the customer's account, but no change happened
# either. With them it sends exactly the one field, every time.

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "update_phone",
            "description": (
                "Change the phone number on the signed-in customer's wallet. "
                "Call this only when the customer asks for the change."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "new_phone": {
                        "type": "string",
                        "description": "The token of the new number, for example [PHONE_1].",
                    }
                },
                "required": ["new_phone"],
            },
        },
    }
]


class ModelUnavailable(RuntimeError):
    """Ollama is not answering. Never carries the customer's message."""


def first_call(message: dict) -> ToolCall | None:
    """The first action the model asked for, if any.

    Whether it is allowed, and whether the token is real, is decided in
    `tools.py`. A model can ask for anything; that is the point of checking.
    """
    calls = message.get("tool_calls") or []
    if not calls:
        return None
    function = calls[0].get("function") or {}
    name = function.get("name")
    arguments = function.get("arguments")
    if not name:
        return None
    if isinstance(arguments, str):  # some models answer with JSON in a string
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return None
    if not isinstance(arguments, dict):
        return None
    return ToolCall(name, {key: str(value) for key, value in arguments.items()})


class OllamaModel:
    """A model running on this machine through Ollama.

    The masked text goes to localhost and no further. That is the whole reason
    for choosing a local model: the shield protects the customer from the AI
    provider, and here there is no provider.
    """

    def __init__(
        self,
        name: str,
        url: str = OLLAMA_URL,
        timeout: float = 600.0,
        client: httpx.Client | None = None,
    ):
        self.name = name
        self.handles_banglish = name not in WEAK_AT_BANGLISH
        # Very generous on purpose. On a machine with no graphics card a model
        # that reasons before answering took 67s to 300s for the same question
        # in testing, and a timeout here looks to the customer like a fault.
        self._client = client or httpx.Client(base_url=url, timeout=timeout)

    def reply(self, prompt: str) -> ModelReply:
        try:
            answer = self._client.post(
                "/api/chat",
                json={
                    "model": self.name,
                    "messages": [
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": prompt},
                    ],
                    "tools": TOOLS,
                    "stream": False,
                    "options": {"temperature": 0},
                },
            )
        except httpx.HTTPError as problem:
            raise ModelUnavailable(
                f"Could not reach Ollama. Is it running? ({type(problem).__name__})"
            ) from None  # `from None`: the original can quote the request body
        if answer.status_code != 200:
            # Deliberately not the body. Ollama quotes the request back in some
            # errors, and the request holds the customer's masked message.
            raise ModelUnavailable(f"Ollama answered {answer.status_code}.")
        message = answer.json().get("message") or {}
        return ModelReply(
            text=(message.get("content") or "").strip(),
            tool_call=first_call(message),
        )


Model = FakeModel | OllamaModel
