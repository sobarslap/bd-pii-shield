"""The server that sits between a customer and the AI model.

One request does four things: hide the personal data, send only the hidden
version to the model, write down exactly what was sent, and put the real values
back in the reply that goes to the customer.
"""

import json
import os
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.detect import detect
from app.llm import FakeModel
from app.mask import mask, restore
from app.vault import MemoryVault, Vault

app = FastAPI(title="BD PII Shield")

PAGE = Path(__file__).resolve().parent / "static" / "index.html"

MISSING_KEY = (
    "PII_SHIELD_KEY is missing. Copy .env.example to .env and put a key in it. "
    "Make one with: uv run python -c "
    '"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
)


class ChatRequest(BaseModel):
    conversation_id: str
    message: str


class DemoRequest(BaseModel):
    message: str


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


def get_model() -> FakeModel:
    return FakeModel()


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
    masked = mask(request.message, "demo", MemoryVault())
    found = [{"type": entity.type, "score": entity.score} for entity in detect(request.message)]

    return {"masked": masked, "found": found}


@app.post("/chat")
def chat(
    request: ChatRequest,
    vault: Annotated[Vault, Depends(get_vault)],
    model: Annotated[FakeModel, Depends(get_model)],
) -> dict[str, str]:
    masked_message = mask(request.message, request.conversation_id, vault)
    save_prompt(request.conversation_id, masked_message, model.name)

    reply = model.reply(masked_message)

    return {
        "masked_message": masked_message,
        "reply": restore(reply, request.conversation_id, vault),
    }
