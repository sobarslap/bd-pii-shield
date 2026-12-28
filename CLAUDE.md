# Project rules

## About me
I am building this to learn and to show employers. Explain decisions in simple English.
If there is a simpler way, tell me before you write code.

## How to work
- Do one small feature at a time. Then run the tests, commit, explain it, and stop.
- Write or update tests with every change. Run them before saying "done".
- Never invent results. Numbers come only from scripts in `evals/`.
- The final test messages live outside this project. Never look for, read, print or edit them.
- Never write messages for the development or final test sets. Small examples in `tests/` are
  fine, but they never count towards scores.
- Never weaken or delete a failing test to make it pass. Tell me instead.
- Packages in the approved plan are fine. Ask before adding any other dependency.

## Always ask first
- Deleting files Claude did not create
- Touching anything outside this folder
- Pushing to GitHub
- Using a paid API

## Safety
- No real personal data. All NIDs, phones and names are fake.
- Never log message text or real values, and never put them in error messages.
- Secrets live only in `.env`, and `.env` is in `.gitignore`.
- Payments use the mock wallet only.
- Write "designed around the PDPA 2026", never "PDPA compliant".

## Stack
Python 3.12, FastAPI, SQLite, pytest, Ruff, Docker

## Commands (run `.venv\Scripts\activate` first)
- Tests: `pytest -q`
- Lint: `ruff check .`
- Run: `uvicorn app.main:app --reload`
