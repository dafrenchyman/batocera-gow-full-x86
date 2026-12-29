"""Pinned publication directories and their descriptor allocation."""

import os
import stat
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError

if TYPE_CHECKING:
    from batocera_gow.host.native.artifacts.contracts import ArtifactState


def check_artifact_path(publisher: "ArtifactState") -> None:
    """Refuse renamed, replaced or newly exposed publication directories."""
    descriptor = open_directory(publisher.path)
    try:
        current = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if (current.st_dev, current.st_ino, current.st_uid) != (
        publisher.pin.st_dev,
        publisher.pin.st_ino,
        os.getuid(),
    ) or current.st_mode & 0o077:
        message = "Local artifact ownership changed"
        raise NativeError(message)


def _check_history_root(info: os.stat_result) -> None:
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        message = "Integration history root must be owner-only"
        raise NativeError(message)


def _check_initial_quota(quota: os.stat_result) -> None:
    if (
        not stat.S_ISREG(quota.st_mode)
        or quota.st_uid != os.getuid()
        or quota.st_mode & 0o077
        or quota.st_nlink != 1
    ):
        message = "Unsafe integration history quota lock"
        raise NativeError(message)


@dataclass
class ArtifactAllocation:
    """Own the moving root descriptor until publisher allocation settles."""

    publisher: "ArtifactState"
    parent_fd: int
    absolute: Path
    run_id: str

    def allocate(self) -> os.stat_result:
        """Allocate pinned directories, closing every failed acquisition."""
        publisher = self.publisher
        try:
            if publisher.parent is None:
                self._descend()
            _check_history_root(os.fstat(self.parent_fd))
            return self._open_publisher()
        except BaseException:
            self._close_failed_allocation()
            raise
        finally:
            os.close(self.parent_fd)

    def _descend(self) -> None:
        for part in self.absolute.parts[1:]:
            with suppress(FileExistsError):
                os.mkdir(part, 0o700, dir_fd=self.parent_fd)
            child = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=self.parent_fd,
            )
            os.close(self.parent_fd)
            self.parent_fd = child

    def _open_publisher(self) -> os.stat_result:
        publisher = self.publisher
        parent = publisher.parent
        publisher.history_descriptor = (
            parent.history_descriptor if parent is not None else os.dup(self.parent_fd)
        )
        publisher.quota_descriptor = (
            parent.quota_descriptor
            if parent is not None
            else os.open(
                ".quota-lock",
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,
                mode=0o600,
                dir_fd=self.parent_fd,
            )
        )
        _check_initial_quota(os.fstat(publisher.quota_descriptor))
        os.mkdir(self.run_id, 0o700, dir_fd=self.parent_fd)
        publisher.descriptor = os.open(
            self.run_id,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
            dir_fd=self.parent_fd,
        )
        return os.fstat(publisher.descriptor)

    def _close_failed_allocation(self) -> None:
        publisher = self.publisher
        if publisher.descriptor >= 0:
            os.close(publisher.descriptor)
        if publisher.parent is None:
            if publisher.quota_descriptor >= 0:
                os.close(publisher.quota_descriptor)
            if publisher.history_descriptor >= 0:
                os.close(publisher.history_descriptor)


def reopen_artifact_directories(
    publisher: "ArtifactState",
    owner: dict[str, object],
    directory: Path,
    history_root: Path,
) -> None:
    """Reopen exact registered directories and the original shared quota lock."""
    publisher.descriptor = open_directory(directory)
    publisher.pin = os.fstat(publisher.descriptor)
    publisher.path = directory
    publisher.history_root = history_root
    publisher.history_descriptor = open_directory(publisher.history_root)
    root_pin = os.fstat(publisher.history_descriptor)
    if owner.get("pin") != [
        publisher.pin.st_dev,
        publisher.pin.st_ino,
    ] or owner.get("history_pin") != [root_pin.st_dev, root_pin.st_ino]:
        message = "Original diagnostic directory changed while reopening"
        raise NativeError(message)
    publisher.quota_descriptor = os.open(
        ".quota-lock",
        os.O_RDWR | os.O_NOFOLLOW,
        dir_fd=publisher.history_descriptor,
    )
    quota = os.fstat(publisher.quota_descriptor)
    if (
        not stat.S_ISREG(quota.st_mode)
        or quota.st_uid != os.getuid()
        or quota.st_mode & 0o077
        or quota.st_nlink != 1
        or owner.get("quota_pin") != [quota.st_dev, quota.st_ino]
    ):
        message = "Original diagnostic quota lock changed while reopening"
        raise NativeError(message)
