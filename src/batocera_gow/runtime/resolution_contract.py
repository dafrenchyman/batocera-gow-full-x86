"""Actual output and stock preparation observations for existing mode recipes.

Only explicit integration callers invoke these controls. Native observations
retain raw refresh zero separately from nominal command metadata. Legacy uses
its authenticated X11 connection, never wlr-randr. No result measures cadence,
FPS, gameplay speed or client video delivery.
"""

import argparse
import asyncio
import base64
import importlib
import json
import math
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Protocol, cast

from .emulator_lifecycle import PrivateOutput
from .media_catalog import object_record
from .native_diagnostics import Desktop
from .resolution_adapter import ProducerMode, load_producer_mode
from .resources import RUNTIME_ROOT, publish_json
from .selection import ImageSelection
from .session_process import (
    ProcessSupervisor,
    launch_process,
    unreaped_child_identity,
)
from .system_support import failure, file_record

ADAPTER_REFUSAL = 2
LEGACY_QUERY_ACTIONS = ("currentMode", "currentResolution", "refreshRate")
_FIXED_X11_MIN = Fraction(239, 4)
_FIXED_X11_MAX = Fraction(241, 4)
_RANDR_MODE = re.compile(
    r"\s*\S+\s+\(0x[0-9a-fA-F]+\)\s+([0-9]{1,4}\.[0-9]{3})MHz\s+(.*)"
)
_RANDR_TIMING = (
    r"\s+{}:\s+{}\s+([0-9]{{1,6}})"
    r"\s+start\s+[0-9]+\s+end\s+[0-9]+\s+total\s+([0-9]{{1,6}})\b.*"
)
NATIVE_QUERY_ACTIONS = (*LEGACY_QUERY_ACTIONS, "listModes")
CAP_LOG_BYTES = 65536
CAP_LOG = Path("/userdata/system/logs/display.log")
CAP_COMMAND_COUNT = 3
MAX_RECEIPTS = 64
MAX_RECEIPT_BYTES = 1024 * 1024
NATIVE_STEPS = (
    "query",
    "current",
    "auto",
    "wrong-dimensions",
    "wrong-rate",
    "absent-output-auto",
    "default-cap",
    "unfittable-cap",
    "prepare-default",
    "prepare-current",
    "prepare-maximum",
    "prepare-set-restore",
)


def _require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _remaining(deadline: float) -> float:
    if not math.isfinite(deadline) or deadline <= time.monotonic():
        message = "Original resolution observation deadline expired"
        raise TimeoutError(message)
    return deadline - time.monotonic()


def _text(command: dict[str, object]) -> str:
    stream = object_record(command.get("stdout"))
    encoded = stream.get("bytes_base64")
    _require(isinstance(encoded, str), "Original resolution command output absent")
    return base64.b64decode(str(encoded), validate=True).decode("utf-8").strip()


def _outputs(
    value: object, mode: ProducerMode
) -> tuple[list[dict[str, object]], dict[str, object]]:
    _require(isinstance(value, list), "Raw backend output array absent")
    outputs = [object_record(item) for item in value] if isinstance(value, list) else []
    enabled = [item for item in outputs if item.get("enabled") is True]
    _require(len(enabled) == 1, "Actual output is not a unique enabled session output")
    output = enabled[0]
    modes = output.get("modes")
    _require(isinstance(modes, list), "Actual mode array absent")
    currents = (
        [
            object_record(item)
            for item in modes
            if object_record(item).get("current") is True
        ]
        if isinstance(modes, list)
        else []
    )
    _require(len(currents) == 1, "Actual current mode is ambiguous")
    current = currents[0]
    _require(
        type(current.get("width")) is int
        and type(current.get("height")) is int
        and (current["width"], current["height"]) == (mode.width, mode.height),
        "Actual output dimensions differ from immutable producer",
    )
    refresh = current.get("refresh")
    _require(
        type(refresh) in (int, float)
        and Decimal(str(refresh)).is_finite()
        and Decimal(str(refresh)) in (Decimal(0), Decimal(mode.refresh)),
        "Actual raw output refresh differs from producer nominal contract",
    )
    return outputs, output


