"""Bounded parent request admission and shared protocol limits."""

import math
import re
import time

MAX_BYTES = 64 * 1024**2
MAX_FILES = 10000
SAMPLE_BYTES = 65536
QUERY_BYTES = 1024 * 1024
MAX_REQUEST_BYTES = 24 * 1024**2
ERROR_MESSAGE_BYTES = 8192
ERROR_CHAIN_LIMIT = 8
MAX_PARENT_CASES = 12
MAX_SCENARIO_SECONDS = 600
PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600
PARENT_PRODUCER_IMAGE = (
    "sha256:2baad5c315a7014abde52a4f0fbac18192254f4ee35df5d3156052131f63a9a5"
)


def record(value: object) -> dict[str, object]:
    """Require a JSON object at the ephemeral request boundary."""
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Object required"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def strings(value: object) -> list[str]:
    """Require explicit string arguments without shell interpretation."""
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        message = "String sequence required"
        raise ValueError(message)
    return [str(item) for item in value]


def candidate_identity(request: dict[str, object]) -> tuple[str, str, str, int]:
    """Reject malformed identity before opening any Docker resource."""
    owner = str(request.get("owner", ""))
    image = str(request.get("image", ""))
    build_id = str(request.get("build_id", ""))
    required = request.get("required_cases")
    if (
        re.fullmatch(r"[a-f0-9]{32}", owner) is None
        or re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None
        or re.fullmatch(r"[a-f0-9]{32}", build_id) is None
        or type(required) is not int
        or not isinstance(required, int)
        or not 1 <= required <= MAX_PARENT_CASES
    ):
        message = "Invalid parent-input identity"
        raise ValueError(message)
    return owner, image, build_id, required


def select_cases(
    request: dict[str, object],
    required: int,
) -> tuple[list[str], str, int | float]:
    """Validate the exact finite scenario selection before acquiring resources."""
    selected = strings(request.get("selected_cases", []))
    if (
        len(selected) != required
        or len(set(selected)) != required
        or any(
            re.fullmatch(r"test_parent_[a-z_]+\[(?:wayland|x11)\]", name) is None
            for name in selected
        )
    ):
        message = "Exact finite parent-input case selection required"
        raise ValueError(message)
    debug = request.get("debug")
    if debug not in ("0", "1"):
        message = "Parent integration debug requires literal 0 or 1"
        raise ValueError(message)
    duration = request.get("scenario_seconds", 600)
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not math.isfinite(duration)
        or not 0 < duration <= MAX_SCENARIO_SECONDS
    ):
        message = "Finite parent scenario duration exceeds its original ceiling"
        raise ValueError(message)
    return selected, str(debug), duration


def recovery_remaining(deadline: float) -> float:
    """Bound each saved-state query by the one original recovery deadline."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        message = "Parent saved-state operation deadline expired"
        raise TimeoutError(message)
    return min(30, remaining)
