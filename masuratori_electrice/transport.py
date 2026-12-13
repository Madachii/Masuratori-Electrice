"""Serial port discovery and client construction."""

from __future__ import annotations

from dataclasses import dataclass

import serial
from pymodbus.client import AsyncModbusSerialClient
from serial.tools import list_ports

from .models import SerialSettings


@dataclass(frozen=True)
class PortInfo:
    device: str
    description: str
    hwid: str
    is_usb: bool
    is_bluetooth: bool

    def label(self) -> str:
        if self.description and self.description.lower() != "n/a":
            return f"{self.device} ({self.description})"
        return self.device


def _is_bluetooth_port(description: str, hwid: str) -> bool:
    desc = description.lower()
    hw = hwid.upper()
    return "bluetooth" in desc or "BTHENUM" in hw or "BTHMODEM" in hw


def _is_usb_port(vid: int | None, description: str, hwid: str) -> bool:
    if vid is not None:
        return True
    desc = description.upper()
    hw = hwid.upper()
    return "USB" in desc or "USB" in hw or "FTDI" in desc or "CH340" in desc or "CP210" in desc


def list_port_infos() -> list[PortInfo]:
    """Return every detected serial port, USB adapters first, Bluetooth last."""
    infos: list[PortInfo] = []
    for port in list_ports.comports():
        description = port.description or ""
        hwid = port.hwid or ""
        is_bt = _is_bluetooth_port(description, hwid)
        is_usb = (not is_bt) and _is_usb_port(port.vid, description, hwid)
        infos.append(
            PortInfo(
                device=port.device,
                description=description,
                hwid=hwid,
                is_usb=is_usb,
                is_bluetooth=is_bt,
            )
        )

    infos.sort(key=lambda info: (info.is_bluetooth, not info.is_usb, info.device))
    return infos


def available_ports(*, include_bluetooth: bool = False) -> list[str]:
    """Return usable serial port names, prioritizing USB-RS485 adapters.

    Windows Bluetooth virtual COM ports block for 10-30 s before raising a
    semaphore timeout, so they are skipped during automatic discovery unless
    explicitly requested via ``--port``.
    """
    return [
        info.device
        for info in list_port_infos()
        if include_bluetooth or not info.is_bluetooth
    ]


def diagnose_port_error(port: str) -> str:
    """Return an explicit, user-facing reason why ``port`` could not be opened."""
    infos = list_port_infos()
    by_name = {info.device.upper(): info for info in infos}
    info = by_name.get(port.upper())

    if info is None:
        usable = [p.label() for p in infos if not p.is_bluetooth]
        if usable:
            return (
                f"port {port} does not exist (detected: {', '.join(usable)})"
            )
        if infos:
            bt = ", ".join(p.label() for p in infos)
            return (
                f"port {port} does not exist (only Bluetooth ports detected: {bt}; "
                "check USB-RS485 adapter cable/driver)"
            )
        return (
            f"port {port} does not exist and no serial ports are detected "
            "(plug in the USB-RS485 adapter and check its driver)"
        )

    if info.is_bluetooth:
        usable = [p.label() for p in infos if not p.is_bluetooth]
        hint = f"; try {', '.join(usable)}" if usable else ""
        return (
            f"{info.label()} is a Bluetooth virtual COM port, not a USB-RS485 adapter{hint}"
        )

    # pymodbus swallows the underlying OSError and returns False; probe once
    # with pyserial to surface the exact OS cause (e.g. Access is denied).
    try:
        handle = serial.Serial(port=port, timeout=0.1, write_timeout=0.1)
        handle.close()
    except PermissionError as exc:
        return (
            f"{port} is busy / access denied ({exc}); close any program using it "
            "(PXPM, PuTTY, another masuratori process)"
        )
    except serial.SerialException as exc:
        msg = str(exc)
        if "Access is denied" in msg or "PermissionError" in msg:
            return (
                f"{port} is busy / access denied ({msg}); close any program using it "
                "(PXPM, PuTTY, another masuratori process)"
            )
        if "semaphore timeout" in msg.lower():
            return f"{port} timed out while opening ({msg}); this is usually a Bluetooth or faulty port"
        return f"cannot open {port}: {msg}"
    except OSError as exc:
        return f"cannot open {port}: {exc}"

    return f"cannot open {port} (failed to initialize Modbus serial transport)"


def build(settings: SerialSettings) -> AsyncModbusSerialClient:
    if not settings.port:
        raise ValueError("a port is required")
    return AsyncModbusSerialClient(
        port=settings.port,
        baudrate=settings.baudrate,
        bytesize=settings.bytesize,
        parity=settings.parity,
        stopbits=settings.stopbits,
        timeout=settings.timeout,
        retries=settings.retries,
    )


async def connect(settings: SerialSettings) -> AsyncModbusSerialClient:
    client = build(settings)
    try:
        if not await client.connect():
            raise ConnectionError(diagnose_port_error(settings.port or ""))
    except Exception:
        client.close()
        raise
    return client
