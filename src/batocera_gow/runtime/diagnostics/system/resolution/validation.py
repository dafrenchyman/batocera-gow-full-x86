"""Validate native recipe completion and authenticated legacy X11 modelines."""

import re
from dataclasses import asdict
from decimal import Decimal
from fractions import Fraction

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.selection import ImageSelection

from .evidence import (
    LEGACY_QUERY_ACTIONS,
    NATIVE_STEPS,
    command_text,
    legacy_randr_args,
    require_resolution,
)
from .native_validation import validate_resolution_operation

_FIXED_X11_MIN = Fraction(239, 4)
_FIXED_X11_MAX = Fraction(241, 4)
_RANDR_MODE = re.compile(
    r"\s*\S+\s+\(0x[0-9a-fA-F]+\)\s+([0-9]{1,4}\.[0-9]{3})MHz\s+(.*)"
)
_RANDR_TIMING = (
    r"\s+{}:\s+{}\s+([0-9]{{1,6}})"
    r"\s+start\s+[0-9]+\s+end\s+[0-9]+\s+total\s+([0-9]{{1,6}})\b.*"
)


def _legacy_command(command: dict[str, object], argv: list[str]) -> str:
    """Require a complete read-only query before using its original stdout."""
    require_resolution(
        command.get("argv") == argv
        and command.get("status") == "completed"
        and type(command.get("returncode")) is int
        and command.get("returncode") == 0,
        "Original legacy query command differs or failed",
    )
    for channel in ("stdout", "stderr"):
        stream = object_record(command.get(channel))
        require_resolution(
            stream.get("eof") is True
            and stream.get("overflow") is False
            and stream.get("read_failed") is False
            and stream.get("truncated") is not True
            and stream.get("omitted_bytes", 0) == 0,
            "Original legacy query output incomplete",
        )
    return command_text(command)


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
    require_resolution(
        (width, height) == (producer.width, producer.height)
        and htotal >= width > 0
        and vtotal >= height > 0
        and not {"Interlace", "DoubleScan"}.intersection(mode[2].split()),
        "Fixed Xwayland modeline geometry or scan flags differ",
    )
    rate = Fraction(int(Decimal(mode[1]) * 1_000_000), htotal * vtotal)
    require_resolution(
        _FIXED_X11_MIN <= rate <= _FIXED_X11_MAX,
        "Fixed Xwayland modeline refresh is outside 59.75\u201360.25 Hz",
    )
    return rate


def _validate_legacy(observed: dict[str, object], producer: ProducerMode) -> None:
    x11 = object_record(observed.get("x11"))
    screen, root = x11.get("screen"), x11.get("root")
    expected = [producer.width, producer.height]
    require_resolution(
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
        _legacy_command(object_record(raw[-1]), legacy_randr_args(screen)), producer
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
        require_resolution(
            x11.get(field) == original == value,
            "Original legacy stock query differs from the active modeline",
        )


def validate_resolution_contract(
    *, observed: dict[str, object], producer: ProducerMode, selection: ImageSelection
) -> None:
    """Admit this recipe's actual output proof independently of nominal settings."""
    require_resolution(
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
    require_resolution(
        observed.get("protocol") == "native-wayland"
        and observed.get("producer_before") == observed.get("producer_after")
        and bool(observed.get("producer_before")),
        "Immutable native producer changed or absent",
    )
    rows = observed.get("operations")
    require_resolution(isinstance(rows, list), "Resolution operations absent")
    operations = (
        [object_record(item) for item in rows] if isinstance(rows, list) else []
    )
    require_resolution(
        [item.get("name") for item in operations] == list(NATIVE_STEPS),
        "Required resolution operations were not reached",
    )
    for operation in operations:
        validate_resolution_operation(
            name=str(operation["name"]), observed=operation, producer=producer
        )
