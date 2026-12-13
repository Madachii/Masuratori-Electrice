"""Command line interface: run (default), check, health, measure, scan, read, simulate."""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
import time
from dataclasses import dataclass

from pymodbus.client import AsyncModbusSerialClient

from .constants import (
    CURRENT_L1_ADDRESS,
    DEVICE_NAME_ADDRESS,
    DEVICE_NAME_COUNT,
    VOLTAGE_L1_L2_ADDRESS,
)
from .health import check as health_check, identify, read_serial
from .measurements import decode_float, read_all, read_word_order
from .models import HealthResult, HealthStatus, Measurement, SerialSettings
from .reader import read
from .scan import (
    DEFAULT_DISCOVER_END,
    DEFAULT_SCAN_TIMEOUT,
    INTER_UNIT_DELAY,
    scan_port,
    scan_unit_list,
)
from .sender import (
    API_BASE,
    check_backend,
    counter_code,
    counter_url,
    ensure_counter,
    send,
)
from .simulator import SIMULATED_COUNTER_CODES, Simulator
from .transport import available_ports, connect, list_port_infos

MESSAGES = {
    HealthStatus.PORT_ERROR: (
        "cannot open the serial port; check the COM name and close "
        "any program using it"
    ),
    HealthStatus.NO_RESPONSE: (
        "no reply; check A/B polarity, slave id, 19200 8E1, "
        "120 ohm termination and 24 V DC power"
    ),
    HealthStatus.BAD_IDENTITY: "a device answered, but it is not a PXR25",
    HealthStatus.BACKEND_ERROR: "hardware OK, but backend API is unreachable",
}

SUPPORTED_BAUDRATES = (9600, 19200, 38400, 57600)


@dataclass
class DiscoveredUnit:
    unit: int
    identity: str
    serial: str
    code: str
    float_low_word_first: bool = True
    fixed_low_word_first: bool = True


def _unit_arg(value: str) -> int:
    try:
        unit = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("unit must be an integer") from None
    if not 1 <= unit <= 247:
        raise argparse.ArgumentTypeError("unit must be between 1 and 247")
    return unit


def parse_units(value: str) -> list[int]:
    """Parse ``2,7,10-12`` into a de-duplicated list of slave IDs."""
    units: list[int] = []

    for part in value.split(","):
        part = part.strip()
        if not part:
            continue

        if "-" in part:
            first, last = part.split("-", 1)
            start, end = int(first), int(last)
        else:
            start = end = int(part)

        if not (1 <= start <= 247 and 1 <= end <= 247 and start <= end):
            raise ValueError(f"unit range outside 1..247: {part!r}")

        for unit in range(start, end + 1):
            if unit not in units:
                units.append(unit)

    if not units:
        raise ValueError("no units given")

    return units


def _resolve_requested_units(args: argparse.Namespace) -> list[int] | None:
    """Return explicit unit list from ``--unit``/``--units``, or ``None`` for auto-discovery."""
    if args.unit is not None and args.units:
        raise ValueError("use --unit or --units, not both")
    if args.units:
        return parse_units(args.units)
    if args.unit is not None:
        return [args.unit]
    return None


def _base_settings(
    args: argparse.Namespace,
    *,
    port: str | None = None,
    timeout: float = 1.0,
    retries: int = 1,
    device_id: int = 2,
) -> SerialSettings:
    return SerialSettings(
        port=port if port is not None else args.port,
        baudrate=args.baudrate,
        timeout=timeout,
        retries=retries,
        device_id=device_id,
    )


def _format_framing(settings: SerialSettings) -> str:
    return f"{settings.baudrate} {settings.bytesize}{settings.parity}{settings.stopbits}"


def _print_failure(result: HealthResult) -> None:
    print(f"FAILED: {MESSAGES[result.status]}")
    if result.port:
        print(f"  port:   {result.port}")
    if result.detail:
        print(f"  detail: {result.detail}")


