"""The server that sits between a customer and the AI model.

One request does four things: hide the personal data, send only the hidden
version to the model, write down exactly what was sent, and put the real values
back in the reply that goes to the customer.
"""

import json
import os
import secrets
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.audit import AuditLog, erase, preview_erase
from app.confirm import Confirmations, is_confirmation
from app.detect import detect
from app.language import looks_banglish
from app.llm import (
    FakeModel,
    Model,
    ModelUnavailable,
    OllamaModel,
    ToolCall,
    asked_to_change_a_number,
)
from app.mask import mask, restore, types_in
from app.sessions import Sessions
from app.tools import check as check_tool
from app.tools import run as run_tool
from app.vault import MemoryVault, Vault
from app.wallet import Wallet

app = FastAPI(title="BD PII Shield")

PAGE = Path(__file__).resolve().parent / "static" / "index.html"

# Long enough for any real support message. Without a limit, one huge message
# kept the whole server busy for minutes.
MAX_MESSAGE = 5_000

SORRY = "Sorry, I could not do that. Please ask a person to help."

CHANGED = "আপনার নম্বর পরিবর্তন করা হয়েছে। Your number has been changed."


def ask_to_confirm(token: str) -> str:
    """The one question that stands between the model and someone's account.

    The token is restored on the way out, so the customer reads their real
    number and can see whether it is the one they meant.
    """
    return (
        f"আপনার নম্বর {token} এ পরিবর্তন করব? নিশ্চিত করতে YES লিখুন। "
        f"Change your number to {token}? Reply YES to confirm."
    )

NOTHING_CHANGED = (
    "আপনার নম্বর পরিবর্তন করা হয়নি। "
    "Your number was not changed. If you wanted it changed, "
    "please ask a person to help."
)

# Only shown when the model in use is known to miss Banglish requests. It asks
# for Bangla or English because those are the two the model handles; it is a
# limit of this setup, not a rule about how anyone should write.
PLEASE_WRITE_IN = (
    "দয়া করে বাংলায় বা ইংরেজিতে লিখুন, তাহলে আমরা আরও ভালোভাবে সাহায্য করতে পারব। "
    "Please write in Bangla or English so we can help you properly."
)

MISSING_KEY = (
    "PII_SHIELD_KEY is missing. Copy .env.example to .env and put a key in it. "
    "Make one with: uv run python -c "
    '"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
)


class ChatRequest(BaseModel):
    conversation_id: str
    message: str = Field(max_length=MAX_MESSAGE)
    # Who you are is NOT in here. It comes from the session token, so a caller
    # cannot name someone else, and the model never gets a say either.


class DemoRequest(BaseModel):
    message: str = Field(max_length=MAX_MESSAGE)


class DemoChatRequest(BaseModel):
    messages: list[Annotated[str, Field(max_length=MAX_MESSAGE)]] = Field(max_length=12)


class SessionRequest(BaseModel):
    user_id: str


class EraseRequest(BaseModel):
    confirm: bool = False
    """Erasing cannot be undone. Without this, the reply only says what would
    go. A mistyped id used to wipe the wrong customer with no warning."""


def data_dir() -> Path:
    """Where the vault and the record of what we sent are kept."""
    return Path(os.environ.get("PII_SHIELD_DATA", "."))


@lru_cache
def vault_at(path: str, key: str) -> Vault:
    return Vault(path, key.encode())


def get_vault() -> Vault:
    key = os.environ.get("PII_SHIELD_KEY")
    if not key:
        raise RuntimeError(MISSING_KEY)
    return vault_at(str(data_dir() / "vault.db"), key)


@lru_cache
def wallet_at(path: str) -> Wallet:
    return Wallet(path)


def get_wallet() -> Wallet:
    return wallet_at(str(data_dir() / "wallet.db"))


@lru_cache
def waiting_at(path: str) -> Confirmations:
    return Confirmations(path)


def get_waiting() -> Confirmations:
    return waiting_at(str(data_dir() / "confirmations.db"))


@lru_cache
def sessions_at(path: str) -> Sessions:
    return Sessions(path)


def get_sessions() -> Sessions:
    return sessions_at(str(data_dir() / "sessions.db"))


@lru_cache
def audit_at(path: str) -> AuditLog:
    return AuditLog(path)


def get_audit() -> AuditLog:
    return audit_at(str(data_dir() / "audit.db"))


@lru_cache
def model_named(name: str) -> Model:
    return FakeModel() if name == "fake" else OllamaModel(name)


def get_model() -> Model:
    """The fake model unless PII_SHIELD_MODEL names a real one.

    Fake is the default on purpose: tests and GitHub Actions must never need a
    model to be installed, and must never reach a network.
    """
    return model_named(os.environ.get("PII_SHIELD_MODEL", "fake"))


