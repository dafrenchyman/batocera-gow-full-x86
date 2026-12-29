"""One temporary publication, its peak charge, promotion and cleanup."""

import errno
import os
import re
import stat
import uuid
from collections.abc import Iterable
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.allocation import check_artifact_path
from batocera_gow.host.native.artifacts.inventory import refresh_retention_usage
from batocera_gow.host.native.artifacts.quota import history_usage, run_owner

if TYPE_CHECKING:
    from batocera_gow.host.native.artifacts.contracts import ArtifactState


def _publication_parts(name: str, *, nested: bool) -> tuple[str, ...]:
    parts = Path(name).parts
    if nested:
        if (
            not parts
            or Path(name).is_absolute()
            or Path(name).as_posix() != name
            or any(
                part in (".", "..")
                or re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.\[\]-]*", part) is None
                for part in parts
            )
        ):
            message = "Unsafe relative artifact name"
            raise NativeError(message)
    elif not re.fullmatch(r"[a-z0-9_-]+\.(json|jsonl|png|log)", name):
        message = "Unsafe local artifact name"
        raise NativeError(message)
    return parts


def _check_fixture_directory(descriptor: int) -> None:
    metadata = os.fstat(descriptor)
    if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
        message = "Unsafe fixture evidence directory"
        raise NativeError(message)