def _print_no_ports_hint() -> None:
    infos = list_port_infos()
    bt_ports = [info.label() for info in infos if info.is_bluetooth]
    print("FAILED: no usable USB-RS485 serial port found.")
    if bt_ports:
        print(f"  skipped Bluetooth ports: {', '.join(bt_ports)}")
    print("  why: no USB-serial adapter is connected or its driver is missing.")
    print("  fix: plug in the USB-RS485 adapter (e.g. CH340/FTDI), check Device Manager")
    print("       under 'Ports (COM & LPT)', or specify one manually with --port COMx.")


def _print_no_response_checklist(
    port: str,
    framing: str,
    probed_desc: str,
) -> None:
    print(f"FAILED: opened {port} ({framing}), but no device answered ({probed_desc}).")
    print("  check:")
    print("    1. 24 V DC auxiliary power is connected to the PXR interface module")
    print("       (Modbus RTU does NOT work without 24 V DC even if the breaker has load).")
    print("    2. RS-485 wiring: A -> A, B -> B, COM -> COM (try swapping A and B if reversed).")
    print("    3. 120 ohm termination resistor across A and B at the far end of the bus.")
    print(f"    4. Serial framing matches on every meter (default {framing}).")
    print("    5. Multiple meters on one bus: every meter MUST have a unique Slave ID")
    print("       (factory default is 2 on all units; duplicate IDs cause collisions).")
    print("    6. Slave ID outside probed range: run 'uv run masuratori scan --start 1 --end 247'.")


async def _probe_units_on_port(
    port: str,
    args: argparse.Namespace,
    requested_units: list[int] | None,
    *,
    probe_timeout: float,
    on_found=None,
) -> tuple[AsyncModbusSerialClient, list[tuple[int, str]]]:
    """Open ``port`` and probe either requested units or ``start..end``."""
    settings = _base_settings(
        args,
        port=port,
        timeout=probe_timeout,
        retries=1 if requested_units is not None else 0,
    )
    client = await connect(settings)
    try:
        if requested_units is not None:
            units_to_probe: list[int] | range = requested_units
        else:
            end = args.end if args.end is not None else DEFAULT_DISCOVER_END
            units_to_probe = range(args.start, end + 1)

        found = await scan_unit_list(client, units_to_probe, on_found=on_found)
        return client, found
    except Exception:
        client.close()
        raise


async def _inspect_unit(
    client: AsyncModbusSerialClient,
    unit: int,
    identity: str,
) -> DiscoveredUnit:
    try:
        serial = await read_serial(client, unit)
    except Exception:
        serial = ""
    code = counter_code(serial) if serial else f"pxr-unit-{unit}"
    float_lwf, fixed_lwf = await read_word_order(client, unit)
    return DiscoveredUnit(
        unit=unit,
        identity=identity,
        serial=serial,
        code=code,
        float_low_word_first=float_lwf,
        fixed_low_word_first=fixed_lwf,
    )


async def _discover_bus(
    args: argparse.Namespace,
    requested_units: list[int] | None,
    *,
    probe_timeout: float,
    verbose_progress: bool = True,
) -> tuple[str | None, list[tuple[int, str]], list[tuple[str, str]]]:
    """Find a working COM port and responding Modbus units.

    Returns ``(matched_port, found_units, port_errors)``.
    """
    ports = [args.port] if args.port else available_ports()
    if not ports:
        return None, [], []

    end = args.end if args.end is not None else DEFAULT_DISCOVER_END
    probe_label = (
        f"unit(s) {', '.join(str(u) for u in requested_units)}"
        if requested_units is not None
        else f"units {args.start}-{end}"
    )

    port_errors: list[tuple[str, str]] = []
    fallback_port: str | None = None
    fallback_found: list[tuple[int, str]] = []

    for port in ports:
        if verbose_progress:
            framing = _format_framing(_base_settings(args, port=port))
            print(f"probing {port} ({framing}) for {probe_label}...")
        try:
            client, found = await _probe_units_on_port(
                port,
                args,
                requested_units,
                probe_timeout=probe_timeout,
            )
            client.close()
        except Exception as exc:
            port_errors.append((port, str(exc)))
            continue

        pxr = [item for item in found if item[1].startswith("EATON PXR")]
        if pxr:
            return port, found, port_errors

        if found and fallback_port is None:
            fallback_port = port
            fallback_found = found
        elif fallback_port is None:
            fallback_port = port

    return fallback_port, fallback_found, port_errors


