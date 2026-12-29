"""Independent keyboard kernel, metadata and absence observations."""

import fcntl
import os
import re
import stat
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.inspection.publication import (
    KEYBOARD_ERROR,
    root_observation_bytes,
)
from batocera_gow.runtime.input.admission import (
    DiagnosticError,
    object_value,
    require_keyboard_observation,
)
from batocera_gow.runtime.input.sources import device_identity, node_identity

_PROC_START_FIELD = 19


def _keyboard_metadata(value: object, devt: int) -> dict[str, object]:
    metadata = object_value(value)
    path = Path(f"/run/udev/data/c{os.major(devt)}:{os.minor(devt)}")
    require_keyboard_observation(condition=metadata.get("path") == str(path))
    payload, identity = root_observation_bytes(path, 4096)
    require_keyboard_observation(
        condition=metadata.get("identity") == identity
        and metadata.get("bytes") == payload.decode("ascii")
    )
    return metadata


def keyboard_bits(descriptor: int, request: int, size: int) -> list[int]:
    """Read the exact evdev ioctl bitmap without retaining an open descriptor."""
    data = bytearray(size)
    fcntl.ioctl(descriptor, request, data, True)  # noqa: FBT003 - mutable ioctl buffer.
    return [bit for bit in range(size * 8) if data[bit // 8] & (1 << (bit % 8))]


def keyboard_device(
    value: object, *, raw: bool, phase: str, name: str | None = None
) -> dict[str, object]:
    """Admit the observed keyboard node, capabilities and publication."""
    source = object_value(value)
    kernel_name = source.get("sysname")
    require_keyboard_observation(
        condition=isinstance(kernel_name, str)
        and re.fullmatch(r"input[0-9]+", kernel_name) is not None
    )
    if not isinstance(kernel_name, str):
        raise DiagnosticError(KEYBOARD_ERROR)
    event, devt = device_identity(kernel_name)
    node = Path("/dev/input") / event
    info = node.lstat()
    require_keyboard_observation(
        condition=source.get("node") == str(node)
        and type(source.get("devt")) is int
        and source["devt"] == devt
        and stat.S_ISCHR(info.st_mode)
        and info.st_rdev == devt
        and info.st_uid == 0
        and not info.st_mode & 0o002
        and source.get("node_identity") == list(node_identity(info))
    )
    metadata = _keyboard_metadata(source.get("metadata"), devt)
    if raw:
        records = str(metadata["bytes"]).splitlines()
        require_keyboard_observation(
            condition="E:LIBINPUT_IGNORE_DEVICE=1" in records
            and "E:ID_SEAT=" + str(name) in records
        )
    descriptor = os.open(
        node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        require_keyboard_observation(
            condition=node_identity(os.fstat(descriptor)) == node_identity(info)
        )
        data = bytearray(256)
        fcntl.ioctl(descriptor, 0x81004506, data, True)  # noqa: FBT003
        actual_name = data.split(b"\0", 1)[0].decode("utf-8")
        require_keyboard_observation(condition=actual_name == name)
        if raw:
            require_keyboard_observation(
                condition=source.get("name") == name
                and source.get("capabilities") == {"0": [0, 1], "1": [139]}
                and keyboard_bits(descriptor, 0x80084520, 8) == [0, 1]
                and keyboard_bits(descriptor, 0x80604521, 96) == [139]
            )
        else:
            require_keyboard_observation(
                condition=source.get("relative_capabilities") == [0, 1, 8]
                and keyboard_bits(descriptor, 0x80084522, 8) == [0, 1, 8]
            )
        pressed = keyboard_bits(descriptor, 0x80604518, 96)
        expected_key = 139 if raw else 57
        require_keyboard_observation(
            condition=pressed == ([expected_key] if phase == "down" else [])
        )
    finally:
        os.close(descriptor)
    require_keyboard_observation(
        condition=node_identity(node.lstat()) == node_identity(info)
    )
    return source


def keyboard_absent(holder: object, source: object) -> None:
    """Require actual holder and source absence rather than a receipt claim."""
    if holder is not None:
        identity = object_value(holder)
        pid, start = identity.get("pid"), identity.get("start")
        require_keyboard_observation(
            condition=type(pid) is int and pid > 1 and type(start) is int and start > 0
        )
        try:
            text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        except FileNotFoundError:
            pass
        else:
            fields = text[text.rindex(")") + 2 :].split()
            require_keyboard_observation(
                condition=int(fields[_PROC_START_FIELD]) != start
            )
    if source is not None:
        previous = object_value(source)
        kernel_name, node = previous.get("sysname"), previous.get("node")
        require_keyboard_observation(
            condition=isinstance(kernel_name, str)
            and re.fullmatch(r"input[0-9]+", kernel_name) is not None
            and isinstance(node, str)
            and re.fullmatch(r"/dev/input/event[0-9]+", node) is not None
        )
        metadata = object_value(previous.get("metadata"))
        devt = previous.get("devt")
        require_keyboard_observation(condition=type(devt) is int and devt >= 0)
        if not isinstance(devt, int):
            raise DiagnosticError(KEYBOARD_ERROR)
        metadata_path = f"/run/udev/data/c{os.major(devt)}:{os.minor(devt)}"
        require_keyboard_observation(condition=metadata.get("path") == metadata_path)
        for path in (
            Path(f"/sys/devices/virtual/input/{kernel_name}"),
            Path(str(node)),
            Path(metadata_path),
        ):
            require_keyboard_observation(condition=not os.path.lexists(path))
