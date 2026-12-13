"""Tests for CLI commands, COM port filtering, multi-slave discovery, and decoder guards."""

from __future__ import annotations

import io
import math
import struct
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from pymodbus.exceptions import ConnectionException, ModbusException, ModbusIOException

from masuratori_electrice.cli import main
from masuratori_electrice.measurements import (
    decode_energy,
    decode_float,
    read_all,
    read_word_order,
)
from masuratori_electrice.models import HealthStatus
from masuratori_electrice.reader import read
from masuratori_electrice.transport import PortInfo, available_ports, list_port_infos


class _FakePort:
    def __init__(self, device: str, description: str, hwid: str, vid: int | None = None):
        self.device = device
        self.description = description
        self.hwid = hwid
        self.vid = vid


class _FakeResponse:
    def __init__(self, registers: list[int]):
        self.registers = registers

    def isError(self) -> bool:
        return False


class _StubClient:
    def __init__(self, registers: list[int]):
        self.registers = registers

    async def read_holding_registers(self, address: int, *, count: int = 1, device_id: int = 1):
        return _FakeResponse(self.registers)


class _OpenClient:
    def close(self) -> None:
        pass


class TransportDiscoveryTests(unittest.TestCase):
    def test_bluetooth_skipped_and_usb_prioritized(self) -> None:
        fake_ports = [
            _FakePort("COM5", "Standard Serial over Bluetooth link (COM5)", "BTHENUM\\..."),
            _FakePort("COM1", "Communications Port (COM1)", "ACPI\\PNP0501\\1"),
            _FakePort("COM8", "USB-SERIAL CH340 (COM8)", "USB VID:PID=1A86:7523", vid=0x1A86),
            _FakePort("COM6", "Standard Serial over Bluetooth link (COM6)", "BTHENUM\\..."),
        ]
        with patch("masuratori_electrice.transport.list_ports.comports", return_value=fake_ports):
            self.assertEqual(available_ports(), ["COM8", "COM1"])
            self.assertEqual(available_ports(include_bluetooth=True), ["COM8", "COM1", "COM5", "COM6"])
            infos = list_port_infos()
            self.assertTrue(infos[0].is_usb)
            self.assertEqual(infos[0].device, "COM8")
            self.assertTrue(infos[-1].is_bluetooth)


class DecoderAndReaderGuardTests(unittest.IsolatedAsyncioTestCase):
    def test_decode_float_rejects_nan_and_inf(self) -> None:
        # PXR invalid float sentinel / IEEE-754 NaN
        high, low = struct.unpack(">HH", struct.pack(">f", math.nan))
        with self.assertRaises(ValueError):
            decode_float([low, high])
        high_inf, low_inf = struct.unpack(">HH", struct.pack(">f", math.inf))
        with self.assertRaises(ValueError):
            decode_float([low_inf, high_inf])

    def test_decode_float_high_word_first(self) -> None:
        high, low = struct.unpack(">HH", struct.pack(">f", 400.25))
        self.assertAlmostEqual(decode_float([high, low], low_word_first=False), 400.25)

    def test_decode_energy_high_word_first(self) -> None:
        self.assertEqual(decode_energy([0x0001, 0x0002], low_word_first=False), 65538.0)

    async def test_reader_rejects_short_response(self) -> None:
        client = _StubClient([0x1234])
        with self.assertRaises(ModbusException):
            await read(client, 4610, 2, device_id=1)

    async def test_read_word_order_reads_402002_and_402003(self) -> None:
        async def fake_read(client, address, count, device_id=2):
            self.assertEqual(address, 2001)
            self.assertEqual(count, 2)
            return [0, 1]

        with patch("masuratori_electrice.measurements.read", new=fake_read):
            self.assertEqual(await read_word_order(None, 1), (False, True))

    async def test_read_all_aborts_after_consecutive_timeouts(self) -> None:
        calls = 0

        async def fake_read(client, address, count, device_id=2):
            nonlocal calls
            calls += 1
            raise ModbusIOException("timeout")

        with patch("masuratori_electrice.measurements.read", new=fake_read):
            with self.assertRaises(ModbusIOException):
                await read_all(None, device_id=1)

        self.assertEqual(calls, 3)

    async def test_read_all_re_raises_connection_exception_immediately(self) -> None:
        calls = 0

        async def fake_read(client, address, count, device_id=2):
            nonlocal calls
            calls += 1
            raise ConnectionException("port disconnected")

        with patch("masuratori_electrice.measurements.read", new=fake_read):
            with self.assertRaises(ConnectionException):
                await read_all(None, device_id=1)

        self.assertEqual(calls, 1)


