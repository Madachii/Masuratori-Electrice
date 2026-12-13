"""Read the named measurements and turn the registers into values."""

from __future__ import annotations

import math
import struct
from collections.abc import Callable
from dataclasses import dataclass

from pymodbus.client import AsyncModbusSerialClient
from pymodbus.exceptions import ConnectionException, ModbusIOException

from .constants import (
    ACTIVE_ENERGY_COMBINED_ADDRESS,
    ACTIVE_ENERGY_FORWARD_ADDRESS,
    ACTIVE_ENERGY_REVERSE_ADDRESS,
    ACTIVE_POWER_ADDRESS,
    ACTIVE_POWER_DEMAND_ADDRESS,
    APPARENT_ENERGY_ADDRESS,
    APPARENT_POWER_ADDRESS,
    APPARENT_POWER_DEMAND_ADDRESS,
    CURRENT_COUNT,
    CURRENT_GROUND_ADDRESS,
    CURRENT_L1_ADDRESS,
    CURRENT_L2_ADDRESS,
    CURRENT_L3_ADDRESS,
    CURRENT_NEUTRAL_ADDRESS,
    ENERGY_COUNT,
    FIXED_LOW_WORD_FIRST,
    FIXED_WORD_ORDER_ADDRESS,
    FLOAT_LOW_WORD_FIRST,
    FLOAT_WORD_ORDER_ADDRESS,
    FREQUENCY_ADDRESS,
    PEAK_ACTIVE_POWER_ADDRESS,
    PEAK_APPARENT_POWER_ADDRESS,
    PEAK_REACTIVE_POWER_ADDRESS,
    POWER_COUNT,
    POWER_FACTOR_ADDRESS,
    REACTIVE_POWER_ADDRESS,
    REACTIVE_POWER_DEMAND_ADDRESS,
    VOLTAGE_COUNT,
    VOLTAGE_L1_L2_ADDRESS,
    VOLTAGE_L1_N_ADDRESS,
    VOLTAGE_L2_L3_ADDRESS,
    VOLTAGE_L2_N_ADDRESS,
    VOLTAGE_L3_L1_ADDRESS,
    VOLTAGE_L3_N_ADDRESS,
)
from .models import Measurement
from .reader import read

# Abort a unit read if this many consecutive fields time out (device unplugged
# or powered down) instead of stalling through all 26 registers.
MAX_CONSECUTIVE_TIMEOUTS = 3


@dataclass(frozen=True)
class Field:
    name: str
    address: int
    count: int
    unit: str
    kind: str


FIELDS = (
    Field("intensity_l1", CURRENT_L1_ADDRESS, CURRENT_COUNT, "A", "float"),
    Field("intensity_l2", CURRENT_L2_ADDRESS, CURRENT_COUNT, "A", "float"),
    Field("intensity_l3", CURRENT_L3_ADDRESS, CURRENT_COUNT, "A", "float"),
    Field("intensity_ground", CURRENT_GROUND_ADDRESS, CURRENT_COUNT, "A", "float"),
    Field("intensity_neutral", CURRENT_NEUTRAL_ADDRESS, CURRENT_COUNT, "A", "float"),
    Field("voltage_l1_l2", VOLTAGE_L1_L2_ADDRESS, VOLTAGE_COUNT, "V", "float"),
    Field("voltage_l2_l3", VOLTAGE_L2_L3_ADDRESS, VOLTAGE_COUNT, "V", "float"),
    Field("voltage_l3_l1", VOLTAGE_L3_L1_ADDRESS, VOLTAGE_COUNT, "V", "float"),
    Field("voltage_l1_n", VOLTAGE_L1_N_ADDRESS, VOLTAGE_COUNT, "V", "float"),
    Field("voltage_l2_n", VOLTAGE_L2_N_ADDRESS, VOLTAGE_COUNT, "V", "float"),
    Field("voltage_l3_n", VOLTAGE_L3_N_ADDRESS, VOLTAGE_COUNT, "V", "float"),
    Field("active_power", ACTIVE_POWER_ADDRESS, POWER_COUNT, "W", "float"),
    Field("reactive_power", REACTIVE_POWER_ADDRESS, POWER_COUNT, "Var", "float"),
    Field("apparent_power", APPARENT_POWER_ADDRESS, POWER_COUNT, "VA", "float"),
    Field("power_factor", POWER_FACTOR_ADDRESS, POWER_COUNT, "", "float"),
    Field("frequency", FREQUENCY_ADDRESS, POWER_COUNT, "Hz", "float"),
    Field(
        "active_energy_forward",
        ACTIVE_ENERGY_FORWARD_ADDRESS,
        ENERGY_COUNT,
        "kWh",
        "energy",
    ),
    Field(
        "active_energy_reverse",
        ACTIVE_ENERGY_REVERSE_ADDRESS,
        ENERGY_COUNT,
        "kWh",
        "energy",
    ),
    Field(
        "active_energy_combined",
        ACTIVE_ENERGY_COMBINED_ADDRESS,
        ENERGY_COUNT,
        "kWh",
        "energy",
    ),
    Field("apparent_energy", APPARENT_ENERGY_ADDRESS, ENERGY_COUNT, "kVAh", "energy"),
    Field("peak_active_power", PEAK_ACTIVE_POWER_ADDRESS, POWER_COUNT, "W", "float"),
    Field("peak_reactive_power", PEAK_REACTIVE_POWER_ADDRESS, POWER_COUNT, "Var", "float"),
    Field("peak_apparent_power", PEAK_APPARENT_POWER_ADDRESS, POWER_COUNT, "VA", "float"),
    Field("active_power_demand", ACTIVE_POWER_DEMAND_ADDRESS, POWER_COUNT, "W", "float"),
    Field(
        "reactive_power_demand",
        REACTIVE_POWER_DEMAND_ADDRESS,
        POWER_COUNT,
        "Var",
        "float",
    ),
    Field(
        "apparent_power_demand",
        APPARENT_POWER_DEMAND_ADDRESS,
        POWER_COUNT,
        "VA",
        "float",
    ),
)


