"""Bounded root publication reads with stable filesystem identities."""

import contextlib
import os
import stat
from pathlib import Path

from batocera_gow.runtime.input.admission import require_keyboard_observation

KEYBOARD_LIMIT = 65536

KEYBOARD_ERROR = "Native keyboard source observation refused"


def root_observation_bytes(
    path: Path, limit: int, *, parent_identity: object = None
) -> tuple[bytes, list[int]]:
    """Read root bytes beneath root ancestry or an exact pinned control directory."""
    with contextlib.ExitStack() as handles:
        directory: int | None = None
        if parent_identity is None:
            for parent in path.parents:
                info = parent.lstat()
                require_keyboard_observation(
                    condition=stat.S_ISDIR(info.st_mode)
                    and info.st_uid == 0
                    and not info.st_mode & 0o022
                )
        else:
            directory = os.open(
                path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            handles.callback(os.close, directory)
            info = os.fstat(directory)
            require_keyboard_observation(
                condition=info.st_uid == 0
                and not info.st_mode & 0o022
                and parent_identity
                == [
                    info.st_dev,
                    info.st_ino,
                    stat.S_IFMT(info.st_mode),
                    info.st_uid,
                    info.st_gid,
                ]
            )
        descriptor = os.open(
            path=path.name if directory is not None else path,
            flags=os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory,
        )
        handles.callback(os.close, descriptor)
        before = os.fstat(descriptor)
        require_keyboard_observation(
            condition=stat.S_ISREG(before.st_mode)
            and before.st_uid == 0
            and before.st_nlink == 1
            and not before.st_mode & 0o022
            and 0 < before.st_size <= limit
        )
        payload = os.read(descriptor, limit + 1)
        after = os.fstat(descriptor)
        current = (
            path.lstat()
            if directory is None
            else os.stat(path=path.name, dir_fd=directory, follow_symlinks=False)
        )
        require_keyboard_observation(
            condition=len(payload) == before.st_size
            and all(
                getattr(before, key) == getattr(after, key)
                for key in (
                    "st_dev",
                    "st_ino",
                    "st_size",
                    "st_mode",
                    "st_uid",
                    "st_gid",
                    "st_nlink",
                    "st_mtime_ns",
                    "st_ctime_ns",
                )
            )
            and (current.st_dev, current.st_ino) == (before.st_dev, before.st_ino)
        )
        return payload, [before.st_dev, before.st_ino]
