"""Admission of complete ordered Windows SDL observer output."""

import json

from batocera_gow.runtime.diagnostics.system.contracts import MAX_STREAM_BYTES
from batocera_gow.runtime.emulators.media.catalog import object_record

from .contracts import SDL_REVISION, TRANSITIONS


def observed_integer(value: object, expected: int | None = None) -> int:
    """Require a nonnegative integer and an optional exact expected value."""
    if type(value) is not int or not isinstance(value, int) or value < 0:
        message = "Windows SDL integer observation missing"
        raise ValueError(message)
    if expected is not None and value != expected:
        message = "Windows SDL numeric observation differs"
        raise ValueError(message)
    return value


def validate_output(  # noqa: C901, PLR0912, PLR0915 - keep ordered raw/mapped predicates in one admission.
    payload: bytes, *, returncode: int, virtual: bool
) -> list[dict[str, object]]:
    """Require complete Windows protocol, actual exit and ordered consumer samples."""
    if not payload or len(payload) > MAX_STREAM_BYTES or not payload.endswith(b"\n"):
        message = "Windows SDL output is missing, oversized or incomplete"
        raise ValueError(message)
    records: list[dict[str, object]] = []
    try:
        for line in payload.splitlines():
            record = object_record(json.loads(line))
            if type(record.get("schema")) is not int or record.get("schema") != 1:
                message = "Windows SDL protocol schema differs"
                raise ValueError(message)
            records.append(record)
    except (UnicodeError, TypeError) as error:
        message = "Malformed Windows SDL protocol"
        raise ValueError(message) from error
    expected = (
        ["runtime", "device", "state", "state", "state", "summary", "self_test"]
        if virtual
        else ["runtime", "summary"]
    )
    if [record.get("event") for record in records] != expected:
        message = "Windows SDL records missing, unexpected or out of order"
        raise ValueError(message)
    if type(returncode) is not int or returncode != (0 if virtual else 2):
        message = "Windows SDL process did not reach its intentional exit"
        raise ValueError(message)
    runtime = records[0]
    hints = object_record(runtime.get("backend_hints"))
    version = object_record(runtime.get("sdl_version"))
    if (
        runtime.get("platform") != "Windows"
        or runtime.get("mode") != ("self_test" if virtual else "observe")
        or runtime.get("source_revision") != SDL_REVISION
        or version != {"major": 2, "minor": 32, "patch": 2}
        or any(type(value) is not int for value in version.values())
        or runtime.get("windows_message_pump") != "PeekMessage-DispatchMessage"
        or hints.get("SDL_DIRECTINPUT_ENABLED") != "0"
        or "SDL_JOYSTICK_DIRECTINPUT" in hints
        or "SDL_JOYSTICK_THREAD" not in hints
        or object_record(runtime.get("compiled_backends")).get("VIRTUAL") is not True
    ):
        message = "Windows pinned SDL runtime/build/hint identity differs"
        raise ValueError(message)
    observed_integer(runtime.get("duration_ms"), 15000 if virtual else 50)
    observed_integer(runtime.get("sample_interval_ms"), 10)
    summary = records[-2] if virtual else records[-1]
    observed_integer(summary.get("devices_seen"), 1 if virtual else 0)
    observed_integer(summary.get("recognized_devices_seen"), 1 if virtual else 0)
    for field in TRANSITIONS:
        observed_integer(summary.get(field), 2 if virtual else 0)
    for field in ("windows_messages", "rawinput_messages"):
        observed_integer(summary.get(field))
    if not virtual:
        return records
    device = records[1]
    instance = observed_integer(device.get("instance_id"))
    if (
        device.get("recognized") is not True
        or device.get("action") != "added"
        or device.get("open_error") is not None
        or not isinstance(device.get("mapping"), str)
        or not device["mapping"]
    ):
        message = "Windows SDL did not open exactly one mapped virtual controller"
        raise ValueError(message)
    for field, size in (
        ("raw_button_count", 21),
        ("raw_axis_count", 6),
        ("raw_hat_count", 0),
    ):
        observed_integer(device.get(field), size)
    for state, button, axis in zip(records[2:5], (0, 1, 0), (0, 16384, 0), strict=True):
        observed_integer(state.get("instance_id"), instance)
        for field, expected_value, size in (
            ("buttons", button, 21),
            ("raw_buttons", button, 21),
            ("axes", axis, 6),
            ("raw_axes", axis, 6),
        ):
            values = state.get(field)
            if not isinstance(values, list) or len(values) != size:
                message = "Windows SDL raw/mapped state dimensions differ"
                raise ValueError(message)
            if any(type(value) is not int for value in values) or values != [
                expected_value,
                *([0] * (size - 1)),
            ]:
                message = "Windows SDL ordered neutral/press/release sample differs"
                raise ValueError(message)
        if state.get("raw_hats") != []:
            message = "Windows SDL virtual controller unexpectedly has hats"
            raise ValueError(message)
    final = records[-1]
    observed_integer(final.get("instance_id"), instance)
    if (
        final.get("passed") is not True
        or final.get("scope") != "executable_sdl_sampling_only"
    ):
        message = "Windows SDL self-test did not complete successfully"
        raise ValueError(message)
    return records
