"""Password-key hashing, signed session cookies, and FastAPI authentication.

Run ``python -m app.auth`` to generate a fresh random key and its stored hash.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Annotated

from fastapi import Cookie, Header, HTTPException, status

SESSION_COOKIE_NAME = "masuratori_session"
SESSION_TTL_SECONDS = 12 * 3600


def hash_password(password: str) -> str:
    """Return a salted SHA-256 hash string suitable for ``API_PASSWORD_HASH``."""
    salt = secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt}:{password}".encode()).hexdigest()
    return f"sha256${salt}${digest}"


def verify_password(candidate: str, stored_hash: str) -> bool:
    """Verify ``candidate`` against a stored hash in constant time."""
    parts = stored_hash.strip().split("$")
    if len(parts) != 3:
        return False
    algo, salt, expected = parts
    if not salt or not expected:
        return False

    if algo == "sha256":
        computed = hashlib.sha256(f"{salt}:{candidate}".encode()).hexdigest()
        return hmac.compare_digest(computed, expected)

    if algo == "scrypt":
        try:
            salt_bytes = bytes.fromhex(salt)
            expected_bytes = bytes.fromhex(expected)
        except ValueError:
            return False
        computed_bytes = hashlib.scrypt(
            candidate.encode(),
            salt=salt_bytes,
            n=16384,
            r=8,
            p=1,
            dklen=len(expected_bytes),
        )
        return hmac.compare_digest(computed_bytes, expected_bytes)

    return False


def _session_key(stored_hash: str) -> bytes:
    return hashlib.sha256(f"session:{stored_hash.strip()}".encode()).digest()


def create_session_token(
    stored_hash: str, *, ttl_seconds: int = SESSION_TTL_SECONDS
) -> str:
    """Create an HMAC-signed session token tied to ``stored_hash``."""
    expires_at = int(time.time()) + ttl_seconds
    payload = str(expires_at).encode()
    sig = hmac.new(_session_key(stored_hash), payload, hashlib.sha256).hexdigest()
    return f"{expires_at}.{sig}"


def verify_session_token(token: str | None, stored_hash: str) -> bool:
    """Verify an HMAC-signed session token and check expiry."""
    if not token or not stored_hash.strip():
        return False
    expires_str, sep, provided_sig = token.partition(".")
    if not sep or not expires_str.isdigit() or not provided_sig:
        return False
    if int(expires_str) < int(time.time()):
        return False
    expected_sig = hmac.new(
        _session_key(stored_hash), expires_str.encode(), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(provided_sig, expected_sig)


def extract_token(authorization: str | None, x_api_key: str | None) -> str | None:
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer" and token.strip():
            return token.strip()
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    return None


def make_auth_dependency(password_hash: str):
    """Build a FastAPI dependency that locks routes behind ``password_hash``."""
    configured_hash = password_hash.strip()

    def require_auth(
        authorization: Annotated[str | None, Header()] = None,
        x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
        session_cookie: Annotated[
            str | None, Cookie(alias=SESSION_COOKIE_NAME)
        ] = None,
    ) -> None:
        if not configured_hash:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="API authentication is not configured",
            )

        if verify_session_token(session_cookie, configured_hash):
            return

        candidate = extract_token(authorization, x_api_key)
        if candidate is None or not verify_password(candidate, configured_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unauthorized",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return require_auth


if __name__ == "__main__":
    raw_key = secrets.token_urlsafe(36)
    print(f"PASSWORD_KEY={raw_key}")
    print(f"API_PASSWORD_HASH={hash_password(raw_key)}")
