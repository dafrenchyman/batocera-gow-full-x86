"""Retained transport phase, timing and numeric identity contracts."""

import os
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.runtime.input.sources import INPUT_DEVICE_MAJOR

MENU = 139


SPACE = 57


EVENT_FIELDS = 3


MAX_PHASE_EVENTS = 16


REMOVAL_NS = 2_000_000_000


CONSUMER_EXIT_NS = 3_000_000_000


CONSUMER_STDERR_BYTES = 65536


KERNEL_ID_FIELDS = 6


CONTEXT_FIELDS = 2


RETAINED_READERS = 3


NATIVE_RETURN = 2


HOLD_SOURCE = 3


REMOVE_SOURCE = 4


HOLD_FINAL = 5


REMOVE_FINAL = 6


COMPLETE = 7


_DEV_T_LIMIT = 1 << 64


FRAME_COLORS = {
    "wayland": [26, 179, 51, 255],
    "x11": [179, 26, 153, 255],
}


RGBA_CHANNELS = 4


RGB_CHANNELS = 3


RGB_TOLERANCE = 3


CHANNEL_MAX = 255


LEGACY_SUBFACTS = {
    "wayland": "not-applicable",
    "labwc_admission": "not-applicable",
    "labwc_removal_log": "not-applicable",
}


FOCUS_STAGES: tuple[tuple[tuple[str, bool, int], ...], ...] = (
    (("wayland", True, 10_000_000_000),),
    (("x11", True, 10_000_000_000), ("wayland", False, 3_000_000_000)),
    (("wayland", True, 5_000_000_000),),
)


def legacy_transport(expected: Mapping[str, object]) -> bool:
    """Identify the supported legacy release and X11 proof shape."""
    return expected.get("release") == "43.1" and expected.get("backend") == "x11"


def transport_roles(expected: Mapping[str, object]) -> tuple[str, str]:
    """Select independent foreground and cover roles for the selected backend."""
    return ("foreground", "cover") if legacy_transport(expected) else ("wayland", "x11")


def integer(value: object) -> int:
    """Require an exact retained integer without coercing booleans or strings."""
    if type(value) is not int:
        message = "Native transport proof requires an exact integer"
        raise NativeError(message)
    return value


def validate_process_identity(value: object) -> None:
    """Require complete numeric proc identity, not matching missing keys."""
    process = record(value)
    if any(
        type(process.get(key)) is not int or integer(process.get(key)) <= 0
        for key in (
            "pid",
            "start",
            "pid_namespace_device",
            "pid_namespace_inode",
            "executable_device",
            "executable_inode",
        )
    ):
        message = "Native transport pinned process identity is incomplete"
        raise NativeError(message)


def validate_input_identity(value: Mapping[str, object]) -> None:
    """Bind a Linux input dev_t to its complete numeric event-node identity."""
    devt = integer(value.get("devt"))
    identity = sequence(value.get("node_identity"))
    if (
        not 0 < devt < _DEV_T_LIMIT
        or os.major(devt) != INPUT_DEVICE_MAJOR
        or len(identity) != EVENT_FIELDS
        or any(type(item) is not int or integer(item) <= 0 for item in identity)
        or identity[2] != devt
    ):
        message = "Native transport event-node identity is incomplete or foreign"
        raise NativeError(message)
