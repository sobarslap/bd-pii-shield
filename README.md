# BD PII Shield

A small server that will hide Bangladeshi personal data (such as phone and NID numbers)
before a chat message reaches an AI model, then restore it in the reply.

**Status: early development. It does not hide anything yet.** Do not enter real personal data.

## Run it on Windows

You need [uv](https://docs.astral.sh/uv/). In PowerShell, inside this folder:

```powershell
uv sync
uv run pytest -q
uv run ruff check .
uv run uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000/health>.

## Results

Not measured yet.
