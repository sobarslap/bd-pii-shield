"""The web server. For now it only reports that it is running."""

from fastapi import FastAPI

app = FastAPI(title="BD PII Shield")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
