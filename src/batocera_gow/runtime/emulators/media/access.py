"""Anchored member access with complete local file-descriptor ownership."""

import os
import stat
from pathlib import Path, PurePosixPath

from batocera_gow.runtime.emulators.media.models import (
    IncompleteMediaError,
    MediaError,
    MediaMember,
)


def open_directory(path: Path) -> int:
    """Anchor each path component without following intermediate symlinks."""
    absolute = path.absolute()
    if ".." in absolute.parts:
        msg = "Directory containment violation"
        raise MediaError(msg)
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in absolute.parts[1:]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
            )
            os.close(directory)
            directory = child
    except OSError:
        os.close(directory)
        raise
    else:
        return directory


def open_member(root: Path, relative: str) -> int:
    """Open below an anchored directory without following any member symlink."""
    parts = PurePosixPath(relative).parts
    if not parts or PurePosixPath(relative).is_absolute() or ".." in parts:
        msg = "Media containment violation"
        raise MediaError(msg)
    directory = open_directory(root)
    try:
        for part in parts[:-1]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
            )
            os.close(directory)
            directory = child
        return os.open(
            parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
    finally:
        os.close(directory)


def read_member(
    root: Path, relative: str, *, descriptor: bool = False
) -> tuple[MediaMember, bytes]:
    """Read a regular member, refusing unreadable, changed or special files."""
    with os.fdopen(open_member(root, relative), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not before.st_mode & 0o444:
            msg = "Media discovery requires readable regular files"
            raise MediaError(msg)
        if descriptor and before.st_size > 1024 * 1024:
            msg = "Descriptor exceeds one MiB"
            raise IncompleteMediaError(msg)
        content = stream.read(1024 * 1024 + 1) if descriptor else b""
        if len(content) > 1024 * 1024:
            message = "Descriptor exceeds one MiB"
            raise IncompleteMediaError(message)
        after = os.fstat(stream.fileno())
        if (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
            before.st_ctime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ):
            msg = "Media changed during discovery"
            raise MediaError(msg)
    return MediaMember(
        relative,
        (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_ctime_ns),
        before.st_size,
    ), content


def walk_files(root: Path, relative: str) -> tuple[str, ...]:
    """Discover only a selected subtree, refusing links and inaccessible entries."""
    descriptor = open_member(root, relative)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISDIR(metadata.st_mode):
            if not stat.S_ISREG(metadata.st_mode) or not metadata.st_mode & 0o444:
                msg = "Media discovery requires readable regular files"
                raise MediaError(msg)
            return (relative,)
        if not metadata.st_mode & 0o444 or not metadata.st_mode & 0o111:
            msg = "Media discovery cannot access system directory"
            raise MediaError(msg)
        found: list[str] = []
        with os.scandir(descriptor) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                if entry.is_symlink():
                    msg = "Media symlink discovery refused"
                    raise MediaError(msg)
                found.extend(
                    walk_files(root, str(PurePosixPath(relative) / entry.name))
                )
        return tuple(found)
    finally:
        os.close(descriptor)
