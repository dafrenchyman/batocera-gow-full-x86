"""Fixed resolution recipe operands and effect-free original-output admission."""

import base64
import math
import time
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.media.catalog import object_record

ADAPTER_REFUSAL = 2
LEGACY_QUERY_ACTIONS = ("currentMode", "currentResolution", "refreshRate")
NATIVE_QUERY_ACTIONS = (*LEGACY_QUERY_ACTIONS, "listModes")
CAP_LOG_BYTES = 65536
CAP_LOG = Path("/userdata/system/logs/display.log")
CAP_COMMAND_COUNT = 3
MAX_RECEIPTS = 64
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


def require_resolution(condition: object, message: str) -> None:
    """Reject contradictory or incomplete original resolution evidence."""
    if not condition:
        raise ValueError(message)


def remaining_seconds(deadline: float) -> float:
    """Borrow only the caller's original monotonic observation budget."""
    if not math.isfinite(deadline) or deadline <= time.monotonic():
        message = "Original resolution observation deadline expired"
        raise TimeoutError(message)
    return deadline - time.monotonic()


def command_text(command: dict[str, object]) -> str:
    """Decode the original bounded stdout retained by a resolution child."""
    stream = object_record(command.get("stdout"))
    encoded = stream.get("bytes_base64")
    require_resolution(
        isinstance(encoded, str), "Original resolution command output absent"
    )
    return base64.b64decode(str(encoded), validate=True).decode("utf-8").strip()


def output_state(
    value: object, mode: ProducerMode
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Admit the unique enabled real output against immutable producer pixels."""
    require_resolution(isinstance(value, list), "Raw backend output array absent")
    outputs = [object_record(item) for item in value] if isinstance(value, list) else []
    enabled = [item for item in outputs if item.get("enabled") is True]
    require_resolution(
        len(enabled) == 1, "Actual output is not a unique enabled session output"
    )
    output = enabled[0]
    modes = output.get("modes")
    require_resolution(isinstance(modes, list), "Actual mode array absent")
    currents = (
        [
            object_record(item)
            for item in modes
            if object_record(item).get("current") is True
        ]
        if isinstance(modes, list)
        else []
    )
    require_resolution(len(currents) == 1, "Actual current mode is ambiguous")
    current = currents[0]
    require_resolution(
        type(current.get("width")) is int
        and type(current.get("height")) is int
        and (current["width"], current["height"]) == (mode.width, mode.height),
        "Actual output dimensions differ from immutable producer",
    )
    refresh = current.get("refresh")
    require_resolution(
        type(refresh) in (int, float)
        and Decimal(str(refresh)).is_finite()
        and Decimal(str(refresh)) in (Decimal(0), Decimal(mode.refresh)),
        "Actual raw output refresh differs from producer nominal contract",
    )
    return outputs, output


def mutation_receipts(receipts: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    """Select receipts that actually forwarded a backend output operation."""
    return [item for item in receipts if item.get("forwarded")]


def legacy_randr_args(screen: int) -> list[str]:
    """Name the authenticated screen's fixed read-only modeline query."""
    return ["/usr/bin/xrandr", "--screen", str(screen), "--current", "--verbose"]