def _receipt_records(directory: Path) -> list[dict[str, object]]:
    paths = sorted(directory.glob("outcome-*.json"))
    _require(len(paths) <= MAX_RECEIPTS, "Resolution operation receipt bound exceeded")
    observed: list[dict[str, object]] = []
    for path in paths:
        info = path.lstat()
        _require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077
            and info.st_size <= MAX_RECEIPT_BYTES,
            "Unsafe resolution operation receipt",
        )
        receipt = object_record(json.loads(path.read_bytes()))
        observed.append({"filename": path.name, **receipt})
    return observed


def _query_answers(commands: Sequence[dict[str, object]]) -> dict[str, str]:
    expected = [
        ["/usr/bin/batocera-resolution", action] for action in NATIVE_QUERY_ACTIONS
    ] + [["/usr/bin/python3", str(RUNTIME_ROOT / "resolution_adapter.py"), "--json"]]
    _require(
        len(commands) == len(expected), "Original native query command count differs"
    )
    answers: dict[str, str] = {}
    for name, argv, command in zip(
        (*NATIVE_QUERY_ACTIONS, "adapter_json"), expected, commands, strict=True
    ):
        _require(
            command.get("argv") == argv and command.get("returncode") == 0,
            "Original native query command operands differ",
        )
        answers[name] = _text(command)
    return answers


def _validate_unfittable_cap(
    observed: dict[str, object],
    commands: Sequence[dict[str, object]],
    receipts: Sequence[dict[str, object]],
    before: list[dict[str, object]],
    producer: ProducerMode,
) -> None:
    _require(
        len(commands) == CAP_COMMAND_COUNT
        and [item.get("argv") for item in commands]
        == [
            ["/usr/bin/batocera-resolution", "currentMode"],
            ["/usr/bin/batocera-resolution", "listModes"],
            ["/usr/bin/batocera-resolution", "minTomaxResolution", "1x1"],
        ]
        and [item.get("returncode") for item in commands] == [0, 0, 1]
        and not _mutations(receipts),
        "Unfittable cap command/refusal operands differ",
    )
    token = f"{producer.width}x{producer.height}.{producer.refresh * 1000}"
    _require(_text(commands[0]) == token, "Unfittable cap current query differs")
    concrete = [
        line.split(":", 1)[0]
        for line in _text(commands[1]).splitlines()
        if not line.startswith("max-")
    ]
    _require(
        concrete == [token] and producer.width * producer.height > 1,
        "Unfittable cap independent complete mode inventory differs",
    )
    for receipt in receipts:
        calls = receipt.get("backend_calls")
        _require(
            receipt.get("returncode") == 0
            and receipt.get("stage") == "query"
            and receipt.get("before") == before
            and receipt.get("requested") in ([], ["--json"])
            and isinstance(calls, list)
            and all(
                object_record(call).get("returncode") == 0
                and object_record(call).get("args") in ([], ["--json"])
                for call in calls
            ),
            "Unfittable cap masked an adapter/backend query failure",
        )
    trace = object_record(observed.get("cap_log"))
    _require(
        trace.get("truncated") is False
        and type(trace.get("offset")) is int
        and type(trace.get("end")) is int
        and isinstance(trace["end"], int)
        and isinstance(trace["offset"], int)
        and trace["end"] >= trace["offset"],
        "Unfittable cap original refusal trace incomplete",
    )
    payload = base64.b64decode(str(trace.get("bytes_base64")), validate=True)
    _require(
        len(payload) <= CAP_LOG_BYTES
        and isinstance(trace["end"], int)
        and isinstance(trace["offset"], int)
        and trace["end"] - trace["offset"] == len(payload)
        and payload.splitlines()[-1:]
        == [b"f_minTomaxResolution: No suitable resolution found within max pixels 1."]
        and _text(commands[-1]) == ""
        and object_record(commands[-1].get("stderr")).get("bytes_base64") == "",
        "Intended unfittable cap refusal absent",
    )


