"""Signing in, for tests. Not a test file: pytest collects test_*.py only.

Every endpoint that touches a customer now needs two things: a key saying which
application is calling, and a token saying which customer it signed in. This
keeps that out of the way of the tests that are about something else.
"""

API_KEY = "test-key-not-a-real-one"  # noqa: S105 - a fixture, not a secret


def set_up(monkeypatch, tmp_path):
    """The environment every client fixture needs."""
    from cryptography.fernet import Fernet

    from app.main import audit_at, sessions_at, vault_at, waiting_at, wallet_at

    monkeypatch.setenv("PII_SHIELD_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("PII_SHIELD_API_KEY", API_KEY)
    monkeypatch.setenv("PII_SHIELD_DATA", str(tmp_path))
    for store in (vault_at, wallet_at, audit_at, waiting_at, sessions_at):
        store.cache_clear()


def headers_for(client, user_id: str = "u1") -> dict[str, str]:
    """A token for one customer, as the calling application would get one."""
    response = client.post(
        "/session", json={"user_id": user_id}, headers={"X-API-Key": API_KEY}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}
