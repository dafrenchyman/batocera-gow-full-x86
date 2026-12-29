"""Bounded process observation observations for owned emulator diagnostics."""

import os
import stat
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    LINUX_INPUT_MAJOR,
    MAX_ENVIRONMENT_BYTES,
    MAX_LEADER_STAT_BYTES,
    PROC_STAT_REQUIRED_FIELDS,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import require


def opened_input_devices(pid: int) -> set[tuple[int, int]]:
    """Observe exact opened Linux input device numbers for a pinned process."""
    opened: set[tuple[int, int]] = set()
    for path in Path(f"/proc/{pid}/fd").iterdir():
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISCHR(info.st_mode) and os.major(info.st_rdev) == LINUX_INPUT_MAJOR:
            opened.add((os.major(info.st_rdev), os.minor(info.st_rdev)))
    return opened


def process_environment(pid: int, selected: Sequence[bytes]) -> dict[bytes, bytes]:
    """Read bounded selected stock fields; never retain other environment bytes."""
    with Path(f"/proc/{pid}/environ").open("rb") as stream:
        raw = stream.read(262145)
    require(
        len(raw) <= MAX_ENVIRONMENT_BYTES, "Native process environment exceeds limit"
    )
    environment: dict[bytes, bytes] = {}
    for entry in raw.split(b"\0"):
        key, separator, value = entry.partition(b"=")
        if separator and key in selected:
            require(key not in environment, "Duplicate native stock environment")
            environment[key] = value
    return environment


def process_leader_stat(pid: int) -> tuple[str, int]:
    """Read bounded leader state/start ticks without treating Z as group death.

    This is only a post-chord fallback for a still-live pinned pidfd. The normal
    process_stat contract, including zombie rejection, remains unchanged.

    Args:
        pid: Exact PID already bound to the emulator's borrowed pidfd.

    Returns:
        The actual leader state and its procfs start ticks.

    Raises:
        OSError: If procfs metadata cannot be read.
        ProbeError: If metadata is oversized, malformed or names another PID.
    """
    with Path(f"/proc/{pid}/stat").open("rb") as stream:
        raw = stream.read(4097)
    require(
        len(raw) <= MAX_LEADER_STAT_BYTES, "Pinned emulator leader metadata oversized"
    )
    leader, separator, tail = raw.rpartition(b") ")
    fields = tail.split()
    require(
        separator
        and leader.startswith(f"{pid} (".encode("ascii"))
        and len(fields) >= PROC_STAT_REQUIRED_FIELDS
        and len(fields[0]) == 1
        and fields[0] in b"RSDZTtXxKWPI"
        and fields[1].isdigit()
        and fields[17].isdigit()
        and fields[19].isdigit(),
        "Pinned emulator leader metadata malformed or PID changed",
    )
    start = int(fields[19])
    require(
        start > 0 and int(fields[17]) > 0,
        "Pinned emulator leader start/thread metadata invalid",
    )
    return fields[0].decode("ascii"), start
