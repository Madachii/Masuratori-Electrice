"""Password-key hashing and FastAPI request authentication.

Run ``python -m app.auth`` to generate a fresh random key and its stored hash.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Header, HTTPException, status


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


def _extract_token(authorization: str | None, x_api_key: str | None) -> str | None:
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer" and token.strip():
            return token.strip()
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    return None


def make_auth_dependency(password_hash: str):
    """Build a FastAPI dependency that locks every route behind ``password_hash``."""
    configured_hash = password_hash.strip()

    def require_auth(
        authorization: Annotated[str | None, Header()] = None,
        x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    ) -> None:
        if not configured_hash:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="API authentication is not configured",
            )

        candidate = _extract_token(authorization, x_api_key)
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
