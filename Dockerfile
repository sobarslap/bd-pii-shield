# Build:  docker build -t bd-pii-shield .
# Run:    docker run --rm -p 8000:8000 \
#           -e PII_SHIELD_KEY=... -e PII_SHIELD_API_KEY=... bd-pii-shield
#
# Two keys: one encrypts the vault, one says which application may call the
# service. Neither is baked into the image. They are passed in when the
# container starts, so the image itself holds no secret and can be shared.
# The demo page and /health work without either; /session, /chat and /erase
# do not.

FROM python:3.12-slim

# Pinned, not :latest, so a rebuild next year produces the same image.
COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /usr/local/bin/uv

# COMPILE_BYTECODE builds the .pyc files now, as root, because the app runs as
# nobody and could not write them later. DONTWRITEBYTECODE stops it trying for
# its own files and failing quietly on every start.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, in their own layer. They change rarely, the code changes
# often, so this way a code edit does not reinstall anything.
# --no-dev leaves out pytest and ruff: tests run in GitHub Actions, not here.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY app ./app

# Run as nobody. If the app is ever broken into, the attacker is not root.
# /data is the only writable place: the vault, the wallet and the record of
# what was sent to the model all live there.
ENV PII_SHIELD_DATA=/data
RUN mkdir /data && chown nobody /data
USER nobody

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# python, not curl: the slim image has no curl, and adding one for a health
# check would be a whole package for one line.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

# No --reload. It watches the filesystem and restarts, which is for a laptop.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
