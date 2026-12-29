"""Collect actual resolution recipes under one original deadline and publication."""

import base64
import json
import os
import stat
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.observations import failure, file_record
from batocera_gow.runtime.display.producer import ProducerMode, load_producer_mode
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.selection import ImageSelection

from .commands import ResolutionCommands
from .evidence import (
    CAP_LOG,
    CAP_LOG_BYTES,
    LEGACY_QUERY_ACTIONS,
    NATIVE_QUERY_ACTIONS,
    NATIVE_STEPS,
    command_text,
    legacy_randr_args,
    output_state,
    remaining_seconds,
    require_resolution,
)
from .native_validation import validate_resolution_operation
from .validation import validate_resolution_contract

MAX_RECEIPTS = 64
MAX_RECEIPT_BYTES = 1024 * 1024


def _receipt_records(directory: Path) -> list[dict[str, object]]:
    paths = sorted(directory.glob("outcome-*.json"))
    require_resolution(
        len(paths) <= MAX_RECEIPTS, "Resolution operation receipt bound exceeded"
    )
    observed: list[dict[str, object]] = []
    for path in paths:
        info = path.lstat()
        require_resolution(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077
            and info.st_size <= MAX_RECEIPT_BYTES,
            "Unsafe resolution operation receipt",
        )
        receipt = object_record(json.loads(path.read_bytes()))
        observed.append({"filename": path.name, **receipt})
    return observed