class _Commands:
    """Borrow one original phase deadline and own only these bounded children."""

    def __init__(self, environment: Mapping[str, str], deadline: float) -> None:
        self.environment: dict[str, str] = dict(environment)
        self.deadline: float = deadline
        self.owner: ProcessSupervisor = ProcessSupervisor(
            process_factory=launch_process,
            monotonic=time.monotonic,
            sleep=time.sleep,
        )
        self.observed: list[dict[str, object]] = []

    def run(self, argv: Sequence[str]) -> dict[str, object]:
        remaining = _remaining(self.deadline)
        stdout, writer = PrivateOutput.open_pipe()
        stderr, error_writer = PrivateOutput.open_pipe()
        observation: dict[str, object] = {
            "argv": list(argv),
            "status": "entered",
            "deadline": self.deadline,
            "started_monotonic": time.monotonic(),
            "remaining_seconds": remaining,
        }
        self.observed.append(observation)
        child: subprocess.Popen[bytes] | None = None
        original: BaseException | None = None
        try:
            try:
                child = self.owner.spawn(
                    command=argv,
                    env=self.environment,
                    stdout=writer,
                    stderr=error_writer,
                )
            finally:
                os.close(writer)
                os.close(error_writer)
            parent, start = unreaped_child_identity(child)
            observation.update(pid=child.pid, parent=parent, start=start)
            observation["returncode"] = child.wait(
                timeout=min(8, _remaining(self.deadline))
            )
            for sink in (stdout, stderr):
                complete = sink.read_complete(timeout=min(1, _remaining(self.deadline)))
                _require(
                    complete is not None,
                    "Resolution child did not reach complete bounded EOF",
                )
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            original = error
            observation.update(status="failed", original_failure=failure(error))
            # The writer must stop before receipt admission or reader closure.
            # Cleanup borrows the original remaining budget, never a fresh grace.
            try:
                self.owner.close(grace=min(3, max(0, self.deadline - time.monotonic())))
                observation["settled"] = True
                observation["returncode"] = (
                    child.returncode if child is not None else None
                )
            except (OSError, RuntimeError, ExceptionGroup) as cleanup_error:
                observation["settlement_failure"] = failure(cleanup_error)
                error.add_note(
                    "Resolution owned settlement also failed: " + str(cleanup_error)
                )
            for sink in (stdout, stderr):
                remaining = self.deadline - time.monotonic()
                if remaining > 0:
                    sink.read_complete(timeout=min(1, remaining))
            raise
        else:
            observation["status"] = "completed"
            return observation
        finally:
            for name, sink in (("stdout", stdout), ("stderr", stderr)):
                payload, state = sink.snapshot_original()
                observation[name] = {
                    **state,
                    "bytes_base64": base64.b64encode(payload).decode("ascii"),
                }
                try:
                    sink.close()
                except (OSError, RuntimeError) as close_error:
                    observation[name + "_close_failure"] = failure(close_error)
                    if original is None:
                        raise
                    original.add_note(
                        "Resolution output closure also failed: " + str(close_error)
                    )

    def raw(self, mode: ProducerMode) -> list[dict[str, object]]:
        command = self.run(("/usr/bin/wlr-randr", "--json"))
        _require(command["returncode"] == 0, "Independent real backend query failed")
        outputs, _ = _outputs(json.loads(_text(command)), mode)
        return outputs

    def close(self) -> None:
        self.owner.close()