def _pick_single_port(args: argparse.Namespace) -> str | None:
    if args.port:
        return args.port
    ports = available_ports()
    if not ports:
        _print_no_ports_hint()
        return None
    if len(ports) > 1:
        print(f"auto-selected {ports[0]} (other ports detected: {', '.join(ports[1:])}; override with --port)")
    return ports[0]


# ---------------------------------------------------------------------------
# check (comprehensive pre-flight diagnostics)
# ---------------------------------------------------------------------------


async def _check_async(args: argparse.Namespace) -> int:
    try:
        requested_units = _resolve_requested_units(args)
    except ValueError as exc:
        print(f"[FAIL] invalid --unit/--units: {exc}")
        return 2

    end = args.end if args.end is not None else DEFAULT_DISCOVER_END
    if requested_units is None and args.start > end:
        print("[FAIL] --start must be less than or equal to --end")
        return 2

    probe_timeout = (
        args.timeout
        if args.timeout is not None
        else (1.0 if requested_units is not None else DEFAULT_SCAN_TIMEOUT)
    )
    if probe_timeout <= 0:
        print("[FAIL] --timeout must be greater than zero")
        return 2

    base_url = args.url or API_BASE
    framing = _format_framing(_base_settings(args))

    # 1. Serial ports
    print("[1/4] Serial ports")
    infos = list_port_infos()
    usable = [info for info in infos if not info.is_bluetooth]
    bluetooth = [info for info in infos if info.is_bluetooth]

    if not infos:
        print("  [FAIL] no serial ports detected on this machine.")
        print("         plug in the USB-RS485 adapter and verify its driver in Device Manager.")
        return int(HealthStatus.PORT_ERROR)

    for info in usable:
        tag = "USB" if info.is_usb else "serial"
        print(f"  [OK]   {info.label()} [{tag}]")
    for info in bluetooth:
        print(f"  [SKIP] {info.label()} [Bluetooth virtual COM - ignored automatically]")

    candidate_ports = [args.port] if args.port else [info.device for info in usable]
    if not candidate_ports:
        print("  [FAIL] only Bluetooth COM ports were found; no USB-RS485 adapter detected.")
        print("         plug in the USB-RS485 adapter or pass --port COMx explicitly.")
        return int(HealthStatus.PORT_ERROR)

    # 2. Open COM port & probe Modbus RTU bus
    probe_desc = (
        f"unit(s) {', '.join(str(u) for u in requested_units)}"
        if requested_units is not None
        else f"units {args.start}-{end}"
    )
    print(f"\n[2/4] Opening COM port & probing RS-485 bus ({framing}, {probe_desc})")

    opened_ports: list[str] = []
    open_errors: list[tuple[str, str]] = []
    selected_port: str | None = None
    selected_client: AsyncModbusSerialClient | None = None
    found_devices: list[tuple[int, str]] = []

    for port in candidate_ports:
        try:
            client, found = await _probe_units_on_port(
                port,
                args,
                requested_units,
                probe_timeout=probe_timeout,
            )
        except Exception as exc:
            print(f"  [FAIL] {port}: {exc}")
            open_errors.append((port, str(exc)))
            continue

        opened_ports.append(port)
        pxr_found = [item for item in found if item[1].startswith("EATON PXR")]
        if pxr_found:
            print(f"  [OK]   {port} opened — {len(pxr_found)} PXR unit(s) answered")
            selected_port = port
            selected_client = client
            found_devices = found
            break

        client.close()
        if found:
            names = ", ".join(f"unit {u} ({name!r})" for u, name in found)
            print(f"  [WARN] {port} opened — non-PXR device(s) answered: {names}")
            if selected_port is None:
                selected_port = port
                found_devices = found
        else:
            print(f"  [WARN] {port} opened — no device answered on {probe_desc}")

    if not opened_ports:
        print("\nRESULT: FAILED (could not open any serial port).")
        return int(HealthStatus.PORT_ERROR)

    if not found_devices:
        print()
        _print_no_response_checklist(opened_ports[0], framing, probe_desc)
        return int(HealthStatus.NO_RESPONSE)

    pxr_devices = [item for item in found_devices if item[1].startswith("EATON PXR")]
    if not pxr_devices:
        print("\n[FAIL] A device answered, but none identified as an Eaton PXR trip unit.")
        return int(HealthStatus.BAD_IDENTITY)

    # 3. Verify every discovered PXR unit (serial, word order, sample register read)
    print("\n[3/4] Verifying PXR unit(s) & live register reads")
    assert selected_client is not None
    pxr25_units: list[DiscoveredUnit] = []
    pxr20_units: list[int] = []
    read_failures = 0

    try:
        # Close discovery handle and reopen with a 1.0 s timeout for detailed reads.
        selected_client.close()
        selected_client = None
        await asyncio.sleep(0.15)
        verify_timeout = args.timeout if args.timeout is not None else 1.0
        selected_client = await connect(
            _base_settings(args, port=selected_port, timeout=verify_timeout, retries=1)
        )

        seen_codes: dict[str, int] = {}
        for idx, (unit, identity) in enumerate(pxr_devices):
            if idx > 0:
                await asyncio.sleep(INTER_UNIT_DELAY)

            info = await _inspect_unit(selected_client, unit, identity)
            order_desc = (
                f"float={'low-first' if info.float_low_word_first else 'high-first'}, "
                f"fixed={'low-first' if info.fixed_low_word_first else 'high-first'}"
            )
            serial_desc = info.serial or f"<none; fallback {info.code}>"

            if identity.startswith("EATON PXR25"):
                pxr25_units.append(info)
                print(
                    f"  [OK]   unit {unit:03d}: {identity} | serial={serial_desc} "
                    f"| code={info.code} | {order_desc}"
                )
            else:
                pxr20_units.append(unit)
                print(
                    f"  [WARN] unit {unit:03d}: {identity} (PXR20 measures currents only; "
                    f"voltage/power/energy require PXR25) | serial={serial_desc}"
                )

            if info.code in seen_codes:
                print(
                    f"  [WARN] duplicate counter code {info.code!r} on units "
                    f"{seen_codes[info.code]} and {unit}"
                )
            seen_codes[info.code] = unit

            # Test reading one current register (I_L1) and one voltage register (U_L1L2).
            sample_parts: list[str] = []
            try:
                i_regs = await read(selected_client, CURRENT_L1_ADDRESS, 2, unit)
                i_val = decode_float(i_regs, low_word_first=info.float_low_word_first)
                sample_parts.append(f"I_L1={i_val:.2f} A")
            except Exception as exc:
                read_failures += 1
                print(f"  [FAIL] unit {unit:03d}: could not read I_L1 (4610): {exc}")

            if identity.startswith("EATON PXR25"):
                try:
                    u_regs = await read(selected_client, VOLTAGE_L1_L2_ADDRESS, 2, unit)
                    u_val = decode_float(u_regs, low_word_first=info.float_low_word_first)
                    sample_parts.append(f"U_L1L2={u_val:.1f} V")
                except Exception as exc:
                    read_failures += 1
                    print(f"  [FAIL] unit {unit:03d}: could not read U_L1L2 (4622): {exc}")

            if sample_parts:
                print(f"         live read OK: {', '.join(sample_parts)}")

        if len(pxr_devices) > 1:
            unit_list = ", ".join(str(u) for u, _ in pxr_devices)
            print(f"  [OK]   multi-slave RS-485 bus verified ({len(pxr_devices)} units: {unit_list})")
    finally:
        if selected_client is not None:
            selected_client.close()

    if not pxr25_units:
        print("\nRESULT: FAILED (no PXR25 unit found; only PXR20 answered).")
        return int(HealthStatus.BAD_IDENTITY)

    if read_failures:
        print(f"\nRESULT: FAILED ({read_failures} sample register read(s) failed).")
        return int(HealthStatus.NO_RESPONSE)

    # 4. Backend API check
    print(f"\n[4/4] Backend API ({base_url})")
    if args.skip_backend:
        print("  [SKIP] skipped (--skip-backend)")
        backend_ok = True
    else:
        backend_ok, backend_detail = await check_backend(
            base_url, password=args.password
        )
        if backend_ok:
            print(f"  [OK]   {backend_detail}")
        else:
            print(f"  [FAIL] {backend_detail}")

    print()
    if backend_ok:
        unit_ids = ",".join(str(u.unit) for u in pxr25_units)
        print(
            f"ALL CHECKS PASSED: {selected_port}, {len(pxr25_units)} PXR25 unit(s) "
            f"(unit {unit_ids}), backend ready."
        )
        print("Run continuously with: uv run masuratori")
        return int(HealthStatus.OK)

    print(
        f"HARDWARE OK ({selected_port}, {len(pxr25_units)} PXR25 unit(s)), "
        "but backend is not reachable."
    )
    print("Start the backend, then run: uv run masuratori")
    return int(HealthStatus.BACKEND_ERROR)


