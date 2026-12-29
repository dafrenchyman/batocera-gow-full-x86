"""Observe exact creator descriptors and kernel publication identities."""

import errno
import os
import stat
from pathlib import Path

from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat
from batocera_gow.runtime.input.sources import node_identity, sysname


def close_creator_duplicates(name: str) -> list[int]:
    """Close every creator copy in this owner after the pinned creator is killed.

    UI_GET_SYSNAME identifies the actual created device, not just /dev/uinput's
    shared device number. Readers are not creators and remain open for ENODEV.
    """
    duplicates: list[int] = []
    for entry in Path("/proc/self/fd").iterdir():
        number = int(entry.name)
        try:
            info = os.fstat(number)
            if not stat.S_ISCHR(info.st_mode):
                continue
            try:
                current = sysname(number)
            except OSError as error:
                if error.errno in (
                    errno.ENOTTY,
                    errno.EINVAL,
                    errno.ENOENT,
                    errno.ENODEV,
                ):
                    continue
                raise
            if current == name:
                duplicates.append(number)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
    for number in duplicates:
        os.close(number)
    return duplicates


def creator_descriptors(process: OwnedProcess, name: str) -> list[dict[str, object]]:
    """Inspect all retained target creators in the killed actor and root owner."""
    rows: list[dict[str, object]] = []
    for pid in dict.fromkeys((process.pid, os.getpid())):
        if pid == process.pid and not process.valid():
            continue
        for entry in Path(f"/proc/{pid}/fd").iterdir():
            try:
                info = entry.stat()
                if not stat.S_ISCHR(info.st_mode):
                    continue
                number = int(entry.name)
                descriptor = (
                    os.dup(number) if pid == os.getpid() else process.duplicate(number)
                )
                try:
                    try:
                        current = sysname(descriptor)
                    except OSError as error:
                        if error.errno in (
                            errno.ENOTTY,
                            errno.EINVAL,
                            errno.ENOENT,
                            errno.ENODEV,
                        ):
                            continue
                        raise
                    if current == name:
                        rows.append(
                            {
                                "pid": pid,
                                "start": (
                                    process.start
                                    if pid == process.pid
                                    else process_stat(os.getpid())[1]
                                ),
                                "fd": number,
                                "identity": list(node_identity(os.fstat(descriptor))),
                                "sysname": current,
                            }
                        )
                finally:
                    os.close(descriptor)
            except FileNotFoundError:
                continue
    return rows


def kernel_paths(
    *, node: Path, name: str, devt: int, publication: Path | None
) -> dict[str, object]:
    """Retain named inode observations, including exact absent paths."""
    paths = {
        "node": node,
        "sysfs": Path("/sys/devices/virtual/input") / name,
        "metadata": Path("/run/udev/data") / f"c{os.major(devt)}:{os.minor(devt)}",
        "publication": publication,
    }
    result: dict[str, object] = {}
    for key, path in paths.items():
        if path is None:
            result[key] = None
            continue
        try:
            info = path.stat(follow_symlinks=False)
        except FileNotFoundError:
            identity = None
        else:
            identity = [
                info.st_dev,
                info.st_ino,
                info.st_rdev,
                stat.S_IFMT(info.st_mode),
                info.st_uid,
                info.st_gid,
            ]
        result[key] = {"path": str(path), "identity": identity}
    return result