class CliCheckAndRunTests(unittest.TestCase):
    def test_check_no_ports_explains_why(self) -> None:
        buf = io.StringIO()
        with (
            patch("masuratori_electrice.cli.list_port_infos", return_value=[]),
            redirect_stdout(buf),
        ):
            code = main(["check"])
        self.assertEqual(code, int(HealthStatus.PORT_ERROR))
        output = buf.getvalue()
        self.assertIn("no serial ports detected", output)

    def test_check_multi_slave_and_backend_ok(self) -> None:
        usb_port = PortInfo("COM8", "USB-SERIAL CH340 (COM8)", "USB VID:PID=1A86:7523", True, False)
        bt_port = PortInfo("COM5", "Bluetooth (COM5)", "BTHENUM", False, True)

        async def fake_scan_unit_list(client, units, on_found=None, **kwargs):
            return [(1, "EATON PXR25"), (2, "EATON PXR25")]

        async def fake_read_serial(client, unit):
            return f"0060001427{unit}"

        async def fake_read_word_order(client, unit):
            return True, True

        async def fake_read(client, address, count, device_id=2):
            high, low = struct.unpack(">HH", struct.pack(">f", 230.0))
            return [low, high]

        buf = io.StringIO()
        with (
            patch("masuratori_electrice.cli.list_port_infos", return_value=[usb_port, bt_port]),
            patch("masuratori_electrice.cli.connect", new=AsyncMock(return_value=_OpenClient())),
            patch("masuratori_electrice.cli.scan_unit_list", new=fake_scan_unit_list),
            patch("masuratori_electrice.cli.read_serial", new=fake_read_serial),
            patch("masuratori_electrice.cli.read_word_order", new=fake_read_word_order),
            patch("masuratori_electrice.cli.read", new=fake_read),
            patch(
                "masuratori_electrice.cli.check_backend",
                new=AsyncMock(return_value=(True, "reachable at http://localhost:8000 (2 counter(s) registered)")),
            ),
            redirect_stdout(buf),
        ):
            code = main(["check"])

        self.assertEqual(code, int(HealthStatus.OK))
        output = buf.getvalue()
        self.assertIn("COM8", output)
        self.assertIn("[SKIP] COM5", output)
        self.assertIn("multi-slave RS-485 bus verified (2 units: 1, 2)", output)
        self.assertIn("ALL CHECKS PASSED", output)

    def test_check_reports_backend_down_explicitly(self) -> None:
        usb_port = PortInfo("COM8", "USB-SERIAL CH340 (COM8)", "USB VID:PID=1A86:7523", True, False)

        async def fake_scan_unit_list(client, units, on_found=None, **kwargs):
            return [(1, "EATON PXR25")]

        async def fake_read_serial(client, unit):
            return "00600014270"

        async def fake_read_word_order(client, unit):
            return True, True

        async def fake_read(client, address, count, device_id=2):
            return [0, 0]

        buf = io.StringIO()
        with (
            patch("masuratori_electrice.cli.list_port_infos", return_value=[usb_port]),
            patch("masuratori_electrice.cli.connect", new=AsyncMock(return_value=_OpenClient())),
            patch("masuratori_electrice.cli.scan_unit_list", new=fake_scan_unit_list),
            patch("masuratori_electrice.cli.read_serial", new=fake_read_serial),
            patch("masuratori_electrice.cli.read_word_order", new=fake_read_word_order),
            patch("masuratori_electrice.cli.read", new=fake_read),
            patch(
                "masuratori_electrice.cli.check_backend",
                new=AsyncMock(return_value=(False, "cannot connect to http://localhost:8000")),
            ),
            redirect_stdout(buf),
        ):
            code = main(["check"])

        self.assertEqual(code, int(HealthStatus.BACKEND_ERROR))
        self.assertIn("HARDWARE OK", buf.getvalue())

    def test_default_command_auto_discovers_and_runs_once(self) -> None:
        sent_urls: list[str] = []

        async def fake_scan_unit_list(client, units, on_found=None, **kwargs):
            return [(1, "EATON PXR25"), (2, "EATON PXR25")]

        async def fake_read_serial(client, unit):
            return f"0060001427{unit}"

        async def fake_read_word_order(client, unit):
            return True, True

        async def fake_read_all(client, device_id=2, on_error=None, **kwargs):
            return [
                SimpleNamespace(name="intensity_l1", raw=12.5, unit="A", device_id=device_id),
            ]

        async def fake_send(measurements, url, *, password=None):
            sent_urls.append(url)
            self.assertEqual(password, "secret-key")
            return True

        ensure_mock = AsyncMock(return_value=True)
        buf = io.StringIO()
        with (
            patch("masuratori_electrice.cli.available_ports", return_value=["COM8"]),
            patch("masuratori_electrice.cli.connect", new=AsyncMock(return_value=_OpenClient())),
            patch("masuratori_electrice.cli.scan_unit_list", new=fake_scan_unit_list),
            patch("masuratori_electrice.cli.read_serial", new=fake_read_serial),
            patch("masuratori_electrice.cli.read_word_order", new=fake_read_word_order),
            patch("masuratori_electrice.cli.read_all", new=fake_read_all),
            patch("masuratori_electrice.cli.ensure_counter", new=ensure_mock),
            patch("masuratori_electrice.cli.send", new=fake_send),
            redirect_stdout(buf),
        ):
            code = main(["--once", "--password", "secret-key"])

        self.assertEqual(code, 0)
        for call in ensure_mock.await_args_list:
            self.assertEqual(call.kwargs.get("password"), "secret-key")
        self.assertEqual(
            sent_urls,
            [
                "http://localhost:8000/api/counters/00600014271/measurements",
                "http://localhost:8000/api/counters/00600014272/measurements",
            ],
        )


if __name__ == "__main__":
    unittest.main()