def _mutable_artifact(target: int, final: str) -> os.stat_result | None:
    try:
        old = os.stat(final, dir_fd=target, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if (
        not stat.S_ISREG(old.st_mode)
        or old.st_uid != os.getuid()
        or old.st_mode & 0o077
        or old.st_nlink != 1
    ):
        message = "Unsafe mutable foreground artifact"
        raise NativeError(message)
    return old


def _check_publication_directory(
    current: os.stat_result, pinned: os.stat_result
) -> None:
    if (
        (current.st_dev, current.st_ino) != (pinned.st_dev, pinned.st_ino)
        or current.st_uid != os.getuid()
        or current.st_mode & 0o077
    ):
        message = "Artifact publication directory changed"
        raise NativeError(message)


def _check_temporary_artifact(
    current: os.stat_result, pinned: os.stat_result, charged: int
) -> None:
    if (
        (current.st_dev, current.st_ino) != (pinned.st_dev, pinned.st_ino)
        or current.st_uid != os.getuid()
        or current.st_mode & 0o077
        or current.st_nlink != 1
        or current.st_size != charged
    ):
        message = "Temporary artifact ownership changed"
        raise NativeError(message)


def _replace_original(target: int, final: str, old: os.stat_result | None) -> None:
    try:
        current = os.stat(final, dir_fd=target, follow_symlinks=False)
    except FileNotFoundError:
        if old is not None:
            message = "Mutable foreground artifact changed"
            raise NativeError(message) from None
    else:
        if old is None or (
            current.st_dev,
            current.st_ino,
            current.st_size,
            current.st_mtime_ns,
            current.st_mode,
            current.st_nlink,
        ) != (
            old.st_dev,
            old.st_ino,
            old.st_size,
            old.st_mtime_ns,
            old.st_mode,
            old.st_nlink,
        ):
            message = "Mutable foreground artifact changed"
            raise NativeError(message)


def _write_artifact_chunk(descriptor: int, chunk: bytes) -> None:
    remaining = memoryview(chunk)
    while remaining:
        written = os.write(descriptor, remaining)
        if written <= 0:
            message = "Artifact write made no progress"
            raise OSError(errno.EIO, message)
        remaining = remaining[written:]


@dataclass
class ArtifactPublication:
    """One temporary file, its peak quota charge and promotion/cleanup."""

    publisher: "ArtifactState"
    name: str
    chunks: Iterable[bytes]
    replace: bool
    nested: bool = False
    target: int = field(default=-1, init=False)
    directories: list[int] = field(default_factory=list, init=False)
    temporary: str = field(default="", init=False)
    descriptor: int = field(default=-1, init=False)
    charged: int = field(default=0, init=False)
    committed: bool = field(default=False, init=False)
    temporary_pin: os.stat_result | None = field(default=None, init=False)
    original: BaseException | None = field(default=None, init=False)
    removed: bool = field(default=False, init=False)

    def run(self) -> None:
        """Publish once, retaining original errors and actual failed-write bytes."""
        parts = _publication_parts(self.name, nested=self.nested)
        publisher = self.publisher
        check_artifact_path(publisher)
        owner = run_owner(publisher)
        with publisher.quota.transaction(owner):
            self.target = publisher.descriptor
            self.temporary = "." + parts[-1] + "-" + uuid.uuid4().hex
            try:
                if owner.retention.registered:
                    refresh_retention_usage(publisher, owner)
                else:
                    owner.history_used = history_usage(publisher)
                self._open_target(parts)
                old = (
                    _mutable_artifact(self.target, parts[-1]) if self.replace else None
                )
                temporary_pin = self._write()
                self._validate_promotion(parts=parts, temporary_pin=temporary_pin)
                self._promote(final=parts[-1], old=old)
                self.committed = True
                if old is not None:
                    publisher.quota.uncharge(publisher, old.st_size)
                os.fsync(self.target)
                self._remember(parts=parts, owner=owner)
            except BaseException as error:
                self.original = error
                raise
            finally:
                self._cleanup()
            self._publish_inventories(parts[-1])

    def _open_target(self, parts: tuple[str, ...]) -> None:
        for part in parts[:-1]:
            with suppress(FileExistsError):
                os.mkdir(part, 0o700, dir_fd=self.target)
            self.target = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=self.target,
            )
            self.directories.append(self.target)
            _check_fixture_directory(self.target)

    def _write(self) -> os.stat_result:
        self.descriptor = os.open(
            self.temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            mode=0o600,
            dir_fd=self.target,
        )
        temporary_pin = os.fstat(self.descriptor)
        self.temporary_pin = temporary_pin
        for chunk in self.chunks:
            if not isinstance(chunk, bytes):
                message = "Artifact streams must yield original bytes"
                raise TypeError(message)
            if self.charged + len(chunk) > self.publisher.limits.artifact:
                message = "Integration artifact evidence quota exceeded"
                raise NativeError(message)
            self.publisher.quota.charge(self.publisher, len(chunk))
            self.charged += len(chunk)
            _write_artifact_chunk(self.descriptor, chunk)
        os.fsync(self.descriptor)
        return temporary_pin

    def _validate_promotion(
        self, parts: tuple[str, ...], temporary_pin: os.stat_result
    ) -> None:
        check_artifact_path(self.publisher)
        current_target = open_directory(self.publisher.path.joinpath(*parts[:-1]))
        try:
            current = os.fstat(current_target)
            pinned = os.fstat(self.target)
            _check_publication_directory(current, pinned)
        finally:
            os.close(current_target)
        current = os.stat(self.temporary, dir_fd=self.target, follow_symlinks=False)
        _check_temporary_artifact(
            current=current, pinned=temporary_pin, charged=self.charged
        )

    def _promote(self, *, final: str, old: os.stat_result | None) -> None:
        if self.replace:
            _replace_original(target=self.target, final=final, old=old)
            os.replace(
                self.temporary,
                final,
                src_dir_fd=self.target,
                dst_dir_fd=self.target,
            )
        else:
            os.link(
                self.temporary,
                final,
                src_dir_fd=self.target,
                dst_dir_fd=self.target,
                follow_symlinks=False,
            )

    def _remember(self, *, parts: tuple[str, ...], owner: "ArtifactState") -> None:
        published = os.fstat(self.descriptor)
        ancestor: ArtifactState | None = self.publisher
        while ancestor is not None:
            relative = (
                self.publisher.path.joinpath(*parts)
                .relative_to(ancestor.path)
                .as_posix()
            )
            if parts[-1] != "retention-members.json":
                directory_pin = os.fstat(self.target)
                ancestor.retention.members[relative] = {
                    "file": [
                        published.st_dev,
                        published.st_ino,
                        self.charged,
                        published.st_mtime_ns,
                    ],
                    "parent": [directory_pin.st_dev, directory_pin.st_ino],
                    "budget": {
                        "owner_token": owner.retention.run_token(),
                        "key": self.publisher.case_id or self.publisher.path.name,
                    },
                }
            ancestor = ancestor.parent

    def _unlink_temporary(self) -> None:
        if self.temporary_pin is not None and not self.removed:
            current = os.stat(self.temporary, dir_fd=self.target, follow_symlinks=False)
            if (current.st_dev, current.st_ino) != (
                self.temporary_pin.st_dev,
                self.temporary_pin.st_ino,
            ):
                message = "Temporary artifact cleanup ownership changed"
                raise NativeError(message)
            os.unlink(self.temporary, dir_fd=self.target)
            self.removed = True
            os.fsync(self.target)
        self.removed = True

    def _cleanup(self) -> None:
        try:
            self.removed = self.temporary_pin is None or (
                self.committed and self.replace
            )
            try:
                self._unlink_temporary()
            except FileNotFoundError:
                self.removed = True
            except (OSError, NativeError) as error:
                if self.original is None:
                    raise
                self.original.add_note(
                    "Temporary artifact cleanup also failed ("
                    + type(error).__name__
                    + "): "
                    + str(error)
                )
            finally:
                if not self.committed:
                    retained = (
                        os.fstat(self.descriptor).st_size
                        if not self.removed and self.descriptor >= 0
                        else 0
                    )
                    self.publisher.quota.uncharge(
                        self.publisher, self.charged - retained
                    )
        finally:
            if self.descriptor >= 0:
                os.close(self.descriptor)
            for directory in reversed(self.directories):
                os.close(directory)

    def _publish_inventories(self, final: str) -> None:
        ancestor: ArtifactState | None = self.publisher
        while ancestor is not None:
            if ancestor.retention.registered and final != "retention-members.json":
                ArtifactPublication(
                    publisher=ancestor,
                    name="retention-members.json",
                    chunks=(ancestor.retention.inventory_bytes(ancestor.pin),),
                    replace=True,
                ).run()
            ancestor = ancestor.parent
