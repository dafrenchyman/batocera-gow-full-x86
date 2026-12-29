"""Shared peak-byte admission and conservative retained-history accounting."""

import fcntl
import os
import stat
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.allocation import check_artifact_path

if TYPE_CHECKING:
    from batocera_gow.host.native.artifacts.contracts import ArtifactState


@dataclass(frozen=True)
class ArtifactLimits:
    """Byte ceilings include in-flight originals and retained failed writes."""

    artifact: int = 16 * 1024**2
    case: int = 256 * 1024**2
    run: int = 1024**3
    history: int = 4 * 1024**3

    def __post_init__(self) -> None:
        """Reject noninteger, zero and negative budgets."""
        if any(
            type(value) is not int or value <= 0
            for value in (self.artifact, self.case, self.run, self.history)
        ):
            message = "Artifact limits must be positive integer bytes"
            raise NativeError(message)


def run_owner(publisher: "ArtifactState") -> "ArtifactState":
    """Return the one ancestor that owns shared run and case charges."""
    owner = publisher
    while owner.parent is not None:
        owner = owner.parent
    return owner


def _check_history_directory(current: os.stat_result, pinned: os.stat_result) -> None:
    if (
        (current.st_dev, current.st_ino) != (pinned.st_dev, pinned.st_ino)
        or current.st_uid != os.getuid()
        or current.st_mode & 0o077
    ):
        message = "Integration history ownership changed"
        raise NativeError(message)


def _check_history_quota(lock: os.stat_result, held: os.stat_result) -> None:
    if (
        (lock.st_dev, lock.st_ino) != (held.st_dev, held.st_ino)
        or lock.st_uid != os.getuid()
        or lock.st_mode & 0o077
        or lock.st_nlink != 1
    ):
        message = "Integration history quota lock changed"
        raise NativeError(message)


@dataclass
class ArtifactQuota:
    """Shared reentrant lock and conservative unknown-byte case charge."""

    unassigned: int = 0
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False)
    _depth: int = field(default=0, init=False)

    @contextmanager
    def transaction(self, owner: "ArtifactState") -> Iterator[None]:
        """Hold the shared reentrant quota lock and validate its original pins."""
        with self._lock:
            if not self._depth:
                fcntl.flock(owner.quota_descriptor, fcntl.LOCK_EX)
            self._depth += 1
            try:
                check_artifact_path(owner)
                self._check_history(owner)
                yield
            finally:
                self._depth -= 1
                if not self._depth:
                    fcntl.flock(owner.quota_descriptor, fcntl.LOCK_UN)

    def _check_history(self, owner: "ArtifactState") -> None:
        descriptor = open_directory(owner.history_root)
        try:
            current = os.fstat(descriptor)
            pinned = os.fstat(owner.history_descriptor)
            _check_history_directory(current, pinned)
            lock = os.stat(".quota-lock", dir_fd=descriptor, follow_symlinks=False)
            held = os.fstat(owner.quota_descriptor)
            _check_history_quota(lock, held)
        finally:
            os.close(descriptor)

    def charge(self, publisher: "ArtifactState", count: int) -> None:
        """Reserve peak bytes against shared history, run and case ceilings."""
        owner = run_owner(publisher)
        if owner.history_used + count > publisher.limits.history:
            message = "Retained integration history quota exceeded"
            raise NativeError(message)
        if owner.used + count > publisher.limits.run:
            message = "Integration run evidence quota exceeded"
            raise NativeError(message)
        key = publisher.case_id or publisher.path.name
        if (
            owner.case_used.get(key, 0) + self.unassigned + count
            > publisher.limits.case
        ):
            message = "Integration case evidence quota exceeded"
            raise NativeError(message)
        owner.used += count
        owner.case_used[key] = owner.case_used.get(key, 0) + count
        owner.history_used += count

    @staticmethod
    def uncharge(publisher: "ArtifactState", count: int) -> None:
        """Release only bytes no longer retained by this publication."""
        owner = run_owner(publisher)
        key = publisher.case_id or publisher.path.name
        owner.used -= count
        owner.case_used[key] = owner.case_used.get(key, 0) - count
        owner.history_used -= count


def raise_scan_error(error: OSError) -> None:
    """Propagate incomplete evidence scans rather than undercount storage."""
    raise error


def _check_history_member(info: os.stat_result) -> None:
    if (
        info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))
    ):
        message = "Unsafe or foreign retained integration evidence"
        raise NativeError(message)


def history_usage(publisher: "ArtifactState") -> int:
    """Count private history bytes once per inode, refusing unsafe members."""
    total = 0
    seen: set[tuple[int, int]] = set()
    for _root, directories, files, descriptor in os.fwalk(
        ".",
        dir_fd=publisher.history_descriptor,
        follow_symlinks=False,
        onerror=raise_scan_error,
    ):
        metadata = os.fstat(descriptor)
        if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            message = "Unsafe or foreign retained integration evidence"
            raise NativeError(message)
        for name in (*directories, *files):
            info = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            _check_history_member(info)
            identity = (info.st_dev, info.st_ino)
            if stat.S_ISREG(info.st_mode) and identity not in seen:
                seen.add(identity)
                total += info.st_size
                if total > publisher.limits.history:
                    message = "Retained integration history quota exceeded"
                    raise NativeError(message)
    return total