def _check(args: argparse.Namespace) -> int:
    return asyncio.run(_check_async(args))


# ---------------------------------------------------------------------------
# health (legacy concise check, keeps exit codes 0/1/2/3)
# ---------------------------------------------------------------------------


def _health(args: argparse.Namespace) -> int:
    timeout = args.timeout if args.timeout is not None else 1.0
    if timeout <= 0:
        print("--timeout must be greater than zero")
        return 2
    settings = _base_settings(
        args,
        port=args.port,
        timeout=timeout,
        device_id=args.unit or 2,
    )
    result = asyncio.run(health_check(settings))

    if result.status is HealthStatus.OK:
        print(f"OK: {result.port}, {result.identity}, unit {settings.device_id}")
    else:
        _print_failure(result)

    return int(result.status)


# ---------------------------------------------------------------------------
# read (raw registers)
# ---------------------------------------------------------------------------


async def _read_async(args: argparse.Namespace) -> int:
    port = _pick_single_port(args)
    if not port:
        return 1

    timeout = args.timeout if args.timeout is not None else 1.0
    if timeout <= 0:
        print("--timeout must be greater than zero")
        return 2

    settings = _base_settings(
        args,
        port=port,
        timeout=timeout,
        device_id=args.unit or 2,
    )
    try:
        client = await connect(settings)
    except Exception as exc:
        print(f"FAILED: {exc}")
        return 1

    try:
        registers = await read(
            client, args.address, args.count, settings.device_id
        )
    except Exception as exc:
        print(f"FAILED: {exc}")
        return 2
    finally:
        client.close()

    print(" ".join(f"{register:04X}" for register in registers))
    return 0


