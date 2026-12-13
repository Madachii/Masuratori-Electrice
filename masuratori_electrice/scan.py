"""Probe a Modbus RTU bus for live slave addresses.

A missing slave must not stop the sweep: every address is probed in its own
try/except, so unit 7 timing out does not hide units 8 and up.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable

from pymodbus.client import AsyncModbusSerialClient
from pymodbus.exceptions import ConnectionException

from .health import identify
from .models import SerialSettings
from .transport import connect

logger = logging.getLogger(__name__)

# Brief RS-485 bus turnaround pause after a slave answers before addressing
# the next slave ID, avoiding half-duplex transceiver contention on USB-RS485.
INTER_UNIT_DELAY = 0.02

# Default quick-discovery range used when --unit/--units are omitted.
DEFAULT_DISCOVER_END = 16
DEFAULT_SCAN_TIMEOUT = 0.3


async def scan_unit_list(
    client: AsyncModbusSerialClient,
    units: Iterable[int],
    on_found: Callable[[int, str], None] | None = None,
    *,
    inter_unit_delay: float = INTER_UNIT_DELAY,
) -> list[tuple[int, str]]:
    """Return ``(unit, identity)`` for every address in ``units`` that answers."""
    found: list[tuple[int, str]] = []

    for unit in units:
        try:
            identity = await identify(client, unit)
        except ConnectionException:
            raise
        except Exception as exc:
            logger.debug("unit %03d: %s", unit, exc)
            continue

        if not identity:
            continue

        found.append((unit, identity))
        if on_found is not None:
            on_found(unit, identity)

        if inter_unit_delay > 0:
            await asyncio.sleep(inter_unit_delay)

    return found


async def scan_units(
    client: AsyncModbusSerialClient,
    start: int = 1,
    end: int = 247,
    on_found: Callable[[int, str], None] | None = None,
) -> list[tuple[int, str]]:
    """Return ``(unit, identity)`` for every address in ``start..end`` that answers."""
    return await scan_unit_list(client, range(start, end + 1), on_found)


async def scan_port(
    settings: SerialSettings,
    start: int = 1,
    end: int = 247,
    on_found: Callable[[int, str], None] | None = None,
) -> list[tuple[int, str]]:
    """Open one serial port and scan it; the caller handles port errors."""
    client = await connect(settings)
    try:
        return await scan_units(client, start, end, on_found)
    finally:
        client.close()