def decode_float(
    registers: list[int],
    *,
    low_word_first: bool = FLOAT_LOW_WORD_FIRST,
) -> float:
    if len(registers) != 2:
        raise ValueError(f"float requires 2 registers, got {len(registers)}")
    first, second = registers[0], registers[1]
    if low_word_first:
        first, second = second, first
    value = struct.unpack(">f", struct.pack(">HH", first, second))[0]
    if not math.isfinite(value):
        raise ValueError(
            f"non-finite float value {value!r} (registers {[hex(r) for r in registers]})"
        )
    return value


def decode_energy(
    registers: list[int],
    *,
    low_word_first: bool = FIXED_LOW_WORD_FIRST,
) -> float:
    """Decode an energy object.

    The PXR exposes kWh/kVAh energy as a two-register fixed-point value and
    the Wh/VAh objects as the four-register 2^a * mantissa * 10^b format.
    Both use the low-order word first by default (register 402003 != 0).
    """
    if len(registers) == 2:
        if low_word_first:
            return float(registers[0] | (registers[1] << 16))
        return float((registers[0] << 16) | registers[1])

    if len(registers) == 4:
        mantissa = registers[0] | (registers[1] << 16) | (registers[2] << 32)
        exponent = registers[3] >> 8
        factor = registers[3] & 0xFF
        return float((2**exponent) * mantissa * (10**factor))

    raise ValueError(f"energy requires 2 or 4 registers, got {len(registers)}")


async def read_word_order(
    client: AsyncModbusSerialClient,
    device_id: int = 2,
) -> tuple[bool, bool]:
    """Read float (402002) and fixed-point (402003) word-order flags.

    Returns ``(float_low_word_first, fixed_low_word_first)``. Falls back to
    the PXR manual defaults ``(True, True)`` if the registers cannot be read.
    """
    try:
        regs = await read(client, FLOAT_WORD_ORDER_ADDRESS, 2, device_id)
    except Exception:
        return FLOAT_LOW_WORD_FIRST, FIXED_LOW_WORD_FIRST
    return regs[0] != 0, regs[1] != 0


async def read_all(
    client: AsyncModbusSerialClient,
    device_id: int = 2,
    on_error: Callable[[Field, Exception], None] | None = None,
    *,
    float_low_word_first: bool = FLOAT_LOW_WORD_FIRST,
    fixed_low_word_first: bool = FIXED_LOW_WORD_FIRST,
) -> list[Measurement]:
    """Read every supported field; report and skip the ones that fail.

    Units reject unsupported objects with Modbus exception 2. A failed field
    must not throw away the values that were read successfully. However, if
    the serial connection drops or the unit stops responding completely,
    abort early instead of stalling through all 26 registers.
    """
    measurements: list[Measurement] = []
    consecutive_timeouts = 0

    for field in FIELDS:
        try:
            registers = await read(
                client, field.address, field.count, device_id
            )
            value = (
                decode_float(registers, low_word_first=float_low_word_first)
                if field.kind == "float"
                else decode_energy(registers, low_word_first=fixed_low_word_first)
            )
            consecutive_timeouts = 0
        except ConnectionException:
            raise
        except ModbusIOException as exc:
            consecutive_timeouts += 1
            if on_error is not None:
                on_error(field, exc)
            if consecutive_timeouts >= MAX_CONSECUTIVE_TIMEOUTS:
                raise ModbusIOException(
                    f"unit {device_id} stopped responding after "
                    f"{consecutive_timeouts} consecutive timeouts ({exc})"
                ) from exc
            continue
        except Exception as exc:
            consecutive_timeouts = 0
            if on_error is not None:
                on_error(field, exc)
            continue

        measurements.append(
            Measurement(
                name=field.name,
                raw=value,
                unit=field.unit,
                device_id=device_id,
            )
        )

    return measurements