def _read(args: argparse.Namespace) -> int:
    return asyncio.run(_read_async(args))


# ---------------------------------------------------------------------------
# scan (probe slave ID range)
# ---------------------------------------------------------------------------


async def _scan_async(args: argparse.Namespace) -> int:
    port = _pick_single_port(args)
    if not port:
        return 1

    end = args.end if args.end is not None else 247
    if args.start > end:
        print("--start must be less than or equal to --end")
        return 2

    timeout = args.timeout if args.timeout is not None else DEFAULT_SCAN_TIMEOUT
    if timeout <= 0:
        print("--timeout must be greater than zero")
        return 2

    settings = _base_settings(args, port=port, timeout=timeout, retries=0)
    speed = _format_framing(settings)

    print(
        f"scanning {port}, units {args.start:03d}-{end:03d} "
        f"at {speed} (timeout {timeout:g}s)"
    )

    try:
        found = await scan_port(
            settings,
            args.start,
            end,
            on_found=lambda unit, identity: print(
                f"  unit {unit:03d}: {identity}"
            ),
        )
    except Exception as exc:
        print(f"FAILED: {exc}")
        return 1

    pxr = [item for item in found if item[1].startswith("EATON PXR")]
    if not found:
        print(
            "no device answered; check A/B, 24 V DC, "
            f"{speed}, 120 ohm termination and slave IDs"
        )
        return 2

    print(f"{len(pxr)} PXR unit(s) found, {len(found)} device(s) answered")
    if not pxr:
        print("none of the devices identified as EATON PXR")
        return 2

    return 0


