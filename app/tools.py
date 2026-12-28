"""Runs an action the model asked for, but only where the approved list allows it.

It works like a sealed envelope. The model says which action to take and names a
token, such as [PHONE_1]. It never sees, and never needs, the value inside. Only
this module opens the envelope, and only after four checks:

1. Is the tool on the approved list at all?
2. Are these exactly the fields that tool expects?
3. Is every argument a token of a type that field is allowed to receive?
4. Does this conversation really hold that token?

Anything else is refused. A refusal never repeats the real value, because an
error message is read by people and written to logs.

The customer whose account changes comes from the server, never from the model.
Even a perfectly formed request cannot choose whose phone number it edits.
"""

import re
from dataclasses import dataclass

from app.llm import ToolCall
from app.policy import fields_for
from app.vault import Vault
from app.wallet import UnknownUser, Wallet

ONLY_A_TOKEN = re.compile(r"^\[([A-Z]+(?:_[A-Z]+)*)_\d+\]$")


@dataclass(frozen=True)
class ToolResult:
    status: str
    """done or refused."""
    tool: str
    reason: str = ""


def run(
    call: ToolCall,
    conversation_id: str,
    user_id: str | None,
    vault: Vault,
    wallet: Wallet,
) -> ToolResult:
    def refuse(reason: str) -> ToolResult:
        return ToolResult("refused", call.name, reason)

    allowed = fields_for(call.name)
    if allowed is None:
        return refuse("this tool is not on the approved list")
    if not user_id:
        return refuse("no signed-in customer to act for")
    if set(call.arguments) != set(allowed):
        return refuse(f"this tool expects exactly these fields: {sorted(allowed)}")

    real_values = {}
    for field, argument in call.arguments.items():
        token = ONLY_A_TOKEN.match(argument)
        if token is None:
            return refuse(f"the field {field} must be given a token, not a value")
        if token.group(1) not in allowed[field]:
            return refuse(f"the field {field} may not receive {token.group(1)} data")

        value = vault.value_for(conversation_id, user_id, argument)
        if value is None:
            return refuse(f"the field {field} was given a token this conversation does not have")
        real_values[field] = value

    if call.name != "update_phone":
        # On the list but not built. Refusing beats guessing what it should do.
        return refuse("this tool is on the approved list but is not built yet")

    try:
        wallet.set_phone(user_id, real_values["new_phone"])
    except UnknownUser:
        return refuse("we do not know that customer")
    return ToolResult("done", call.name)