def save_prompt(conversation_id: str, prompt: str, model: str) -> None:
    """The evidence trail: every word we sent to the model, and nothing else.

    A test reads this file and fails if a real value ever reaches it. Keep it:
    it is how you show someone the AI never saw the real number.
    """
    record = {
        "at": datetime.now(UTC).isoformat(),
        "conversation_id": conversation_id,
        "model": model,
        "prompt": prompt,
    }
    path = data_dir() / "sent_to_model.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    """Says where the problem is, and nothing about what was sent.

    FastAPI's own reply quotes the value that failed the check straight back to
    the caller. That value is often the customer's message, so the unmasked
    text came back out in an error.
    """
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {"loc": problem["loc"], "msg": problem["msg"], "type": problem["type"]}
                for problem in error.errors()
            ]
        },
    )


@app.exception_handler(ModelUnavailable)
async def model_down(request: Request, error: ModelUnavailable) -> JSONResponse:
    """Says the model is down, and nothing about the message that was being sent."""
    return JSONResponse(status_code=503, content={"detail": str(error)})


NOT_SIGNED_IN = "Send a session token: Authorization: Bearer <token>."
BAD_KEY = "Unknown application."


def check_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Which application is calling. The key lives in .env, never in the code.

    compare_digest, not ==, so a wrong key takes the same time to reject
    whatever it looks like.
    """
    expected = os.environ.get("PII_SHIELD_API_KEY")
    if not expected:
        raise RuntimeError(
            "PII_SHIELD_API_KEY is missing. Put one in .env. Make it with: "
            'uv run python -c "import secrets; print(secrets.token_urlsafe(32))"'
        )
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail=BAD_KEY)


def signed_in(
    sessions: Annotated[Sessions, Depends(get_sessions)],
    authorization: Annotated[str | None, Header()] = None,
) -> str:
    """Whose account this request may touch. The only source of that answer.

    Nothing in the body and nothing the model says can change it.
    """
    prefix = "Bearer "
    if not authorization or not authorization.startswith(prefix):
        raise HTTPException(status_code=401, detail=NOT_SIGNED_IN)
    user_id = sessions.user_for(authorization[len(prefix) :])
    if not user_id:
        raise HTTPException(status_code=401, detail=NOT_SIGNED_IN)
    return user_id


@app.post("/session", dependencies=[Depends(check_api_key)])
def start_session(
    request: SessionRequest,
    sessions: Annotated[Sessions, Depends(get_sessions)],
) -> dict:
    """Gives the calling application a token for one of its customers.

    This trusts that application to have signed the customer in properly. It
    is not the customer proving who they are: see app/sessions.py.
    """
    return {"token": sessions.create(request.user_id), "expires_in_hours": 24}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/")
def demo_page() -> FileResponse:
    return FileResponse(PAGE)


@app.post("/demo/mask")
def demo_mask(request: DemoRequest) -> dict:
    """What the demo page shows. It keeps nothing: the tokens live in memory for
    this one request and are gone when it ends, so the page needs no key and
    saves nothing a visitor types."""
    masked = mask(request.message, "demo", MemoryVault(), "demo")
    found = [{"type": entity.type, "score": entity.score} for entity in detect(request.message)]

    return {"masked": masked, "found": found}


DEMO_NUMBER = "01555555555"


@app.post("/demo/chat")
def demo_chat(request: DemoChatRequest) -> dict:
    """The two-step exchange, with nothing kept anywhere.

    The browser sends the whole short conversation every time and this builds
    it again from nothing, so the page still stores not one thing. The model
    here is the stand-in, not a real one, for two reasons: the page has to work
    with no model installed, and a visitor's words must not be sent to one.
    What the page is showing is the shield, not the model.
    """
    vault = MemoryVault()
    model = FakeModel()
    number = DEMO_NUMBER
    pending: str | None = None
    turns = []

    def turn(you: str, masked: str, reply: str, status: str | None) -> dict:
        return {
            "you": you,
            "ai_saw": masked,
            "reply": restore(reply, "demo", vault, "demo"),
            "status": status,
        }

    for message in request.messages:
        masked = mask(message, "demo", vault, "demo")

        if pending is not None:
            token, pending = pending, None
            if is_confirmation(message):
                number = vault.value_for("demo", "demo", token) or number
                turns.append(turn(message, masked, CHANGED, "changed"))
                continue
            # Not a yes, so the change is dropped and the message is treated
            # as a fresh one, exactly as /chat does it.

        answer = model.reply(masked)
        if answer.tool_call is None:
            turns.append(turn(message, masked, answer.text, None))
            continue

        pending = answer.tool_call.arguments["new_phone"]
        turns.append(turn(message, masked, ask_to_confirm(pending), "waiting for your yes"))

    return {"turns": turns, "number": number, "waiting": pending is not None}


