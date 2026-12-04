"""Private bounded native evidence publication and retained artifact reads."""

import os
import re
import stat
import uuid
from contextlib import suppress
from pathlib import Path

from batocera_gow.host.native_remote import NativeError, open_directory


class Artifacts:
    """Exclusive owner-only local publication anchored against symlink escape."""

    def __init__(self, root: Path, run_id: str) -> None:
        """Allocate exclusive owner-only evidence through pinned parents."""
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            msg = "Invalid artifact run identity"
            raise NativeError(msg)
        absolute = root.absolute()
        if ".." in absolute.parts:
            msg = "Artifact root must not traverse parent directories"
            raise NativeError(msg)
        parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in absolute.parts[1:]:
                with suppress(FileExistsError):
                    os.mkdir(part, 0o700, dir_fd=parent)
                child = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
                )
                os.close(parent)
                parent = child
            os.mkdir(run_id, 0o700, dir_fd=parent)
            self.descriptor: int = os.open(
                run_id, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
            )
        finally:
            os.close(parent)
        self.path: Path = root.absolute() / run_id
        self.pin: os.stat_result = os.fstat(self.descriptor)

    def put(self, name: str, data: bytes) -> None:
        """Publish complete fsynced bytes exclusively after checking path ownership."""
        if not re.fullmatch(r"[a-z0-9_-]+\.(json|png|log)", name):
            msg = "Unsafe local artifact name"
            raise NativeError(msg)
        descriptor = open_directory(self.path)
        try:
            current = os.fstat(descriptor)
        finally:
            os.close(descriptor)
        if (current.st_dev, current.st_ino, current.st_uid) != (
            self.pin.st_dev,
            self.pin.st_ino,
            os.getuid(),
        ) or current.st_mode & 0o077:
            msg = "Local artifact ownership changed"
            raise NativeError(msg)
        temporary = "." + name + "-" + uuid.uuid4().hex
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=self.descriptor,
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(
                temporary,
                name,
                src_dir_fd=self.descriptor,
                dst_dir_fd=self.descriptor,
                follow_symlinks=False,
            )
            try:
                os.unlink(temporary, dir_fd=self.descriptor)
            except OSError:
                # A failed local publication must not leave an apparently
                # committed passing report which authorizes expanded input.
                os.unlink(name, dir_fd=self.descriptor)
                raise
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=self.descriptor)

    def close(self) -> None:
        """Release the artifact descriptor without deleting retained evidence."""
        os.close(self.descriptor)


def read_private_artifact(path: Path, maximum: int = 16 * 1024 * 1024) -> bytes:
    """Read bounded owner-only evidence through no-follow pinned components.

    Args:
        path: Exact selected local artifact, never a directory scan.
        maximum: Maximum allowed bytes, including for retained real PNG evidence.

    Returns:
        Stable file bytes. No content is printed or copied into public output.

    Raises:
        NativeError: If evidence is unavailable, unreadable, unsafe or changed.
    """
    try:
        parent = open_directory(path.absolute().parent)
        try:
            parent_info = os.fstat(parent)
            if parent_info.st_uid != os.getuid() or parent_info.st_mode & 0o077:
                msg = "Reproduction parent must be an owner-only directory"
                raise NativeError(msg)
            descriptor = os.open(
                path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
            )
        finally:
            os.close(parent)
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or before.st_mode & 0o077
                or before.st_nlink != 1
                or before.st_size > maximum
            ):
                msg = "Reproduction record must be bounded, private and regular"
                raise NativeError(msg)
            data = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
            if len(data) > maximum or (
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
            ) != (after.st_ino, after.st_size, after.st_mtime_ns):
                msg = "Reproduction record changed during read"
                raise NativeError(msg)
    except OSError as error:
        msg = "Private evidence artifact is unavailable or unreadable"
        raise NativeError(msg) from error
    else:
        return data