def _scan(args: argparse.Namespace) -> int:
    return asyncio.run(_scan_async(args))


# ---------------------------------------------------------------------------
# run (default) & measure (single-shot or interval)
# ---------------------------------------------------------------------------


def _format_live_summary(
    unit_info: DiscoveredUnit,
    measurements: list[Measurement],
    sent_ok: bool,
    skipped_count: int,
) -> str:
    by_name = {m.name: m.raw for m in measurements}
    parts: list[str] = []
    if "intensity_l1" in by_name:
        parts.append(
            f"I=({by_name.get('intensity_l1', 0):.1f}, "
            f"{by_name.get('intensity_l2', 0):.1f}, "
            f"{by_name.get('intensity_l3', 0):.1f})A"
        )
    if "voltage_l1_n" in by_name:
        parts.append(
            f"U_LN=({by_name.get('voltage_l1_n', 0):.1f}, "
            f"{by_name.get('voltage_l2_n', 0):.1f}, "
            f"{by_name.get('voltage_l3_n', 0):.1f})V"
        )
    if "active_power" in by_name:
        parts.append(f"P={by_name['active_power']:.0f}W")
    if "frequency" in by_name:
        parts.append(f"f={by_name['frequency']:.1f}Hz")
    if "active_energy_combined" in by_name:
        parts.append(f"E={by_name['active_energy_combined']:.0f}kWh")

    post_status = "POST OK" if sent_ok else "POST FAILED"
    skip_note = f", {skipped_count} skipped" if skipped_count else ""
    summary = "  ".join(parts) if parts else f"{len(measurements)} values"
    return (
        f"[{time.strftime('%H:%M:%S')}] unit {unit_info.unit:03d} ({unit_info.code}): "
        f"{summary}  [{post_status}{skip_note}]"
    )


def _print_measurement_table(
    unit_info: DiscoveredUnit,
    measurements: list[Measurement],
    skipped: list[str],
    sent_ok: bool,
) -> None:
    print(f"\nunit {unit_info.unit:03d}  {unit_info.identity}  contor {unit_info.code}")
    for note in skipped:
        print(f"  skipped: {note}")
    for measurement in measurements:
        print(
            f"{measurement.name:<24} "
            f"{measurement.raw:>12.3f} "
            f"{measurement.unit}"
        )
    print(f"  backend: {'POST OK' if sent_ok else 'POST FAILED (is the backend running?)'}")