def _mutations(receipts: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    return [item for item in receipts if item.get("forwarded")]


def _collect_unfittable_cap(commands: _Commands) -> dict[str, object]:
    for action in ("currentMode", "listModes"):
        commands.run(("/usr/bin/batocera-resolution", action))
    descriptor = os.open(CAP_LOG, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        initial = os.fstat(stream.fileno())
        _require(stat.S_ISREG(initial.st_mode), "Unsafe cap refusal trace")
        stream.seek(initial.st_size)
        commands.run(("/usr/bin/batocera-resolution", "minTomaxResolution", "1x1"))
        final = CAP_LOG.lstat()
        _require(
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
        _require(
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


def validate_resolution_operation(  # noqa: C901, PLR0912, PLR0915 - finite native operation contracts distinguish no-op, setter, refused setter and restore evidence.
    *, name: str, observed: dict[str, object], producer: ProducerMode
) -> None:
    """Reject missing or contradictory real state, receipts and preparation proof."""
    before, output = _outputs(observed.get("before"), producer)
    after, _ = _outputs(observed.get("after"), producer)
    _require(before == after, "Resolution operation changed actual output")
    raw_receipts = observed.get("receipts")
    _require(
        not observed.get("original_failure") and not observed.get("receipt_failure"),
        "Resolution operation retains an original or receipt failure",
    )
    _require(
        isinstance(raw_receipts, list) and bool(raw_receipts),
        "Actual adapter receipts absent",
    )
    receipts = (
        [object_record(item) for item in raw_receipts]
        if isinstance(raw_receipts, list)
        else []
    )
    for receipt in receipts:
        _require(
            receipt.get("producer") == asdict(producer),
            "Resolution receipt producer differs",
        )
        calls = receipt.get("backend_calls")
        _require(
            isinstance(calls, list) and bool(calls),
            "Actual backend operation facts absent",
        )
    mutations = _mutations(receipts)
    commands = observed.get("commands")
    _require(
        isinstance(commands, list) and bool(commands),
        "Stock resolution command facts absent",
    )
    selected = (
        [object_record(item) for item in commands] if isinstance(commands, list) else []
    )
    for command in selected:
        _require(
            command.get("status") == "completed"
            and type(command.get("returncode")) is int,
            "Resolution command completion absent",
        )
        for channel in ("stdout", "stderr"):
            stream = object_record(command.get(channel))
            _require(
                stream.get("eof") is True
                and stream.get("overflow") is False
                and stream.get("read_failed") is False
                and stream.get("truncated") is not True
                and stream.get("omitted_bytes", 0) == 0,
                "Resolution command original output incomplete",
            )
    if name in ("wrong-dimensions", "wrong-rate"):
        _require(
            selected[-1].get("returncode") == ADAPTER_REFUSAL and not mutations,
            "Unsupported mode did not refuse before mutation",
        )
        _require(
            any(
                item.get("stage") == "validate"
                and item.get("returncode") == ADAPTER_REFUSAL
                and "Unsupported fixed-session" in str(item.get("error"))
                for item in receipts
            ),
            "Intended resolution validation refusal absent",
        )
        return
    if name == "absent-output-auto":
        _require(
            selected[-1].get("returncode") == 0 and not mutations,
            "Absent-output AUTO masking control differs",
        )
        _require(
            any(
                item.get("returncode") == ADAPTER_REFUSAL
                and item.get("stage") == "validate"
                and "Unknown or inactive output" in str(item.get("error"))
                for item in receipts
            ),
            "AUTO exit zero hid its missing independent failure",
        )
        return
    if name == "unfittable-cap":
        _validate_unfittable_cap(
            observed=observed,
            commands=selected,
            receipts=receipts,
            before=before,
            producer=producer,
        )
        return
    _require(
        all(command.get("returncode") == 0 for command in selected),
        "Actual stock resolution command failed",
    )
    _require(
        all(item.get("returncode") == 0 for item in receipts),
        "Stock status masked an adapter/backend failure",
    )
    for mutation in mutations:
        _require(
            mutation.get("stage") == "verified"
            and mutation.get("verified") is True
            and mutation.get("before") == before
            and mutation.get("after") == after,
            "Actual setter/readback receipt incomplete",
        )
        forwarded = mutation.get("forwarded")
        if not isinstance(forwarded, list):
            message = "Actual forwarded backend arguments absent"
            raise ValueError(message)  # noqa: TRY004 - malformed external receipt fields are validation failures.
        raw_modes = output.get("modes")
        currents = (
            [
                object_record(item)
                for item in raw_modes
                if object_record(item).get("current") is True
            ]
            if isinstance(raw_modes, list)
            else []
        )
        if currents and currents[0].get("refresh") == 0:
            _require(
                not any("@" in str(value) for value in forwarded),
                "Nominal rate was forwarded as an invented native mode",
            )
    if name in ("query", "default-cap", "prepare-default", "prepare-current"):
        _require(not mutations, "Legitimate no-op was forced to mutate")
    elif name in ("current", "auto"):
        _require(bool(mutations), "Actual current/AUTO selection was not observed")
    if name == "query":
        expected_token = f"{producer.width}x{producer.height}.{producer.refresh * 1000}"
        answers = _query_answers(selected)
        _require(
            observed.get("answers") == answers,
            "Derived native query answers differ from original command output",
        )
        _require(
            answers.get("currentMode") == expected_token
            and answers.get("currentResolution")
            == f"{producer.width}x{producer.height}",
            "Stock mode/resolution query differs from producer",
        )
        try:
            rate = Decimal(str(answers.get("refreshRate")))
        except InvalidOperation as error:
            message = "Stock refresh query is not numeric"
            raise ValueError(message) from error
        _require(rate == producer.refresh, "Stock nominal query differs from producer")
        entries = str(answers.get("listModes", "")).splitlines()
        concrete = [
            entry.split(":", 1)[0] for entry in entries if not entry.startswith("max-")
        ]
        _require(concrete == [expected_token], "Stock list advertised substitute modes")
        adapted, adapted_output = _outputs(
            json.loads(str(answers.get("adapter_json"))), producer
        )
        _require(
            len(adapted) == len(before), "Adapter JSON changed real output inventory"
        )
        raw_modes = output.get("modes")
        adapted_modes = adapted_output.get("modes")
        _require(
            isinstance(raw_modes, list) and isinstance(adapted_modes, list),
            "Adapter JSON mode inventory absent",
        )
        expected_modes = (
            [
                {**object_record(item), "refresh": producer.refresh}
                if object_record(item).get("current") is True
                and object_record(item).get("refresh") == 0
                else object_record(item)
                for item in raw_modes
            ]
            if isinstance(raw_modes, list)
            else []
        )
        _require(
            adapted_modes == expected_modes
            and {key: value for key, value in adapted_output.items() if key != "modes"}
            == {key: value for key, value in output.items() if key != "modes"},
            "Adapter JSON substituted native metadata",
        )
    if name.startswith("prepare-"):
        prepared = object_record(observed.get("preparation"))
        _require(
            prepared.get("yielded") is True
            and prepared.get("original_token") == prepared.get("final_token")
            and prepared.get("yielded_raw") == before
            and prepared.get("final_raw") == after
            and prepared.get("yielded_pixels")
            == {"width": producer.width, "height": producer.height},
            "Actual yielded/final stock preparation evidence differs",
        )
        at_yield = prepared.get("receipts_at_yield")
        if not isinstance(at_yield, list):
            message = "Yielded receipt boundary absent"
            raise ValueError(message)
        earlier = [item for item in mutations if item.get("filename") in at_yield]
        later = [item for item in mutations if item.get("filename") not in at_yield]
        if name == "prepare-maximum":
            _require(bool(later), "Reached maximum-target restore was not observed")
        elif name == "prepare-set-restore":
            _require(
                bool(earlier) and bool(later),
                "Actual stock set/yield/restore branches absent",
            )


def _legacy_command(command: dict[str, object], argv: list[str]) -> str:
    """Require a complete read-only query before using its original stdout."""
    _require(
        command.get("argv") == argv
        and command.get("status") == "completed"
        and type(command.get("returncode")) is int
        and command.get("returncode") == 0,
        "Original legacy query command differs or failed",
    )
    for channel in ("stdout", "stderr"):
        stream = object_record(command.get(channel))
        _require(
            stream.get("eof") is True
            and stream.get("overflow") is False
            and stream.get("read_failed") is False
            and stream.get("truncated") is not True
            and stream.get("omitted_bytes", 0) == 0,
            "Original legacy query output incomplete",
        )
    return _text(command)


def _fixed_x11_rate(raw: str, producer: ProducerMode) -> Fraction:
    """Compute the progressive mode rate from clock and totals, not printed Hz."""
    lines = raw.splitlines()
    active = [i for i, line in enumerate(lines) if "*current" in line.split()]
    if len(active) != 1 or active[0] + 2 >= len(lines):
        message = "Fixed Xwayland modeline is missing or ambiguous"
        raise ValueError(message)
    index = active[0]
    mode = _RANDR_MODE.fullmatch(lines[index])
    horizontal = re.fullmatch(_RANDR_TIMING.format("h", "width"), lines[index + 1])
    vertical = re.fullmatch(_RANDR_TIMING.format("v", "height"), lines[index + 2])
    if mode is None or horizontal is None or vertical is None:
        message = "Malformed fixed Xwayland modeline"
        raise ValueError(message)
    width, htotal = map(int, horizontal.groups())
    height, vtotal = map(int, vertical.groups())
    _require(
        (width, height) == (producer.width, producer.height)
        and htotal >= width > 0
        and vtotal >= height > 0
        and not {"Interlace", "DoubleScan"}.intersection(mode[2].split()),
        "Fixed Xwayland modeline geometry or scan flags differ",
    )
    rate = Fraction(int(Decimal(mode[1]) * 1_000_000), htotal * vtotal)
    _require(
        _FIXED_X11_MIN <= rate <= _FIXED_X11_MAX,
        "Fixed Xwayland modeline refresh is outside 59.75\u201360.25 Hz",
    )
    return rate


def _legacy_randr_args(screen: int) -> list[str]:
    return ["/usr/bin/xrandr", "--screen", str(screen), "--current", "--verbose"]


def _validate_legacy(observed: dict[str, object], producer: ProducerMode) -> None:
    x11 = object_record(observed.get("x11"))
    screen, root = x11.get("screen"), x11.get("root")
    expected = [producer.width, producer.height]
    _require(
        observed.get("protocol") == "authenticated-x11"
        and x11.get("authenticated") is True
        and x11.get("before") == expected
        and x11.get("after") == expected
        and type(root) is int
        and root > 0,
        "Authenticated legacy producer/output geometry differs",
    )
    raw = x11.get("commands")
    if type(screen) is not int or screen < 0 or not isinstance(raw, list):
        message = "Original legacy display query evidence absent"
        raise ValueError(message)
    if len(raw) != len(LEGACY_QUERY_ACTIONS) + 1:
        message = "Original legacy modeline and stock queries are required"
        raise ValueError(message)
    rate = _fixed_x11_rate(
        _legacy_command(object_record(raw[-1]), _legacy_randr_args(screen)), producer
    )
    # Match stock xrandr's double and %.2f rendering of this progressive mode.
    stock_rate = f"{float(rate):.2f}"
    size = f"{producer.width}x{producer.height}"
    for index, (action, field, value) in enumerate(
        zip(
            LEGACY_QUERY_ACTIONS,
            ("current_token", "stock_resolution", "nominal_refresh"),
            (f"{size}.{stock_rate}", size, stock_rate),
            strict=True,
        )
    ):
        original = _legacy_command(
            object_record(raw[index]), ["/usr/bin/batocera-resolution", action]
        )
        _require(
            x11.get(field) == original == value,
            "Original legacy stock query differs from the active modeline",
        )


def validate_resolution_contract(
    *, observed: dict[str, object], producer: ProducerMode, selection: ImageSelection
) -> None:
    """Admit this recipe's actual output proof independently of nominal settings."""
    _require(
        type(observed.get("schema")) is int
        and observed.get("schema") == 1
        and observed.get("status") == "passed"
        and observed.get("producer") == asdict(producer)
        and observed.get("selection") == selection.record(),
        "Resolution contract origin/completion differs",
    )
    if selection.release == "43.1":
        _validate_legacy(observed, producer)
        return
    _require(
        observed.get("protocol") == "native-wayland"
        and observed.get("producer_before") == observed.get("producer_after")
        and bool(observed.get("producer_before")),
        "Immutable native producer changed or absent",
    )
    rows = observed.get("operations")
    _require(isinstance(rows, list), "Resolution operations absent")
    operations = (
        [object_record(item) for item in rows] if isinstance(rows, list) else []
    )
    _require(
        [item.get("name") for item in operations] == list(NATIVE_STEPS),
        "Required resolution operations were not reached",
    )
    for operation in operations:
        validate_resolution_operation(
            name=str(operation["name"]), observed=operation, producer=producer
        )


def _collect_legacy(commands: _Commands, producer: ProducerMode) -> dict[str, object]:
    desktop = Desktop()
    try:
        before = desktop.dimensions()
        _require(
            before == (producer.width, producer.height),
            "Authenticated X11 geometry differs from producer",
        )
        commands.environment["LC_ALL"] = "C"
        answers: dict[str, str] = {}
        for action in LEGACY_QUERY_ACTIONS:
            command = commands.run(("/usr/bin/batocera-resolution", action))
            _require(command["returncode"] == 0, "Legacy stock output query failed")
            answers[action] = _text(command)
        commands.run(_legacy_randr_args(desktop.screen))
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


def _collect_queries(commands: _Commands) -> dict[str, str]:
    answers = {}
    for action in NATIVE_QUERY_ACTIONS:
        answer = commands.run(("/usr/bin/batocera-resolution", action))
        answers[action] = _text(answer)
    answer = commands.run(
        ("/usr/bin/python3", str(RUNTIME_ROOT / "resolution_adapter.py"), "--json")
    )
    answers["adapter_json"] = _text(answer)
    return answers


def _collect_native(
    commands: _Commands,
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
        _remaining(commands.deadline)
        row: dict[str, object] = {"name": name, "status": "entered"}
        rows.append(row)
        report["active_operation"] = name
        receipts = receipt_root / name
        receipts.mkdir(mode=0o700)
        commands.environment["GOW_RESOLUTION_RECEIPT_DIR"] = str(receipts)
        row["before"] = commands.raw(producer)
        _, output = _outputs(row["before"], producer)
        output_name = output.get("name")
        _require(isinstance(output_name, str), "Actual output name absent")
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
                    row["preparation"] = object_record(json.loads(_text(child)))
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
    commands: _Commands | None = None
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
        _remaining(deadline)
        if selection.release == "44":
            mode_path = os.environ.get("GOW_SESSION_MODE_FILE")
            _require(bool(mode_path), "Immutable producer mode file is required")
            mode_file = Path(str(mode_path))
            producer = load_producer_mode(mode_file)
        else:
            mode_file = None
            producer = ProducerMode.from_environment(os.environ)
        report["producer"] = asdict(producer)
        commands = _Commands(os.environ, deadline)
        report["command_observations"] = commands.observed
        if mode_file is None:
            report["active_operation"] = "authenticated-x11-query"
            report["x11"] = _collect_legacy(commands, producer)
        else:
            report["producer_before"] = file_record(mode_file)
            _collect_native(commands, producer, directory, report)
            report["producer_after"] = file_record(mode_file)
        _remaining(deadline)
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


def _receipt_names(directory: Path) -> list[str]:
    return [path.name for path in directory.glob("outcome-*.json")]


async def _prepare(target: str) -> dict[str, object]:
    # Import actual44 stock lazily; host and legacy never import this API.
    video = importlib.import_module("batocera_launch.devices.video")
    origin = await asyncio.to_thread(Path(str(video.__file__)).resolve, strict=True)
    _require(
        origin.is_relative_to(Path("/usr/lib/python3.14/site-packages")),
        "Resolution preparation is not actual selected stock",
    )
    receipt_dir = Path(os.environ["GOW_RESOLUTION_RECEIPT_DIR"])

    def raw() -> object:
        result = subprocess.run(
            ["/usr/bin/wlr-randr", "--json"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=8,
        )
        return json.loads(result.stdout)

    original = await video.get_current_mode()
    async with video.prepare_resolution(target == "default", target) as resolution:
        if isinstance(resolution, dict):
            pixels: object = {
                "width": resolution.get("width"),
                "height": resolution.get("height"),
            }
        else:
            pixels = {"width": resolution.width, "height": resolution.height}
        observed: dict[str, object] = {
            "original_token": original,
            "target": target,
            "yielded": True,
            "yielded_pixels": pixels,
            "yielded_raw": raw(),
            "receipts_at_yield": await asyncio.to_thread(_receipt_names, receipt_dir),
        }
    observed.update(final_token=await video.get_current_mode(), final_raw=raw())
    return observed


class Arguments(argparse.Namespace):
    """Fixed actual-stock preparation command, never an arbitrary program."""


class _ParsedArguments(Protocol):
    """Attributes populated by the fixed preparation parser."""

    action: str
    target: str


def main() -> int:
    """Enter the installed bounded stock preparation child under the app identity."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare",))
    parser.add_argument("target")
    # argparse populates the protocol fields only on the completed parse.
    parsed = parser.parse_args(namespace=Arguments())
    args = cast("_ParsedArguments", cast("object", parsed))
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    _require(
        os.geteuid() != 0 and selection.release == "44",
        "Actual native44 app context required",
    )
    producer = load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
    allowed = {
        "default",
        "max-1920x1080",
        f"{producer.width}x{producer.height}",
        f"{producer.width}x{producer.height}.{producer.refresh * 1000}",
    }
    _require(args.target in allowed, "Unsupported stock preparation target")
    sys.stdout.write(
        json.dumps(asyncio.run(_prepare(args.target)), sort_keys=True) + "\n"
    )
    return 0
