"""Tests for FastAPI auth, docs toggling, CORS, validation, and SQLite pragmas."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.auth import hash_password
from app.config import Settings
from app.db import make_engine
from app.main import create_app

TEST_PASSWORD = "test-super-secret-password-key-1234567890"
TEST_HASH = hash_password(TEST_PASSWORD)


def _settings(**overrides) -> Settings:
    defaults = {"_env_file": None, "api_password_hash": TEST_HASH}
    defaults.update(overrides)
    return Settings(**defaults)


def test_fails_closed_when_password_hash_missing() -> None:
    client = TestClient(create_app(Settings(_env_file=None, api_password_hash="")))

    assert client.get("/api/health").status_code == 503
    assert client.get("/api/counters").status_code == 503
    assert client.post("/api/counters", json={"code": "a", "name": "A"}).status_code == 503


def test_rejects_missing_or_wrong_password_on_all_routes() -> None:
    client = TestClient(create_app(_settings()))

    for method, path in [
        ("GET", "/api/health"),
        ("GET", "/api/counters"),
        ("GET", "/api/readings"),
        ("GET", "/api/readings/latest"),
        ("GET", "/api/measurements/intensity_l1?counter=aula"),
        ("POST", "/api/counters"),
        ("POST", "/api/counters/aula/measurements"),
    ]:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"

    # Wrong password rejected
    assert client.get("/api/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/health", headers={"X-API-Key": "wrong"}).status_code == 401
    # Query string password is never accepted
    assert client.get(f"/api/health?key={TEST_PASSWORD}").status_code == 401


def test_accepts_valid_bearer_or_api_key_header() -> None:
    client = TestClient(create_app(_settings()))

    r1 = client.get("/api/health", headers={"Authorization": f"Bearer {TEST_PASSWORD}"})
    assert r1.status_code == 200
    assert r1.json() == {"status": "ok"}

    r2 = client.get("/api/health", headers={"X-API-Key": TEST_PASSWORD})
    assert r2.status_code == 200
    assert r2.json() == {"status": "ok"}


def test_session_cookie_flow() -> None:
    client = TestClient(create_app(_settings()), base_url="https://testserver")

    # Unauthenticated check fails
    assert client.get("/api/auth/check").status_code == 401
    # Wrong password rejected with 401
    assert (
        client.post(
            "/api/auth/session", headers={"Authorization": "Bearer wrong"}
        ).status_code
        == 401
    )

    # Valid password issues HttpOnly Secure SameSite=Strict session cookie
    login = client.post(
        "/api/auth/session",
        headers={"Authorization": f"Bearer {TEST_PASSWORD}"},
    )
    assert login.status_code == 200
    set_cookie = login.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "secure" in set_cookie
    assert "samesite=strict" in set_cookie

    # Subsequent check and API calls succeed via cookie alone
    assert client.get("/api/auth/check").status_code == 200
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/counters").status_code == 200


def test_docs_disabled_by_default() -> None:
    client = TestClient(create_app(_settings()))

    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_docs_enabled_when_configured() -> None:
    client = TestClient(create_app(_settings(enable_docs=True)))

    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_empty_cors_origins_omits_cors_headers() -> None:
    client = TestClient(create_app(_settings(cors_origins=[])))

    response = client.get(
        "/api/health",
        headers={
            "Origin": "http://localhost:8081",
            "Authorization": f"Bearer {TEST_PASSWORD}",
        },
    )
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_rejects_empty_oversized_and_non_finite_batches() -> None:
    client = TestClient(create_app(_settings()))
    headers = {"Authorization": f"Bearer {TEST_PASSWORD}"}

    # Empty batch
    assert client.post("/api/counters/aula/measurements", json=[], headers=headers).status_code == 422

    # Oversized batch (> 200 items)
    too_many = [{"name": "intensity_l1", "raw": 1.0, "unit": "A"}] * 201
    assert client.post("/api/counters/aula/measurements", json=too_many, headers=headers).status_code == 422

    # Non-finite float (sent as raw JSON string because standard json rejects NaN)
    resp = client.post(
        "/api/counters/aula/measurements",
        content='[{"name": "intensity_l1", "raw": NaN, "unit": "A"}]',
        headers={**headers, "Content-Type": "application/json"},
    )
    assert resp.status_code == 422


def test_sqlite_wal_and_busy_timeout(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    engine = make_engine(f"sqlite:///{db_file}")
    try:
        with engine.connect() as conn:
            journal_mode = conn.execute(text("PRAGMA journal_mode")).scalar_one()
            busy_timeout = conn.execute(text("PRAGMA busy_timeout")).scalar_one()
            foreign_keys = conn.execute(text("PRAGMA foreign_keys")).scalar_one()
        assert str(journal_mode).lower() == "wal"
        assert busy_timeout == 5000
        assert foreign_keys == 1
    finally:
        engine.dispose()
