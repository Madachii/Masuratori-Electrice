"""Settings read from the environment or a .env file."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    # SQLite by default so the project runs with no setup. For Postgres:
    # postgresql+psycopg://user:pass@localhost/masuratori
    database_url: str = "sqlite:///./masuratori.db"

    # Expo dev server (web) origins. Set to [] when served behind Caddy on the same origin.
    cors_origins: list[str] = ["http://localhost:8081", "http://localhost:19006"]

    # Keep interactive API docs (/docs, /redoc, /openapi.json) disabled by default.
    enable_docs: bool = False

    # Salted hash of the API password key (generate with `uv run python -m app.auth`).
    # The API fails closed (503) when empty so it can never be exposed accidentally.
    api_password_hash: str = ""


settings = Settings()
