"""Bounded legacy reader observations for owned emulator diagnostics."""

import os
import stat
import time
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    MAX_DAEMON_FDINFO_BYTES,
    MAX_DAEMON_READER_FDS,
)
from batocera_gow.runtime.diagnostics.emulators.legacy import (
    metadata as legacy_hotkey_metadata,
)
from batocera_gow.runtime.input.process_pins import live, process_stat
from batocera_gow.runtime.input.sources import node_identity


def _legacy_helper_access_mode(
    pid: int, descriptor: str, expected: tuple[int, int, int]
) -> str:
    """Refuse reuse between one already-matched descriptor and its fdinfo."""
    with Path(f"/proc/{pid}/fdinfo/{descriptor}").open("rb") as stream:
        data = stream.read(MAX_DAEMON_FDINFO_BYTES + 1)
    if len(data) > MAX_DAEMON_FDINFO_BYTES:
        raise OverflowError
    (flags,) = [
        int(line.split()[1], 8)
        for line in data.splitlines()
        if line.startswith(b"flags:")
    ]
    # DirEntry caches stat results; repeat the proc link stat after fdinfo.
    if node_identity(Path(f"/proc/{pid}/fd/{descriptor}").stat()) != expected:
        raise ProcessLookupError
    return {
        os.O_RDONLY: "read-only",
        os.O_WRONLY: "write-only",
        os.O_RDWR: "read-write",
        os.O_PATH: "path-only",
    }[flags & (os.O_PATH | os.O_ACCMODE)]


def _legacy_daemon_reader_facts(
    pid: int,
    start: int,
    pidfd: int,
    helper_node: Path,
    helper_sysname: str | None,
) -> dict[str, object]:
    """Read one bounded metadata snapshot with unchanged process/node identity."""
    if not live(pidfd) or process_stat(pid)[1] != start:
        raise ProcessLookupError
    target = helper_node.lstat()
    if stat.S_ISLNK(target.st_mode):
        raise ValueError
    expected = node_identity(target)
    modes: set[str] = set()
    namespaces = {
        name: node_identity(Path(f"/proc/{pid}/ns/{name}").stat())
        for name in ("net", "mnt")
    }
    control_before = legacy_hotkey_metadata.control(pid)
    sockets: dict[int, tuple[int, int, int]] = {}
    count = 0
    with os.scandir(f"/proc/{pid}/fd") as entries:
        for entry in entries:
            count += 1
            if count > MAX_DAEMON_READER_FDS:
                raise OverflowError
            if not entry.name.isdecimal():
                raise ValueError
            info = entry.stat()
            if stat.S_ISSOCK(info.st_mode):
                sockets[int(entry.name)] = node_identity(info)
            if node_identity(info) != expected:
                continue
            modes.add(_legacy_helper_access_mode(pid, entry.name, expected))
    netlink = legacy_hotkey_metadata.netlink(pid, sockets)
    helper = legacy_hotkey_metadata.helper(pid, helper_node, helper_sysname)
    control_after = legacy_hotkey_metadata.control(pid)
    if control_before != control_after:
        control_after = {"status": "unknown", "failure": "Changed"}
    if (
        not live(pidfd)
        or process_stat(pid)[1] != start
        or node_identity(helper_node.lstat()) != expected
        or namespaces
        != {
            name: node_identity(Path(f"/proc/{pid}/ns/{name}").stat())
            for name in ("net", "mnt")
        }
    ):
        raise ProcessLookupError
    return {
        "status": "complete",
        "examined_descriptors": count,
        "matching_access_modes": sorted(modes),
        "readable_helper_descriptor": bool(modes & {"read-only", "read-write"}),
        "netlink": netlink,
        "udev_control": control_after,
        "helper_operands": helper,
    }


def observe_legacy_daemon_reader(
    pid: int,
    start: int,
    pidfd: int,
    helper_node: Path,
    *,
    helper_sysname: str | None = None,
) -> dict[str, object]:
    """Sample the already pinned daemon's helper-node FD metadata, never input.

    This instant cannot prove earlier subscription or effective daemon mapping.
    Missing, changed or overflowing observations remain unknown, not no-reader.
    """
    result: dict[str, object] = {
        "status": "partial",
        "daemon": {"pid": pid, "start": start},
        "readable_helper_descriptor": None,
        "started_monotonic": time.monotonic(),
    }
    try:
        result.update(
            _legacy_daemon_reader_facts(pid, start, pidfd, helper_node, helper_sysname)
        )
    except (OSError, ValueError, OverflowError, KeyError) as error:
        result["failure"] = {
            "kind": type(error).__name__,
            "errno": error.errno if isinstance(error, OSError) else None,
        }
    result["completed_monotonic"] = time.monotonic()
    return result
