"""Register counters and POST measurements to the backend."""

from __future__ import annotations

import logging
import re
from urllib.parse import quote

import httpx

from .models import Measurement

logger = logging.getLogger(__name__)

API_BASE = "http://localhost:8000"


def counter_code(value: str) -> str:
    """Turn a serial number into the backend's counter-code format.

    The backend accepts lowercase letters, digits and dashes, and uses this
    code in the URL. A factory serial like "00600014270" is already valid.
    """
    code = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return code[:64] or "pxr"


def counter_url(base_url: str, code: str) -> str:
    """URL that stores one read cycle for one counter."""
    return f"{base_url.rstrip('/')}/api/counters/{quote(code, safe='')}/measurements"


def _auth_headers(password: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {password}"} if password else {}


async def check_backend(
    base_url: str,
    *,
    password: str | None = None,
    timeout: float = 3.0,
) -> tuple[bool, str]:
    """Verify the backend API is reachable and responding."""
    target = f"{base_url.rstrip('/')}/api/counters"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(target, headers=_auth_headers(password))
        response.raise_for_status()
        data = response.json()
        if isinstance(data, list):
            return True, f"reachable at {base_url.rstrip('/')} ({len(data)} counter(s) registered)"
        return True, f"reachable at {base_url.rstrip('/')}"
    except httpx.ConnectError:
        return False, (
            f"cannot connect to {base_url.rstrip('/')} — is the backend running? "
            "(start with: cd backend && uv run uvicorn app.main:app --host 0.0.0.0 --port 8000)"
        )
    except httpx.TimeoutException:
        return False, f"timed out contacting {target} after {timeout:g} s"
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 401:
            return False, f"HTTP 401 Unauthorized from {target} (pass --password)"
        return False, f"HTTP {exc.response.status_code} from {target}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


async def ensure_counter(
    base_url: str,
    code: str,
    name: str | None = None,
    *,
    password: str | None = None,
) -> bool:
    """Create the counter if it does not exist yet.

    ``409 Conflict`` means it already exists and is the normal path after the
    first run. Any other failure is logged and leaves the caller to try again.
    """
    target = f"{base_url.rstrip('/')}/api/counters"
    payload = {"code": code, "name": name or code}

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                target, json=payload, headers=_auth_headers(password)
            )
        if response.status_code == 409:
            return True
        response.raise_for_status()
        return True
    except Exception as exc:
        logger.warning("counter registration failed for %s: %s", code, exc)
        return False


async def send(
    measurements: list[Measurement],
    url: str,
    *,
    password: str | None = None,
) -> bool:
    payload = [measurement.model_dump() for measurement in measurements]
    logger.debug("POST %s (%d values): %s", url, len(payload), payload)

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                url, json=payload, headers=_auth_headers(password)
            )
            response.raise_for_status()
        logger.info("POST %s (%d values) OK", url, len(payload))
        return True
    except Exception as exc:
        # TODO: store the batch for retry once the failed-reads target is known.
        logger.warning("send failed (%s): %s", url, exc)
        return False
