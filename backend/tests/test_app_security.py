"""Tests for FastAPI docs toggling and CORS configuration."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_docs_disabled_by_default() -> None:
    client = TestClient(create_app(Settings(_env_file=None)))

    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_docs_enabled_when_configured() -> None:
    client = TestClient(create_app(Settings(_env_file=None, enable_docs=True)))

    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_empty_cors_origins_omits_cors_headers() -> None:
    client = TestClient(create_app(Settings(_env_file=None, cors_origins=[])))

    response = client.get("/api/health", headers={"Origin": "http://localhost:8081"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
