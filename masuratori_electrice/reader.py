"""Read holding registers. Nothing else."""

from __future__ import annotations

from pymodbus.client import AsyncModbusSerialClient
from pymodbus.exceptions import ModbusException
from pymodbus.pdu import ExceptionResponse

from .constants import MODBUS_EXCEPTIONS


async def read(
    client: AsyncModbusSerialClient,
    address: int,
    count: int,
    device_id: int = 2,
) -> list[int]:
    response = await client.read_holding_registers(
        address, count=count, device_id=device_id
    )

    if isinstance(response, ExceptionResponse):
        code = response.exception_code
        meaning = MODBUS_EXCEPTIONS.get(code)
        detail = f"modbus exception {code} ({meaning})" if meaning else f"modbus exception {code}"
        raise ModbusException(detail)
    if response.isError():
        raise ModbusException(str(response))

    registers = list(response.registers)
    if len(registers) != count:
        raise ModbusException(
            f"short response at {address}: expected {count} register(s), got {len(registers)}"
        )

    return registers