async def _run_poll_async(
    args: argparse.Namespace,
    *,
    continuous: bool,
) -> int:
    try:
        requested_units = _resolve_requested_units(args)
    except ValueError as exc:
        print(f"FAILED: {exc}")
        return 2

    end = args.end if args.end is not None else DEFAULT_DISCOVER_END
    if requested_units is None and args.start > end:
        print("FAILED: --start must be less than or equal to --end")
        return 2

    read_timeout = args.timeout if args.timeout is not None else 1.0
    if read_timeout <= 0:
        print("FAILED: --timeout must be greater than zero")
        return 2

    interval = args.interval if args.interval is not None else 2.0
    if interval <= 0:
        print("FAILED: --interval must be greater than zero")
        return 2

    base_url = args.url or API_BASE
    probe_timeout = (
        read_timeout
        if requested_units is not None
        else min(read_timeout, DEFAULT_SCAN_TIMEOUT)
    )

    ports = [args.port] if args.port else available_ports()
    if not ports:
        _print_no_ports_hint()
        return 1

    port, found, port_errors = await _discover_bus(
        args,
        requested_units,
        probe_timeout=probe_timeout,
        verbose_progress=True,
    )

    if port is None:
        for failed_port, err in port_errors:
            print(f"FAILED: {failed_port}: {err}")
        if not port_errors:
            _print_no_ports_hint()
        return 1

    pxr_found = [item for item in found if item[1].startswith("EATON PXR")]
    if not pxr_found:
        if found:
            names = ", ".join(f"unit {u} ({name!r})" for u, name in found)
            print(f"FAILED: non-PXR device(s) answered on {port}: {names}")
            return 3
        probe_desc = (
            f"unit(s) {', '.join(str(u) for u in requested_units)}"
            if requested_units is not None
            else f"units {args.start}-{end}"
        )
        _print_no_response_checklist(
            port,
            _format_framing(_base_settings(args, port=port)),
            probe_desc,
        )
        return 2

    if requested_units is not None:
        found_ids = {u for u, _ in pxr_found}
        missing = [u for u in requested_units if u not in found_ids]
        for u in missing:
            print(f"unit {u:03d}: no PXR reply on {port}; skipping")

    # Give Windows USB-serial drivers a brief moment to release the handle from discovery.
    await asyncio.sleep(0.15)
    settings = _base_settings(args, port=port, timeout=read_timeout, retries=1)
    try:
        client = await connect(settings)
    except Exception as exc:
        print(f"FAILED: {exc}")
        return 1

    try:
        units: list[DiscoveredUnit] = []
        for idx, (unit, identity) in enumerate(pxr_found):
            if idx > 0:
                await asyncio.sleep(INTER_UNIT_DELAY)
            info = await _inspect_unit(client, unit, identity)
            if not info.serial:
                print(f"unit {unit:03d}: no serial number, using code {info.code}")
            units.append(info)

        unit_summary = ", ".join(f"{u.unit} ({u.code})" for u in units)
        if continuous:
            print(
                f"Connected on {port} ({_format_framing(settings)}) — "
                f"polling {len(units)} unit(s): {unit_summary} every {interval:g}s "
                f"-> {base_url} (Ctrl+C to stop)"
            )

        registered: set[str] = set()
        cycle = 0

        while True:
            cycle += 1
            started = time.monotonic()
            read_ok = 0

            for idx, unit_info in enumerate(units):
                if idx > 0:
                    await asyncio.sleep(INTER_UNIT_DELAY)

                skipped: list[str] = []
                try:
                    measurements = await read_all(
                        client,
                        unit_info.unit,
                        on_error=lambda field, exc: skipped.append(
                            f"{field.name} ({exc})"
                        ),
                        float_low_word_first=unit_info.float_low_word_first,
                        fixed_low_word_first=unit_info.fixed_low_word_first,
                    )
                except Exception as exc:
                    print(f"unit {unit_info.unit:03d}: FAILED ({exc})")
                    continue

                if not measurements:
                    print(f"unit {unit_info.unit:03d}: FAILED (no values could be read)")
                    continue

                if unit_info.code not in registered:
                    if await ensure_counter(
                        base_url,
                        unit_info.code,
                        f"Contor {unit_info.serial or unit_info.code}",
                        password=args.password,
                    ):
                        registered.add(unit_info.code)
                    else:
                        print(f"unit {unit_info.unit:03d}: counter registration failed")

                sent_ok = await send(
                    measurements,
                    counter_url(base_url, unit_info.code),
                    password=args.password,
                )
                read_ok += 1

                if not continuous or cycle == 1:
                    _print_measurement_table(unit_info, measurements, skipped, sent_ok)
                else:
                    print(
                        _format_live_summary(
                            unit_info, measurements, sent_ok, len(skipped)
                        )
                    )

            if not continuous:
                print(f"\n{read_ok}/{len(units)} unit(s) read")
                return 0 if read_ok else 2

            elapsed = time.monotonic() - started
            await asyncio.sleep(max(0.0, interval - elapsed))
    finally:
        client.close()


def _run(args: argparse.Namespace) -> int:
    try:
        return asyncio.run(_run_poll_async(args, continuous=not args.once))
    except KeyboardInterrupt:
        print("\nstopped")
        return 0


def _measure(args: argparse.Namespace) -> int:
    continuous = args.interval is not None and not args.once
    try:
        return asyncio.run(_run_poll_async(args, continuous=continuous))
    except KeyboardInterrupt:
        print("\nstopped")
        return 0


# ---------------------------------------------------------------------------
# simulate
# ---------------------------------------------------------------------------


