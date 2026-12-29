"""Authenticate exact retention handles, owner records and held lock descriptions."""

import json
import os
import stat
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.host.output.visibility import ReferenceVisibilityError

RETENTION_PROTOCOL_VERSION = 2
RETENTION_BUNDLE_SIZE = 4
MAX_RETENTION_DESCRIPTORS = 12
_MAX_RETENTION_RECORD_BYTES = 1024 * 1024
_MAX_FDINFO_BYTES = 4096
_FDINFO_LOCK_FIELDS = 9
_PROC_LOCK_FIELDS = 6


def fd_pin(pid: int, descriptor: int) -> dict[str, object]:
    """Pin one actual directory/owner-lock handle and its creator lifetime."""
    process = Path("/proc") / str(pid)
    raw = (process / "stat").read_text(encoding="ascii")
    start = int(raw[raw.rfind(")") + 2 :].split()[19])
    namespace = (process / "ns/pid").stat()
    path = process / "fd" / str(descriptor)
    metadata = path.stat()
    owner_uid = process.stat().st_uid
    reference = str(path.readlink())
    if (
        metadata.st_uid != owner_uid
        or metadata.st_mode & 0o077
        or not (
            stat.S_ISDIR(metadata.st_mode)
            or (
                stat.S_ISREG(metadata.st_mode)
                and Path(reference).name in (".quota-lock", ".foreground-owner")
                and metadata.st_nlink == 1
            )
        )
    ):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    return {
        "pid": pid,
        "descriptor": descriptor,
        "start_ticks": start,
        "uid": owner_uid,
        "boot_id": Path("/proc/sys/kernel/random/boot_id")
        .read_text(encoding="ascii")
        .strip(),
        "pid_namespace": [namespace.st_dev, namespace.st_ino],
        "device": metadata.st_dev,
        "inode": metadata.st_ino,
        "reference": reference,
    }


def validate_descriptor_pins(pins: Sequence[Mapping[str, object]]) -> None:
    """Revalidate every exact descriptor before and after the bounded scan."""
    if len(pins) > MAX_RETENTION_DESCRIPTORS:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    for pin in pins:
        pid, descriptor = pin.get("pid"), pin.get("descriptor")
        if (
            type(pid) is not int
            or type(descriptor) is not int
            or pid <= 0
            or descriptor < 0
        ):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        if fd_pin(pid, descriptor) != pin:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)


def _retention_owner(
    directory: Mapping[str, object],
    history: Mapping[str, object],
    quota: Mapping[str, object],
    foreground: Mapping[str, object],
) -> None:
    """Read the pinned original owner through the exact caller directory handle."""
    pid, descriptor = directory.get("pid"), directory.get("descriptor")
    if type(pid) is not int or type(descriptor) is not int:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    owner_fd = os.open(
        f"/proc/{pid}/fd/{descriptor}/artifact-owner.json",
        os.O_RDONLY | os.O_NOFOLLOW,
    )
    try:
        info = os.fstat(owner_fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != directory.get("uid")
            or info.st_mode & 0o077
            or info.st_nlink != 1
        ):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        data = os.read(owner_fd, _MAX_RETENTION_RECORD_BYTES + 1)
        if len(data) > _MAX_RETENTION_RECORD_BYTES:
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        owner: object = json.loads(data)
    finally:
        os.close(owner_fd)
    if not isinstance(owner, dict) or (
        type(owner.get("schema")) is not int
        or owner.get("schema") != RETENTION_PROTOCOL_VERSION
        or owner.get("directory") != directory.get("reference")
        or owner.get("pin") != [directory.get("device"), directory.get("inode")]
        or owner.get("history_root") != history.get("reference")
        or owner.get("history_pin") != [history.get("device"), history.get("inode")]
        or owner.get("quota_pin") != [quota.get("device"), quota.get("inode")]
        or owner.get("foreground_pin")
        != [foreground.get("device"), foreground.get("inode")]
        or quota.get("reference")
        != str(Path(str(history.get("reference"))) / ".quota-lock")
        or foreground.get("reference")
        != str(Path(str(directory.get("reference"))) / ".foreground-owner")
    ):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)


def _descriptor_lock(pin: Mapping[str, object], pid: int) -> None:
    """Require an exclusive flock on this exact open description, not its inode."""
    descriptor = pin.get("descriptor")
    if type(descriptor) is not int:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    with Path(f"/proc/{pid}/fdinfo/{descriptor}").open("rb") as stream:
        lock_info = stream.read(_MAX_FDINFO_BYTES + 1)
    if len(lock_info) > _MAX_FDINFO_BYTES:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    held = False
    for line in lock_info.decode("ascii").splitlines():
        fields = line.split()
        if (
            len(fields) < _FDINFO_LOCK_FIELDS
            or fields[0] != "lock:"
            or fields[2:5] != ["FLOCK", "ADVISORY", "WRITE"]
            or fields[5] != str(pid)
        ):
            continue
        major, minor, inode = fields[6].split(":")
        if (os.makedev(int(major, 16), int(minor, 16)), int(inode)) == (
            pin.get("device"),
            pin.get("inode"),
        ):
            held = True
    if not held:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)


def _process_locks(pid: int) -> set[tuple[int, int]]:
    """Read the independently visible locks for the exact descriptor owner."""
    observed: set[tuple[int, int]] = set()
    with Path("/proc/locks").open("rb") as stream:
        data = stream.read(_MAX_RETENTION_RECORD_BYTES + 1)
    if len(data) > _MAX_RETENTION_RECORD_BYTES:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    for line in data.decode("ascii").splitlines():
        fields = line.split()
        if (
            len(fields) < _PROC_LOCK_FIELDS
            or fields[1:4] != ["FLOCK", "ADVISORY", "WRITE"]
            or fields[4] != str(pid)
        ):
            continue
        major, minor, inode = fields[5].split(":")
        observed.add((os.makedev(int(major, 16), int(minor, 16)), int(inode)))
    return observed


def validate_retention_bundle(pins: Sequence[Mapping[str, object]]) -> None:
    """Require exactly the registered run/history and both held exclusive locks."""
    if not pins:
        return
    if len(pins) in (RETENTION_BUNDLE_SIZE * 2, MAX_RETENTION_DESCRIPTORS):
        if any(pin.get("pid") != pins[0].get("pid") for pin in pins):
            operation = "retention descriptor visibility"
            raise ReferenceVisibilityError(operation)
        for start in range(0, len(pins), RETENTION_BUNDLE_SIZE):
            validate_retention_bundle(pins[start : start + RETENTION_BUNDLE_SIZE])
        return
    if len(pins) != RETENTION_BUNDLE_SIZE:
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    directory, history, quota, foreground = pins
    pid = directory.get("pid")
    if type(pid) is not int or any(pin.get("pid") != pid for pin in pins):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)
    _retention_owner(
        directory=directory, history=history, quota=quota, foreground=foreground
    )
    expected = {(pin.get("device"), pin.get("inode")) for pin in (quota, foreground)}
    for pin in (quota, foreground):
        _descriptor_lock(pin, pid)
    if not expected.issubset(_process_locks(pid)):
        operation = "retention descriptor visibility"
        raise ReferenceVisibilityError(operation)


def caller_ancestors() -> set[int]:
    """Authenticate helper pin owners through the actual sudo/exec ancestry."""
    result: set[int] = set()
    pid = os.getppid()
    for _depth in range(16):
        if pid <= 1 or pid in result:
            break
        result.add(pid)
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        pid = int(raw[raw.rfind(")") + 2 :].split()[1])
    return result