def answer_a_confirmation(
    request: "ChatRequest",
    user_id: str,
    masked_message: str,
    vault: Vault,
    wallet: Wallet,
    waiting: Confirmations,
    log: AuditLog,
) -> dict | None:
    """Carries out a change the customer has just agreed to.

    Returns None when there is nothing waiting, or when this message is not a
    yes, and the request carries on to the model as usual. Anything that is not
    a clear yes cancels the change: a customer who replies with something else
    has moved on, and a stale yes must never land later.
    """
    held = waiting.waiting_for(request.conversation_id, user_id)
    if held is None:
        return None
    if not is_confirmation(request.message):
        waiting.forget(request.conversation_id, user_id)
        return None

    waiting.forget(request.conversation_id, user_id)
    # Checked again, not trusted from before: the vault entry may have expired
    # between the question and the answer.
    result = run_tool(
        ToolCall(held.tool, {held.field: held.token}),
        request.conversation_id,
        user_id,
        vault,
        wallet,
    )
    log.record(
        user_id,
        request.conversation_id,
        "update phone number, confirmed by the customer",
        types_in(held.token),
        outcome=result.status,
    )
    text = CHANGED if result.status == "done" else SORRY
    return {
        "masked_message": masked_message,
        "reply": restore(text, request.conversation_id, vault, user_id),
        "action": {"status": result.status, "tool": result.tool, "reason": result.reason},
        "notice": None,
    }


@app.post("/chat")
def chat(
    request: ChatRequest,
    vault: Annotated[Vault, Depends(get_vault)],
    wallet: Annotated[Wallet, Depends(get_wallet)],
    log: Annotated[AuditLog, Depends(get_audit)],
    model: Annotated[Model, Depends(get_model)],
    waiting: Annotated[Confirmations, Depends(get_waiting)],
    user_id: Annotated[str, Depends(signed_in)],
) -> dict:
    masked_message = mask(request.message, request.conversation_id, vault, user_id)

    # Is this the customer agreeing to a change we already asked them about?
    # Settled here, before the model is consulted, so the model cannot agree on
    # the customer's behalf and cannot talk us out of it either.
    agreed = answer_a_confirmation(request, user_id, masked_message, vault, wallet, waiting, log)
    if agreed is not None:
        return agreed

    save_prompt(request.conversation_id, masked_message, model.name)
    log.record(
        user_id, request.conversation_id, "customer support chat", types_in(masked_message)
    )

    answer = model.reply(masked_message)

    action = None
    text = answer.text
    # Two separate things the customer may need telling, and both can be true
    # of one message. The first is about what happened; the second is about
    # why it is likely to keep happening.
    notices = []

    if answer.tool_call is None and asked_to_change_a_number(masked_message):
        # The smaller models answer a request like this politely and then do
        # nothing at all, which leaves the customer believing it was done.
        # Measured: see evals/compare_models.py. Saying plainly that nothing
        # changed is true whether the model missed the request or the customer
        # was only asking how.
        notices.append(NOTHING_CHANGED)

    if not model.handles_banglish and looks_banglish(masked_message):
        notices.append(PLEASE_WRITE_IN)

    notice = " ".join(notices) or None
    if answer.tool_call is not None:
        # Checked, but not carried out. The model may ask; only the customer
        # may agree. See app/confirm.py for why.
        result = check_tool(answer.tool_call, request.conversation_id, user_id, vault)
        action = {"status": result.status, "tool": result.tool, "reason": result.reason}
        log.record(
            user_id,
            request.conversation_id,
            "ask to update phone number",
            types_in(" ".join(answer.tool_call.arguments.values())),
            outcome=result.status,
        )
        if result.status == "refused":
            # The model already wrote "your number is updated". It is not, so the
            # customer must not be told that it is.
            text = SORRY
        else:
            field, token = next(iter(answer.tool_call.arguments.items()))
            waiting.remember(
                request.conversation_id, user_id, answer.tool_call.name, field, token
            )
            text = ask_to_confirm(token)

    return {
        "masked_message": masked_message,
        "reply": restore(text, request.conversation_id, vault, user_id),
        "action": action,
        "notice": notice,
    }


@app.post("/erase")
def erase_customer(
    request: EraseRequest,
    vault: Annotated[Vault, Depends(get_vault)],
    log: Annotated[AuditLog, Depends(get_audit)],
    sessions: Annotated[Sessions, Depends(get_sessions)],
    user_id: Annotated[str, Depends(signed_in)],
) -> dict:
    """Removes everything we hold about one customer and returns a receipt.

    Two steps on purpose. The first call tells you what would go; only a call
    carrying confirm actually removes anything. Changing a phone number needs
    the customer's yes, and erasing them is the larger of the two.

    You can only erase yourself. The customer comes from the session token, so
    naming someone else is not something the request can even express.
    """
    if not request.confirm:
        return preview_erase(user_id, vault, log)
    receipt = erase(user_id, vault, log)
    # Signed out everywhere, or the token would outlive the data behind it.
    sessions.forget(user_id)
    return {"confirmed": True, **receipt}