def _collect_unfittable_cap(commands: ResolutionCommands) -> dict[str, object]:
    for action in ("currentMode", "listModes"):
        commands.run(("/usr/bin/batocera-resolution", action))
    descriptor = os.open(CAP_LOG, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        initial = os.fstat(stream.fileno())
        require_resolution(stat.S_ISREG(initial.st_mode), "Unsafe cap refusal trace")
        stream.seek(initial.st_size)
        commands.run(("/usr/bin/batocera-resolution", "minTomaxResolution", "1x1"))
        final = CAP_LOG.lstat()
        require_resolution(
            (initial.st_dev, initial.st_ino) == (final.st_dev, final.st_ino)
            and final.st_size >= initial.st_size,
            "Cap refusal trace replaced or shortened",
        )
        payload = stream.read(CAP_LOG_BYTES + 1)
        return {
            "offset": initial.st_size,
            "end": final.st_size,
            "bytes_base64": base64.b64encode(payload[:CAP_LOG_BYTES]).decode("ascii"),
            "truncated": len(payload) > CAP_LOG_BYTES,
        }


def _retain_receipts(
    row: dict[str, object], directory: Path, original: BaseException | None
) -> None:
    try:
        commands = row.get("commands")
        require_resolution(
            isinstance(commands, list)
            and all(
                object_record(item).get("status") == "completed"
                or object_record(item).get("settled") is True
                for item in commands
            ),
            "Resolution receipt writer settlement absent",
        )
        row["receipts"] = _receipt_records(directory)
    except (OSError, ValueError) as receipt_error:
        row["receipt_failure"] = failure(receipt_error)
        if original is None:
            raise
        original.add_note(
            "Resolution receipt admission also failed: " + str(receipt_error)
        )


def _collect_legacy(
    commands: ResolutionCommands, producer: ProducerMode
) -> dict[str, object]:
    desktop = Desktop()
    try:
        before = desktop.dimensions()
        require_resolution(
            before == (producer.width, producer.height),
            "Authenticated X11 geometry differs from producer",
        )
        commands.environment["LC_ALL"] = "C"
        answers: dict[str, str] = {}
        for action in LEGACY_QUERY_ACTIONS:
            command = commands.run(("/usr/bin/batocera-resolution", action))
            require_resolution(
                command["returncode"] == 0, "Legacy stock output query failed"
            )
            answers[action] = command_text(command)
        commands.run(legacy_randr_args(desktop.screen))
        return {
            "authenticated": True,
            "display": os.environ["DISPLAY"],
            "screen": desktop.screen,
            "root": desktop.root,
            "before": list(before),
            "after": list(desktop.dimensions()),
            "stock_resolution": answers["currentResolution"],
            "current_token": answers["currentMode"],
            "nominal_refresh": answers["refreshRate"],
            "commands": commands.observed,
        }
    finally:
        desktop.close()


def _collect_queries(commands: ResolutionCommands) -> dict[str, str]:
    answers = {}
    for action in NATIVE_QUERY_ACTIONS:
        answer = commands.run(("/usr/bin/batocera-resolution", action))
        answers[action] = command_text(answer)
    answer = commands.run(
        ("/usr/bin/python3", str(RUNTIME_ROOT / "resolution_adapter.py"), "--json")
    )
    answers["adapter_json"] = command_text(answer)
    return answers


def _collect_native(
    commands: ResolutionCommands,
    producer: ProducerMode,
    directory: Path,
    report: dict[str, object],
) -> None:
    rows: list[dict[str, object]] = []
    report["operations"] = rows
    # Keep raw adapter receipts eligible for bounded host artifact retention.
    receipt_root = directory / "resolution-receipts"
    receipt_root.mkdir(mode=0o700)
    token = f"{producer.width}x{producer.height}.{producer.refresh * 1000}"
    size = f"{producer.width}x{producer.height}"
    for name in NATIVE_STEPS:
        remaining_seconds(commands.deadline)
        row: dict[str, object] = {"name": name, "status": "entered"}
        rows.append(row)
        report["active_operation"] = name
        receipts = receipt_root / name
        receipts.mkdir(mode=0o700)
        commands.environment["GOW_RESOLUTION_RECEIPT_DIR"] = str(receipts)
        row["before"] = commands.raw(producer)
        _, output = output_state(row["before"], producer)
        output_name = output.get("name")
        require_resolution(isinstance(output_name, str), "Actual output name absent")
        start = len(commands.observed)
        original: BaseException | None = None
        try:
            if name == "query":
                row["answers"] = _collect_queries(commands)
            elif name in ("current", "auto"):
                commands.run(
                    (
                        "/usr/bin/batocera-resolution",
                        "setMode",
                        token if name == "current" else "auto",
                    )
                )
            elif name in ("wrong-dimensions", "wrong-rate"):
                target = (
                    f"{producer.width + 1}x{producer.height}"
                    if name == "wrong-dimensions"
                    else f"{size}@{producer.refresh + 1}Hz"
                )
                commands.run(
                    (
                        sys.executable,
                        str(RUNTIME_ROOT / "resolution_adapter.py"),
                        "--output",
                        str(output_name),
                        "--mode",
                        target,
                    )
                )
            elif name == "absent-output-auto":
                commands.run(
                    (
                        "/usr/bin/batocera-resolution",
                        "--screen",
                        "GOW-absent-output",
                        "setMode",
                        "auto",
                    )
                )
            elif name == "unfittable-cap":
                row["cap_log"] = _collect_unfittable_cap(commands)
            elif name == "default-cap":
                commands.run(("/usr/bin/batocera-resolution", "minTomaxResolution"))
            else:
                target = {
                    "prepare-default": "default",
                    "prepare-current": token,
                    "prepare-maximum": "max-1920x1080",
                    "prepare-set-restore": size,
                }[name]
                child = commands.run(
                    (
                        "/usr/bin/python3",
                        str(RUNTIME_ROOT / "resolution_prepare.py"),
                        "prepare",
                        target,
                    )
                )
                if child["returncode"] == 0:
                    row["preparation"] = object_record(json.loads(command_text(child)))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            original = error
            row["original_failure"] = failure(error)
            raise
        finally:
            row["commands"] = commands.observed[start:]
            _retain_receipts(row, receipts, original)
        row["after"] = commands.raw(producer)
        validate_resolution_operation(name=name, observed=row, producer=producer)
        row["status"] = "passed"
        report["last_completed_operation"] = name


def collect_resolution_contract(  # noqa: C901, PLR0912, PLR0915 - one publication boundary must preserve acquisition, primary failure and owned settlement.
    *, selection: ImageSelection, directory: Path, deadline: float
) -> dict[str, object]:
    """Collect within the caller's already established monotonic stage deadline.

    Native controls invoke real stock commands and unchanged prepare_resolution.
    Their harmless set/restore selects only the already-current fixed pixels.
    Legacy records real authenticated X11 and stock queries without native tools.
    A missing prerequisite or original command failure never becomes a pass.
    """
    commands: ResolutionCommands | None = None
    original: BaseException | None = None
    cleanup_error: BaseException | None = None
    mode_file: Path | None
    report: dict[str, object] = {
        "schema": 1,
        "status": "failed",
        "selection": selection.record(),
        "deadline": deadline,
        "active_operation": "producer-acquisition",
        "protocol": "native-wayland"
        if selection.release == "44"
        else "authenticated-x11",
        "claims": (
            "nominal output/configuration only; no measured cadence/FPS/client delivery"
        ),
        "command_observations": [],
    }
    try:
        remaining_seconds(deadline)
        if selection.release == "44":
            mode_path = os.environ.get("GOW_SESSION_MODE_FILE")
            require_resolution(
                bool(mode_path), "Immutable producer mode file is required"
            )
            mode_file = Path(str(mode_path))
            producer = load_producer_mode(mode_file)
        else:
            mode_file = None
            producer = ProducerMode.from_environment(os.environ)
        report["producer"] = asdict(producer)
        commands = ResolutionCommands(os.environ, deadline)
        report["command_observations"] = commands.observed
        if mode_file is None:
            report["active_operation"] = "authenticated-x11-query"
            report["x11"] = _collect_legacy(commands, producer)
        else:
            report["producer_before"] = file_record(mode_file)
            _collect_native(commands, producer, directory, report)
            report["producer_after"] = file_record(mode_file)
        remaining_seconds(deadline)
        report["status"] = "passed"
        validate_resolution_contract(
            observed=report, producer=producer, selection=selection
        )
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        original = error
        report.update(status="failed", original_failure=failure(error))
        raise
    else:
        return report
    finally:
        if commands is not None:
            try:
                commands.close()
            except (OSError, RuntimeError, ExceptionGroup) as error:
                cleanup_error = error
                report.update(status="failed", cleanup_failure=failure(error))
                if original is not None:
                    original.add_note(
                        "Resolution owned cleanup also failed: " + str(error)
                    )
        try:
            publish_json(directory / "resolution-contract.json", report)
        except (OSError, ValueError, TypeError) as error:
            primary = original if original is not None else cleanup_error
            if primary is None:
                raise
            primary.add_note(
                "Resolution evidence publication also failed: " + str(error)
            )
        if cleanup_error is not None and original is None:
            raise cleanup_error