async def _simulate_async(args: argparse.Namespace) -> None:
    base_url = args.url or API_BASE
    # Independent simulators, so each fake counter keeps its own energy values.
    codes = (
        (counter_code(args.counter_code),)
        if args.counter_code
        else SIMULATED_COUNTER_CODES
    )
    simulators = [Simulator(counter_code=code) for code in codes]
    registered: set[str] = set()

    while True:
        started = time.monotonic()
        simulator = random.choice(simulators)
        code = simulator.counter_code
        if code not in registered and await ensure_counter(
            base_url, code, f"Simulat {code}", password=args.password
        ):
            registered.add(code)

        await send(
            simulator.next(),
            counter_url(base_url, code),
            password=args.password,
        )
        elapsed = time.monotonic() - started
        await asyncio.sleep(max(0.0, 1.0 - elapsed))


def _simulate(args: argparse.Namespace) -> int:
    try:
        asyncio.run(_simulate_async(args))
    except KeyboardInterrupt:
        print("stopped")
    return 0


# ---------------------------------------------------------------------------
# entrypoint
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="masuratori",
        description=(
            "Modbus RTU reader for Eaton PXR25 trip units. "
            "With no command, auto-detects the USB-RS485 COM port and PXR25 unit(s) "
            "and polls them continuously. Run 'masuratori check' to verify setup."
        ),
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="run",
        choices=("run", "check", "health", "measure", "scan", "read", "simulate"),
        help="run (default), check, health, measure, scan, read or simulate",
    )
    parser.add_argument(
        "--port",
        help="serial port (e.g. COM8); auto-detected if omitted (Bluetooth ports skipped)",
    )
    parser.add_argument("--unit", type=_unit_arg, help="single slave address (1-247)")
    parser.add_argument(
        "--units",
        help="comma/range list of slave IDs for multi-slave bus, e.g. 1,2,7-10",
    )
    parser.add_argument(
        "--start",
        type=_unit_arg,
        default=1,
        help="first slave ID to probe during scan/auto-discovery (default: 1)",
    )
    parser.add_argument(
        "--end",
        type=_unit_arg,
        default=None,
        help=(
            f"last slave ID to probe (default: 247 for scan, "
            f"{DEFAULT_DISCOVER_END} for check/run/measure)"
        ),
    )
    parser.add_argument(
        "--baudrate",
        type=int,
        default=19200,
        choices=SUPPORTED_BAUDRATES,
        help="RS-485 baud rate (default: 19200)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        help=f"response timeout in seconds (scan default {DEFAULT_SCAN_TIMEOUT:g}, read/measure default 1.0)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=None,
        help="seconds between polling cycles (default: 2.0 for run; enables loop for measure)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="read once and exit instead of polling continuously",
    )
    parser.add_argument(
        "--skip-backend",
        action="store_true",
        help="skip the backend API reachability check in 'check'",
    )
    parser.add_argument("--address", type=int, default=DEVICE_NAME_ADDRESS)
    parser.add_argument("--count", type=int, default=DEVICE_NAME_COUNT)
    parser.add_argument(
        "--url", help=f"backend base URL (default: {API_BASE})"
    )
    parser.add_argument(
        "--password",
        "-p",
        help="backend API password key (sent in Authorization: Bearer header)",
    )
    parser.add_argument(
        "--counter-code",
        "--counter-id",
        dest="counter_code",
        help="simulate only this counter (default: three random simulated counters)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    pymodbus_log = logging.getLogger("pymodbus")
    if args.verbose:
        if not pymodbus_log.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            pymodbus_log.addHandler(handler)
        pymodbus_log.propagate = False
        pymodbus_log.setLevel(logging.DEBUG)
    else:
        pymodbus_log.setLevel(logging.CRITICAL)

    if args.command == "run":
        return _run(args)
    if args.command == "check":
        return _check(args)
    if args.command == "health":
        return _health(args)
    if args.command == "read":
        return _read(args)
    if args.command == "measure":
        return _measure(args)
    if args.command == "scan":
        return _scan(args)
    return _simulate(args)


if __name__ == "__main__":
    raise SystemExit(main())
