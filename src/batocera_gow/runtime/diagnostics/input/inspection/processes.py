"""Pinned native process, init and retained creator observations."""

import contextlib
import os
import select
import stat
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    GROUP_PERMISSION_SHIFT,
    OWNER_PERMISSION_SHIFT,
    READ_WRITE_PERMISSION,
)
from batocera_gow.runtime.diagnostics.input.inspection.devices import keyboard_bits
from batocera_gow.runtime.diagnostics.input.inspection.publication import KEYBOARD_ERROR
from batocera_gow.runtime.input.admission import (
    DiagnosticError,
    object_value,
    require_keyboard_observation,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import native_init_identity, process_identity
from batocera_gow.runtime.input.sources import final_input_descriptors

_NATIVE_INIT_KEYS = (
    "start_time_ticks",
    "pid_namespace_device",
    "pid_namespace_inode",
    "executable_device",
    "executable_inode",
)

MAX_INIT_COMMAND_BYTES = 4096


def native_roots(
    status: dict[str, object],
    gid: int,
) -> tuple[tuple[int, int], dict[str, object]]:
    """Validate root-published native actor identities before inspecting proc."""
    sources = status.get("sources")
    if not isinstance(sources, list) or len(sources) != 1:
        message = "Native final source is not unique"
        raise DiagnosticError(message)
    final = object_value(sources[0])
    daemon, compositor = final.get("source_pid"), status.get("compositor_pid")
    if (
        type(daemon) is not int
        or type(compositor) is not int
        or min(daemon, compositor) <= 1
        or daemon == compositor
        or final.get("role") != "final"
        or final.get("name") != "batocera hotkeys"
        or status.get("app_gid") != gid
    ):
        message = "Native display/input roots are not established"
        raise DiagnosticError(message)
    return (daemon, compositor), final


def check_native_init(expected: dict[str, int], descriptor: int) -> None:
    """Retain the separate init's exact identity and lifetime through inspection."""
    if select.select([descriptor], [], [], 0)[0] or native_init_identity() != expected:
        message = "Native owned init identity changed during inspection"
        raise DiagnosticError(message)


def pin_native_init(
    value: object, handles: contextlib.ExitStack
) -> tuple[dict[str, int], int]:
    """Require bounded numeric host-pinned init facts before admitting adoptees."""
    message = "Native owned init identity is not established"
    if not isinstance(value, dict):
        raise DiagnosticError(message)
    supplied = object_value(value)
    if set(supplied) != set(_NATIVE_INIT_KEYS):
        raise DiagnosticError(message)
    expected: dict[str, int] = {}
    for key, item in supplied.items():
        if type(item) is not int or item < 0 or item > (1 << 64) - 1:
            raise DiagnosticError(message)
        expected[key] = item
    if any(
        expected[key] == 0
        for key in ("start_time_ticks", "pid_namespace_inode", "executable_inode")
    ):
        raise DiagnosticError(message)
    descriptor = os.pidfd_open(1)
    handles.callback(os.close, descriptor)
    check_native_init(expected, descriptor)
    return expected, descriptor


def native_ancestry(
    pid: int,
    roots: tuple[int, ...],
    identities: dict[int, tuple[int, int, int]],
) -> None:
    """Require ancestry within the authenticated owned session, including adoptees."""
    current, visited = pid, set()
    while current not in roots:
        if current in visited or current not in identities:
            message = "Native process is outside owned app ancestry"
            raise DiagnosticError(message)
        visited.add(current)
        current = identities[current][0]


def native_creator(
    credential: dict[str, object],
    *,
    uinput: os.stat_result,
) -> list[int]:
    """Refuse raw node permission and return actual retained creator descriptors."""
    pid = credential["pid"]
    groups = set(str(credential["Groups"]).split())
    groups.update(str(credential["Gid"]).split())
    if "0" in groups:
        message = "Native app retains supplementary root group"
        raise DiagnosticError(message)
    uid = str(credential["Uid"]).split()[0]
    shift = (
        OWNER_PERMISSION_SHIFT
        if str(uinput.st_uid) == uid
        else GROUP_PERMISSION_SHIFT
        if str(uinput.st_gid) in groups
        else 0
    )
    if (uinput.st_mode >> shift) & READ_WRITE_PERMISSION:
        message = "Native application has raw UInput node authority"
        raise DiagnosticError(message)
    retained: list[int] = []
    for descriptor in Path(f"/proc/{pid}/fd").iterdir():
        try:
            info = descriptor.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISCHR(info.st_mode) and info.st_rdev == uinput.st_rdev:
            retained.append(int(descriptor.name))
    return retained


def native_final_admission(
    status: dict[str, object],
    roots: tuple[int, int],
    final: dict[str, object],
    identities: dict[int, tuple[int, int, int]],
) -> None:
    """Recheck the pinned final source and actual current libinput descriptors."""
    daemon, compositor = roots
    final_node = final.get("node")
    if not isinstance(final_node, str):
        message = "Native final event node is absent"
        raise DiagnosticError(message)
    if len(final_input_descriptors(compositor, Path(final_node).stat())) != 1:
        message = "Native compositor has no final input descriptor"
        raise DiagnosticError(message)
    if identities[compositor][1] != status.get("compositor_start") or identities[
        daemon
    ][1] != status.get("final_source_start"):
        message = "Native display/input root identity changed"
        raise DiagnosticError(message)
    descriptor = os.open(
        final_node, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
    )
    try:
        if keyboard_bits(descriptor, 0x80084522, 8) != [0, 1, 8]:
            msg = "Native final relative capabilities differ"
            raise DiagnosticError(msg)
    finally:
        os.close(descriptor)


def keyboard_process_identity(pid: int) -> dict[str, int]:
    """Read the live process start, namespace and executable identities."""
    parent, start = process_identity(pid)
    namespace = Path(f"/proc/{pid}/ns/pid").stat()
    executable = Path(f"/proc/{pid}/exe").stat()
    return {
        "pid": pid,
        "parent": parent,
        "start": start,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }


def keyboard_process(
    value: object, handles: contextlib.ExitStack
) -> tuple[OwnedProcess, dict[str, int]]:
    """Pin the expected keyboard actor for the caller-owned snapshot lifetime."""
    expected = object_value(value)
    pid = expected.get("pid")
    require_keyboard_observation(condition=type(pid) is int and pid > 0)
    if not isinstance(pid, int):
        raise DiagnosticError(KEYBOARD_ERROR)
    process = OwnedProcess(pid)
    handles.callback(process.close)
    observed = keyboard_process_identity(pid)
    require_keyboard_observation(
        condition=all(
            type(expected.get(key)) is int and expected[key] == item
            for key, item in observed.items()
        )
        and observed["parent"] in (0, 1)
        and process.valid()
    )
    return process, observed


def keyboard_creators(uinput: os.stat_result) -> list[tuple[int, int]]:
    """Enumerate every actual proc FD, including init, root actors and this reader."""
    observed: list[tuple[int, int]] = []
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            for descriptor in (process / "fd").iterdir():
                try:
                    info = descriptor.stat()
                except FileNotFoundError:
                    continue
                if stat.S_ISCHR(info.st_mode) and info.st_rdev == uinput.st_rdev:
                    observed.append((int(process.name), int(descriptor.name)))
        except FileNotFoundError:
            continue
    return sorted(observed)
