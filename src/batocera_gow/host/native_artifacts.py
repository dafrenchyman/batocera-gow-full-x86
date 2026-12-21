"""Private bounded native evidence publication and retained artifact reads."""

import errno
import fcntl
import json
import os
import re
import stat
import tempfile
import threading
import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self, cast

from batocera_gow.host.native_remote import NativeError, open_directory, record, text

RETENTION_OWNER_SCHEMA = 2
RETENTION_MEMBERS_SCHEMA = 2


def _retention_record(path: Path) -> dict[str, object]:
    try:
        return record(json.loads(read_private_artifact(path)))
    except (ValueError, TypeError) as error:
        message = "Malformed original diagnostic ownership record"
        raise NativeError(message) from error


def _unavailable(error: OSError) -> None:
    raise error


def _file_pin(info: os.stat_result, parent: os.stat_result) -> dict[str, object]:
    return {
        "file": [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns],
        "parent": [parent.st_dev, parent.st_ino],
    }


def retention_file_pin(
    directory: Path, name: str, *, exact_change: bool = False
) -> dict[str, object]:
    """Inspect one original private regular member without locks or writes."""
    relative = Path(name)
    if (
        relative.is_absolute()
        or not relative.parts
        or ".." in relative.parts
        or relative.as_posix() != name
    ):
        message = "Unsafe original diagnostic member"
        raise NativeError(message)
    descriptor = -1
    try:
        descriptor = open_directory((directory / relative).parent)
        parent = os.fstat(descriptor)
        info = os.stat(relative.name, dir_fd=descriptor, follow_symlinks=False)
        if (
            parent.st_uid != os.getuid()
            or parent.st_mode & 0o077
            or not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or info.st_nlink != 1
        ):
            message = "Unsafe original diagnostic member"
            raise NativeError(message)
    except OSError as error:
        message = "Original diagnostic member is unavailable"
        raise NativeError(message) from error
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    pin = _file_pin(info, parent)
    if exact_change:
        pin["changed"] = info.st_ctime_ns
    return pin


def _original_owner_identity(
    directory: Path, pin: os.stat_result, owner: dict[str, object]
) -> dict[str, object]:
    token = owner.get("owner_token")
    if (
        type(owner.get("schema")) is not int
        or owner.get("schema") != RETENTION_OWNER_SCHEMA
        or owner.get("directory") != str(directory)
        or owner.get("pin") != [pin.st_dev, pin.st_ino]
        or pin.st_uid != os.getuid()
        or pin.st_mode & 0o077
        or not isinstance(token, str)
        or re.fullmatch(r"[a-f0-9]{32}", token) is None
    ):
        message = "Unsupported or replaced original diagnostic owner"
        raise NativeError(message)
    return {
        "directory": str(directory),
        "pin": [pin.st_dev, pin.st_ino],
        "owner_token": token,
    }


def _original_creator(owner: dict[str, object]) -> None:
    creator = record(owner.get("creator"))
    namespace = creator.get("pid_namespace")
    creator_pid = creator.get("pid")
    creator_start = creator.get("start_ticks")
    namespace_pin_size = 2
    if (
        set(creator) != {"pid", "start_ticks", "boot_id", "pid_namespace"}
        or type(creator_pid) is not int
        or creator_pid <= 0
        or type(creator_start) is not int
        or creator_start < 0
        or not isinstance(creator.get("boot_id"), str)
        or re.fullmatch(
            r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
            text(creator.get("boot_id")),
        )
        is None
        or not isinstance(namespace, list)
        or len(namespace) != namespace_pin_size
        or any(type(value) is not int or value < 0 for value in namespace)
    ):
        message = "Original diagnostic creator lifetime is unknown"
        raise NativeError(message)


def _original_members(
    directory: Path, owner: dict[str, object], case: dict[str, object]
) -> dict[str, object]:
    membership = _retention_record(directory / "retention-members.json")
    if (
        type(membership.get("schema")) is not int
        or membership.get("schema") != RETENTION_MEMBERS_SCHEMA
        or membership.get("owner_pin") != owner.get("pin")
        or membership.get("owner_token") != owner.get("owner_token")
    ):
        message = "Original diagnostic publication inventory changed"
        raise NativeError(message)
    members = record(membership.get("members"))
    for name in ("artifact-owner.json", "run-context.json"):
        entry = record(members.get(name))
        actual = retention_file_pin(directory, name)
        if (
            entry.get("file") != actual.get("file")
            or entry.get("parent") != actual.get("parent")
            or entry.get("budget") != case
        ):
            message = "Original diagnostic record was replaced or annotated"
            raise NativeError(message)
    return members


def _original_context(directory: Path, history: Path, manifest_version: int) -> None:
    context = _retention_record(directory / "run-context.json")
    context_schema = 2
    if (
        type(context.get("schema")) is not int
        or context.get("schema") != context_schema
        or type(context.get("manifest_version")) is not int
        or context.get("manifest_version") != manifest_version
        or context.get("history_root") != str(history)
    ):
        message = "Original diagnostic foreground context changed"
        raise NativeError(message)


def _original_locks(descriptor: int, history: Path, owner: dict[str, object]) -> None:
    foreground = os.stat(".foreground-owner", dir_fd=descriptor, follow_symlinks=False)
    if (
        not stat.S_ISREG(foreground.st_mode)
        or foreground.st_uid != os.getuid()
        or foreground.st_mode & 0o077
        or foreground.st_nlink != 1
        or owner.get("foreground_pin") != [foreground.st_dev, foreground.st_ino]
    ):
        message = "Original diagnostic owner lock changed"
        raise NativeError(message)
    history_fd = open_directory(history)
    try:
        history_pin = os.fstat(history_fd)
        quota = os.stat(".quota-lock", dir_fd=history_fd, follow_symlinks=False)
        _original_history_lock(owner=owner, history_pin=history_pin, quota=quota)
    finally:
        os.close(history_fd)


def _original_history_lock(
    owner: dict[str, object], history_pin: os.stat_result, quota: os.stat_result
) -> None:
    if (
        history_pin.st_uid != os.getuid()
        or history_pin.st_mode & 0o077
        or owner.get("history_pin") != [history_pin.st_dev, history_pin.st_ino]
        or not stat.S_ISREG(quota.st_mode)
        or quota.st_uid != os.getuid()
        or quota.st_mode & 0o077
        or quota.st_nlink != 1
        or owner.get("quota_pin") != [quota.st_dev, quota.st_ino]
    ):
        message = "Original diagnostic history/quota identity changed"
        raise NativeError(message)


@dataclass
class _RegistrationAncestry:
    """Read-only validation state for one original quota ancestry."""

    manifest_version: int
    scope: dict[str, object] | None = None
    limits: dict[str, object] | None = None
    expected_parent: dict[str, object] | None = None

    def admit_scope(self, directory: Path, owner: dict[str, object]) -> Path:
        run = record(owner.get("run_owner"))
        run_path = Path(text(run.get("directory")))
        history = Path(text(owner.get("history_root")))
        if (
            not run_path.is_absolute()
            or ".." in run_path.parts
            or not directory.is_relative_to(run_path)
            or not history.is_absolute()
            or ".." in history.parts
            or not run_path.is_relative_to(history)
            or run_path == history
            or not isinstance(run.get("owner_token"), str)
            or re.fullmatch(r"[a-f0-9]{32}", text(run.get("owner_token"))) is None
            or (self.scope is not None and self.scope != run)
        ):
            message = "Original diagnostic run quota scope changed"
            raise NativeError(message)
        self.scope = run
        raw_limits = record(owner.get("limits"))
        if (
            set(raw_limits) != {"artifact", "case", "run", "history"}
            or any(
                type(value) is not int or value <= 0 for value in raw_limits.values()
            )
            or (self.limits is not None and raw_limits != self.limits)
        ):
            message = "Original diagnostic quota limits changed"
            raise NativeError(message)
        self.limits = raw_limits
        return history

    def admit_case(
        self, directory: Path, owner: dict[str, object]
    ) -> dict[str, object]:
        case_id = owner.get("case_id")
        case = record(owner.get("case_scope"))
        if case_id is not None and (not isinstance(case_id, str) or not case_id):
            message = "Invalid original diagnostic case budget"
            raise NativeError(message)
        if case != {
            "owner_token": record(owner.get("run_owner")).get("owner_token"),
            "key": case_id or directory.name,
        }:
            message = "Original diagnostic case quota scope changed"
            raise NativeError(message)
        return case

    def admit_owner(
        self, directory: Path, descriptor: int
    ) -> tuple[dict[str, object], dict[str, object]]:
        pin = os.fstat(descriptor)
        owner = _retention_record(directory / "artifact-owner.json")
        identity = _original_owner_identity(directory=directory, pin=pin, owner=owner)
        if self.expected_parent is not None and self.expected_parent != identity:
            message = "Original parent diagnostic identity changed"
            raise NativeError(message)
        history = self.admit_scope(directory, owner)
        case = self.admit_case(directory, owner)
        _original_creator(owner)
        members = _original_members(directory=directory, owner=owner, case=case)
        _original_context(
            directory=directory, history=history, manifest_version=self.manifest_version
        )
        _original_locks(descriptor=descriptor, history=history, owner=owner)
        return owner, members

    def parent(self, directory: Path, owner: dict[str, object]) -> Path | None:
        parent = owner.get("parent")
        if parent is None:
            identity = {
                "directory": owner.get("directory"),
                "pin": owner.get("pin"),
                "owner_token": owner.get("owner_token"),
            }
            if identity != self.scope:
                message = "Original shared run quota owner disappeared"
                raise NativeError(message)
            return None
        self.expected_parent = record(parent)
        parent_path = Path(text(self.expected_parent.get("directory")))
        if directory.parent != parent_path:
            message = "Original diagnostic parent scope changed"
            raise NativeError(message)
        return parent_path


def retention_registration(
    directory: Path,
) -> tuple[dict[str, object], dict[str, object]]:
    """Validate exact original owner/quota ancestry, entirely read-only.

    Schema1 never recorded these quota owners and cannot supply this authority.
    Missing, replaced or unreadable ancestors are not inferred from their paths.
    """
    from batocera_gow.runtime.integration_cases import MANIFEST_VERSION  # noqa: PLC0415 - regular build publishers do not need saved native contracts.

    current = directory.absolute()
    first: tuple[dict[str, object], dict[str, object]] | None = None
    ancestry = _RegistrationAncestry(manifest_version=MANIFEST_VERSION)
    for _depth in range(32):
        descriptor = open_directory(current)
        try:
            owner, members = ancestry.admit_owner(current, descriptor)
            if first is None:
                first = owner, members
            parent = ancestry.parent(current, owner)
            if parent is None:
                return first
            current = parent
        finally:
            os.close(descriptor)
    message = "Excessive original diagnostic quota ancestry"
    raise NativeError(message)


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


def _run_owner(publisher: "Artifacts") -> "Artifacts":
    owner = publisher
    while owner.parent is not None:
        owner = owner.parent
    return owner


def check_artifact_path(publisher: "Artifacts") -> None:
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
class _ArtifactQuota:
    """Shared reentrant lock and conservative unknown-byte case charge."""

    unassigned: int = 0
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False)
    _depth: int = field(default=0, init=False)

    @contextmanager
    def transaction(self, owner: "Artifacts") -> Iterator[None]:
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

    def _check_history(self, owner: "Artifacts") -> None:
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

    def charge(self, publisher: "Artifacts", count: int) -> None:
        owner = _run_owner(publisher)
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
    def uncharge(publisher: "Artifacts", count: int) -> None:
        owner = _run_owner(publisher)
        key = publisher.case_id or publisher.path.name
        owner.used -= count
        owner.case_used[key] = owner.case_used.get(key, 0) - count
        owner.history_used -= count


@dataclass
class _ArtifactRetention:
    """Original publication inventory and one foreground lock lifetime."""

    registered: bool = False
    members: dict[str, object] = field(default_factory=dict)
    registration: dict[str, object] | None = None
    foreground_descriptor: int = -1

    def inventory_bytes(self, pin: os.stat_result) -> bytes:
        return (
            json.dumps(
                {
                    "schema": RETENTION_MEMBERS_SCHEMA,
                    "owner_pin": [pin.st_dev, pin.st_ino],
                    "owner_token": record(self.registration).get("owner_token"),
                    "members": self.members,
                },
                sort_keys=True,
            ).encode()
            + b"\n"
        )

    def run_token(self) -> object:
        if self.registration is None:
            return None
        return record(self.registration.get("run_owner")).get("owner_token")

    def claim(self, publisher: "Artifacts") -> None:
        check_artifact_path(publisher)
        if self.foreground_descriptor >= 0:
            message = "Foreground evidence already has an active owner"
            raise NativeError(message)
        descriptor = self._open_foreground(publisher)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException:
            os.close(descriptor)
            raise
        self.foreground_descriptor = descriptor

    def _open_foreground(self, publisher: "Artifacts") -> int:
        if self.registered:
            descriptor = os.open(
                ".foreground-owner",
                os.O_RDWR | os.O_NOFOLLOW,
                dir_fd=publisher.descriptor,
            )
            info = os.fstat(descriptor)
            if record(self.registration).get("foreground_pin") != [
                info.st_dev,
                info.st_ino,
            ]:
                os.close(descriptor)
                message = "Original foreground owner lock changed"
                raise NativeError(message)
            return descriptor
        return os.open(
            ".foreground-owner",
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            mode=0o600,
            dir_fd=publisher.descriptor,
        )

    def release(self) -> None:
        if self.foreground_descriptor >= 0:
            os.close(self.foreground_descriptor)
            self.foreground_descriptor = -1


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
class _ArtifactAllocation:
    """Own the moving root descriptor until publisher allocation settles."""

    publisher: "Artifacts"
    parent_fd: int
    absolute: Path
    run_id: str

    def allocate(self) -> os.stat_result:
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


def _check_history_member(info: os.stat_result) -> None:
    if (
        info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))
    ):
        message = "Unsafe or foreign retained integration evidence"
        raise NativeError(message)


def _history_usage(publisher: "Artifacts") -> int:
    total = 0
    seen: set[tuple[int, int]] = set()
    for _root, directories, files, descriptor in os.fwalk(
        ".",
        dir_fd=publisher.history_descriptor,
        follow_symlinks=False,
        onerror=_unavailable,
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
class _ArtifactPublication:
    """One temporary file, its peak quota charge and promotion/cleanup."""

    publisher: "Artifacts"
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
        parts = _publication_parts(self.name, nested=self.nested)
        publisher = self.publisher
        check_artifact_path(publisher)
        owner = _run_owner(publisher)
        with publisher.quota.transaction(owner):
            self.target = publisher.descriptor
            self.temporary = "." + parts[-1] + "-" + uuid.uuid4().hex
            try:
                if owner.retention.registered:
                    _refresh_retention_usage(publisher, owner)
                else:
                    owner.history_used = _history_usage(publisher)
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

    def _remember(self, *, parts: tuple[str, ...], owner: "Artifacts") -> None:
        published = os.fstat(self.descriptor)
        ancestor: Artifacts | None = self.publisher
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
        ancestor: Artifacts | None = self.publisher
        while ancestor is not None:
            if ancestor.retention.registered and final != "retention-members.json":
                _ArtifactPublication(
                    publisher=ancestor,
                    name="retention-members.json",
                    chunks=(ancestor.retention.inventory_bytes(ancestor.pin),),
                    replace=True,
                ).run()
            ancestor = ancestor.parent


@dataclass
class _QuotaRegistry:
    """One original inventory and its exact case budget."""

    directory: Path
    members: dict[str, object]
    budget: str


def _case_quota_inventory(
    directory: Path, declaration: dict[str, object], parent_pin: os.stat_result
) -> dict[str, object]:
    try:
        inventory = _retention_record(directory / "retention-members.json")
    except NativeError:
        try:
            (directory / "retention-members.json").lstat()
        except FileNotFoundError:
            inventory = {}
        else:
            raise
    if inventory and (
        inventory.get("schema") != RETENTION_MEMBERS_SCHEMA
        or inventory.get("owner_pin") != [parent_pin.st_dev, parent_pin.st_ino]
        or inventory.get("owner_token") != declaration.get("owner_token")
    ):
        message = "Original case quota publication inventory changed"
        raise NativeError(message)
    return record(inventory.get("members", {}))


@dataclass
class _RunQuotaScan:
    """Account actual shared run/sibling bytes against original inventories."""

    publisher: "Artifacts"
    scope: dict[str, object]
    limits: dict[str, object]
    run: Path
    memory: dict[Path, dict[str, object]] = field(default_factory=dict, init=False)
    registries: list[_QuotaRegistry] = field(default_factory=list, init=False)
    used: int = field(default=0, init=False)
    unknown: int = field(default=0, init=False)
    cases: dict[str, int] = field(default_factory=dict, init=False)

    def admit_root(self, pin: os.stat_result, root: dict[str, object]) -> None:
        if (
            self.scope.get("pin") != [pin.st_dev, pin.st_ino]
            or root.get("schema") != RETENTION_OWNER_SCHEMA
            or root.get("owner_token") != self.scope.get("owner_token")
            or root.get("run_owner") != self.scope
            or root.get("parent") is not None
            or root.get("limits") != self.limits
            or root.get("history_root") != str(self.publisher.history_root)
            or root.get("quota_pin")
            != [
                os.fstat(self.publisher.quota_descriptor).st_dev,
                os.fstat(self.publisher.quota_descriptor).st_ino,
            ]
        ):
            message = "Original shared run quota ownership changed"
            raise NativeError(message)
        current: Artifacts | None = self.publisher
        while current is not None:
            self.memory[current.path] = current.retention.members
            current = current.parent

    def collect(self, descriptor: int) -> None:
        for relative, directories, names, parent_fd in os.fwalk(
            ".",
            dir_fd=descriptor,
            follow_symlinks=False,
            onerror=_unavailable,
        ):
            directory = self.run / relative
            while self.registries and not directory.is_relative_to(
                self.registries[-1].directory
            ):
                self.registries.pop()
            parent_pin = os.fstat(parent_fd)
            self._admit_directory(parent_pin)
            if "artifact-owner.json" in names:
                self._enter_owner(
                    directory=directory, parent_fd=parent_fd, parent_pin=parent_pin
                )
            for name in (*directories, *names):
                info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                self._charge_member(
                    path=directory / name, info=info, parent_pin=parent_pin
                )

    @staticmethod
    def _admit_directory(parent_pin: os.stat_result) -> None:
        if parent_pin.st_uid != os.getuid() or parent_pin.st_mode & 0o077:
            message = "Unsafe original run quota directory"
            raise NativeError(message)

    def _case_scope(
        self, directory: Path, parent_pin: os.stat_result
    ) -> tuple[dict[str, object], dict[str, object]]:
        declaration = _retention_record(directory / "artifact-owner.json")
        case = record(declaration.get("case_scope"))
        if (
            declaration.get("schema") != RETENTION_OWNER_SCHEMA
            or declaration.get("directory") != str(directory)
            or declaration.get("pin") != [parent_pin.st_dev, parent_pin.st_ino]
            or declaration.get("run_owner") != self.scope
            or declaration.get("limits") != self.limits
            or case.get("owner_token") != self.scope.get("owner_token")
            or not isinstance(case.get("key"), str)
            or not case.get("key")
        ):
            message = "Unknown or foreign original case quota owner"
            raise NativeError(message)
        return declaration, case

    def _enter_owner(
        self, directory: Path, parent_fd: int, parent_pin: os.stat_result
    ) -> None:
        declaration, case = self._case_scope(directory, parent_pin)
        members = self.memory.get(directory)
        if members is None:
            members = _case_quota_inventory(
                directory=directory, declaration=declaration, parent_pin=parent_pin
            )
        self.registries.append(
            _QuotaRegistry(
                directory=directory, members=members, budget=text(case.get("key"))
            )
        )
        marker = os.stat("artifact-owner.json", dir_fd=parent_fd, follow_symlinks=False)
        self._verify_marker(
            directory=directory, marker=marker, parent_pin=parent_pin, case=case
        )

    def _verify_marker(
        self,
        directory: Path,
        marker: os.stat_result,
        parent_pin: os.stat_result,
        case: dict[str, object],
    ) -> None:
        for registry in reversed(self.registries):
            relative = (
                (directory / "artifact-owner.json")
                .relative_to(registry.directory)
                .as_posix()
            )
            entry = record(registry.members.get(relative, {}))
            if (
                entry.get("file")
                == [
                    marker.st_dev,
                    marker.st_ino,
                    marker.st_size,
                    marker.st_mtime_ns,
                ]
                and entry.get("parent") == [parent_pin.st_dev, parent_pin.st_ino]
                and entry.get("budget") == case
            ):
                return
        message = "Original quota owner registration was replaced"
        raise NativeError(message)

    def _charge_member(
        self, path: Path, info: os.stat_result, parent_pin: os.stat_result
    ) -> None:
        if (
            info.st_uid != os.getuid()
            or info.st_mode & 0o077
            or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode))
        ):
            message = "Unsafe original run quota member"
            raise NativeError(message)
        if stat.S_ISDIR(info.st_mode):
            return
        if info.st_nlink != 1:
            message = "Linked original run quota member"
            raise NativeError(message)
        self.used += info.st_size
        key = self._member_budget(path=path, info=info, parent_pin=parent_pin)
        if key is None:
            self.unknown += info.st_size
        else:
            self.cases[key] = self.cases.get(key, 0) + info.st_size

    def _member_budget(
        self, path: Path, info: os.stat_result, parent_pin: os.stat_result
    ) -> str | None:
        for registry in reversed(self.registries):
            expected = record(
                registry.members.get(
                    path.relative_to(registry.directory).as_posix(), {}
                )
            )
            charge = record(expected.get("budget", {}))
            if (
                expected.get("file")
                == [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]
                and expected.get("parent") == [parent_pin.st_dev, parent_pin.st_ino]
                and charge.get("owner_token") == self.scope.get("owner_token")
                and isinstance(charge.get("key"), str)
                and charge.get("key")
            ):
                return text(charge.get("key"))
            if path.parent == registry.directory and path.name in (
                "retention-members.json",
                ".foreground-owner",
            ):
                return registry.budget
        return None


def _refresh_retention_usage(publisher: "Artifacts", owner: "Artifacts") -> None:
    registration = record(
        publisher.retention.registration or owner.retention.registration
    )
    scope = record(registration.get("run_owner"))
    run = Path(text(scope.get("directory")))
    descriptor = open_directory(run)
    try:
        pin = os.fstat(descriptor)
        root = _retention_record(run / "artifact-owner.json")
        scan = _RunQuotaScan(
            publisher=publisher,
            scope=scope,
            limits={
                name: getattr(publisher.limits, name)
                for name in ("artifact", "case", "run", "history")
            },
            run=run,
        )
        scan.admit_root(pin=pin, root=root)
        scan.collect(descriptor)
        owner.used = scan.used
        owner.case_used = scan.cases
        owner.quota.unassigned = scan.unknown
        owner.history_used = _history_usage(publisher)
    finally:
        os.close(descriptor)


def _reopen_artifact_directories(
    publisher: "Artifacts",
    owner: dict[str, object],
    directory: Path,
    history_root: Path,
) -> None:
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


class Artifacts:
    """Publish private evidence with shared peak-byte quotas and pinned paths.

    Atomic replacement charges old and new bytes until promotion. Failed
    temporary cleanup retains its actual bytes against subsequent writes.
    Closing a publisher releases descriptors, never retained evidence.
    """

    case_id: str | None
    descriptor: int
    history_root: Path
    quota: _ArtifactQuota
    path: Path
    pin: os.stat_result
    history_used: int

    def __init__(
        self,
        root: Path,
        run_id: str,
        *,
        limits: ArtifactLimits | None = None,
        parent: "Artifacts | None" = None,
        case_id: str | None = None,
    ) -> None:
        """Allocate exclusive owner-only evidence through pinned parents."""
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            message = "Invalid artifact run identity"
            raise NativeError(message)
        self.limits = limits if limits is not None else ArtifactLimits()
        self.parent = parent
        self.case_id = (
            parent.case_id if case_id is None and parent is not None else case_id
        )
        self.used = 0
        self.case_used: dict[str, int] = {}
        if parent is not None and (
            root.absolute() != parent.path
            or (limits is not None and limits != parent.limits)
        ):
            message = "Nested artifacts must share their parent's path and limits"
            raise NativeError(message)
        if parent is not None:
            self.limits = parent.limits
        absolute = root.absolute()
        if ".." in absolute.parts:
            message = "Artifact root must not traverse parent directories"
            raise NativeError(message)
        self.path = absolute / run_id
        self.history_root = parent.history_root if parent is not None else absolute
        self.history_used = 0
        self.quota = parent.quota if parent is not None else _ArtifactQuota()
        if parent is not None:
            check_artifact_path(parent)
            parent_fd = os.dup(parent.descriptor)
        else:
            parent_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        self.descriptor = -1
        self.history_descriptor = -1
        self.quota_descriptor = -1
        self.retention = _ArtifactRetention()
        self.pin = _ArtifactAllocation(
            publisher=self, parent_fd=parent_fd, absolute=absolute, run_id=run_id
        ).allocate()

    def put(self, name: str, data: bytes) -> None:
        """Publish complete fsynced original bytes exclusively."""
        self.put_stream(name, (data,))

    def replace(self, name: str, data: bytes) -> None:
        """Atomically update only mutable foreground context/progress records."""
        if name not in ("run-context.json", "progress.json"):
            message = "Only foreground context and progress may be replaced"
            raise NativeError(message)
        self._publish(name=name, chunks=(data,), replace=True)

    def replace_retention_outcome(self, data: bytes) -> None:
        """Replace only the unchanged originally published retirement outcome."""
        with self.retention_transaction():
            _owner, members = retention_registration(self.path)
            expected = members.get("retention-outcome.json")
            actual = retention_file_pin(self.path, "retention-outcome.json")
            if not isinstance(expected, dict) or actual != {
                "file": expected.get("file"),
                "parent": expected.get("parent"),
            }:
                message = "Retained diagnostic member changed or became unsafe"
                raise NativeError(message)
            self._publish(name="retention-outcome.json", chunks=(data,), replace=True)

    def put_stream(self, name: str, chunks: Iterable[bytes]) -> None:
        """Bound streaming publication without buffering the whole artifact."""
        self._publish(name=name, chunks=chunks, replace=False)

    def put_relative(self, name: str, data: bytes) -> None:
        """Admit an original fixture tree file through the same pinned quotas."""
        self._publish(name=name, chunks=(data,), replace=False, nested=True)

    @contextmanager
    def _quota(self) -> Iterator["Artifacts"]:
        owner = _run_owner(self)
        with self.quota.transaction(owner):
            yield owner

    def _publish(
        self,
        name: str,
        chunks: Iterable[bytes],
        *,
        replace: bool,
        nested: bool = False,
    ) -> None:
        _ArtifactPublication(
            publisher=self, name=name, chunks=chunks, replace=replace, nested=nested
        ).run()

    def published_binding(self, name: str) -> dict[str, object]:
        """Bind a case origin to its publication, not its current path occupant."""
        published = record(self.retention.members.get(name))
        current = retention_file_pin(self.path, name, exact_change=True)
        if any(current[key] != published[key] for key in ("file", "parent")):
            message = "Original case report changed before it could be bound"
            raise NativeError(message)
        return {"path": name, "pin": current}

    def register_retention_owner(self, creator: dict[str, object]) -> None:
        """Register a fresh publisher with its original shared quota identity."""
        if self.retention.registered:
            return
        check_artifact_path(self)
        if self.parent is not None and not self.parent.retention.registered:
            message = "Original parent diagnostic ownership is not registered"
            raise NativeError(message)
        token = uuid.uuid4().hex
        identity: dict[str, object] = {
            "directory": str(self.path),
            "pin": [self.pin.st_dev, self.pin.st_ino],
            "owner_token": token,
        }
        parent_identity: dict[str, object] | None = None
        run_owner = identity
        if self.parent is not None:
            parent_record = record(self.parent.retention.registration)
            parent_identity = {
                "directory": str(self.parent.path),
                "pin": [self.parent.pin.st_dev, self.parent.pin.st_ino],
                "owner_token": parent_record.get("owner_token"),
            }
            run_owner = record(parent_record.get("run_owner"))
        descriptor = os.open(
            ".foreground-owner",
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            mode=0o600,
            dir_fd=self.descriptor,
        )
        try:
            foreground = os.fstat(descriptor)
        finally:
            os.close(descriptor)
        history = os.fstat(self.history_descriptor)
        quota = os.fstat(self.quota_descriptor)
        self.retention.registration = {
            "schema": RETENTION_OWNER_SCHEMA,
            **identity,
            "parent": parent_identity,
            "run_owner": run_owner,
            "case_id": self.case_id,
            "case_scope": {
                "owner_token": run_owner.get("owner_token"),
                "key": self.case_id or self.path.name,
            },
            "history_root": str(self.history_root),
            "history_pin": [history.st_dev, history.st_ino],
            "quota_pin": [quota.st_dev, quota.st_ino],
            "foreground_pin": [foreground.st_dev, foreground.st_ino],
            "creator": creator,
            "limits": {
                name: getattr(self.limits, name)
                for name in ("artifact", "case", "run", "history")
            },
        }
        for value in self.retention.members.values():
            budget = record(record(value).get("budget"))
            if budget.get("owner_token") is None:
                budget["owner_token"] = run_owner.get("owner_token")
        self.put(
            "artifact-owner.json",
            json.dumps(self.retention.registration, sort_keys=True).encode() + b"\n",
        )
        self.retention.registered = True
        self._publish(
            name="retention-members.json",
            chunks=(self.retention.inventory_bytes(self.pin),),
            replace=True,
        )

    @classmethod
    def reopen_retention(cls, directory: Path) -> "Artifacts":
        """Effectfully reopen only original supported owner/quota registrations."""
        directory = directory.absolute()
        owner, members = retention_registration(directory)
        history_root = Path(text(owner.get("history_root")))
        raw_limits = record(owner.get("limits"))
        result = cls.__new__(cls)
        result.descriptor = -1
        result.history_descriptor = -1
        result.quota_descriptor = -1
        result.retention = _ArtifactRetention(
            registered=True, members=members, registration=owner
        )
        result.parent = None
        try:
            _reopen_artifact_directories(
                publisher=result,
                owner=owner,
                directory=directory,
                history_root=history_root,
            )
            result.limits = ArtifactLimits(
                artifact=cast("int", raw_limits["artifact"]),
                case=cast("int", raw_limits["case"]),
                run=cast("int", raw_limits["run"]),
                history=cast("int", raw_limits["history"]),
            )
            case_id = owner.get("case_id")
            result.case_id = case_id if isinstance(case_id, str) else None
            result.case_used = {}
            result.used = 0
            result.history_used = 0
            result.quota = _ArtifactQuota()
            result.refresh_retention_usage()
        except BaseException:
            result.close()
            raise
        else:
            return result

    @contextmanager
    def retention_transaction(self) -> Iterator[None]:
        """Serialize receipt publication/deletion with actual-byte admission."""
        with self._quota():
            yield

    def refresh_retention_usage(self) -> None:
        """Rescan original shared run/case budgets, never just a reopened leaf."""
        with self._quota() as owner:
            _refresh_retention_usage(self, owner)

    def retention_handles(self) -> tuple[int, ...]:
        """Expose only this actual active publisher's known ownership handles."""
        check_artifact_path(self)
        if self.retention.foreground_descriptor < 0:
            message = "Known active evidence publisher is not holding its owner lock"
            raise NativeError(message)
        return (
            self.descriptor,
            self.history_descriptor,
            self.quota_descriptor,
            self.retention.foreground_descriptor,
        )

    def claim_foreground(self) -> None:
        """Hold this invocation's real owner lock until settlement or owner close."""
        self.retention.claim(self)

    def release_foreground(self) -> None:
        """Release execution ownership without inventing a terminal outcome."""
        self.retention.release()

    def __enter__(self) -> Self:
        """Keep descriptor ownership explicit for nested case publication."""
        return self

    def __exit__(self, *_error: object) -> None:
        """Release this publisher without deleting original retained evidence."""
        self.close()

    def close(self) -> None:
        """Release the artifact descriptor without deleting retained evidence."""
        self.release_foreground()
        if self.descriptor >= 0:
            os.close(self.descriptor)
            self.descriptor = -1
        if self.parent is None:
            if self.quota_descriptor >= 0:
                os.close(self.quota_descriptor)
                self.quota_descriptor = -1
            if self.history_descriptor >= 0:
                os.close(self.history_descriptor)
                self.history_descriptor = -1


def retain_emergency_failure(
    *,
    primary_failure: Mapping[str, object],
    publication_failure: Mapping[str, object] | None,
    original_run: Path | None,
    last_context: Mapping[str, object],
    preparation: Mapping[str, object],
) -> Path:
    """Publish private original failures independently of an unsafe history.

    Callers supply bounded failure records and actually observed context. This
    creates no resource authority or retirement registration. Publication errors
    propagate so callers preserve the primary and secondary failures.
    """
    root = Path(tempfile.mkdtemp(prefix="gow-native-failure-", dir="/tmp"))
    with Artifacts(root, uuid.uuid4().hex) as retained:
        retained.put(
            "foreground-failure.json",
            json.dumps(
                {
                    "schema": 1,
                    "original_run": str(original_run)
                    if original_run is not None
                    else None,
                    "primary_failure": primary_failure,
                    "publication_failure": publication_failure,
                    "last_context": last_context,
                    "preparation": preparation,
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        return retained.path


def read_private_artifact(
    path: Path,
    maximum: int = 16 * 1024 * 1024,
    *,
    pin: Mapping[str, object] | None = None,
) -> bytes:
    """Read bounded owner-only evidence through no-follow pinned components.

    Args:
        path: Exact selected local artifact, never a directory scan.
        maximum: Maximum allowed bytes, including for retained real PNG evidence.
        pin: Optional original private publication identity.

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
            if pin is not None and (
                {**_file_pin(before, parent_info), "changed": before.st_ctime_ns} != pin
            ):
                msg = "Original private evidence artifact changed"
                raise NativeError(msg)
            data = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
            if len(data) > maximum or (
                before.st_ino,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            ) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                msg = "Reproduction record changed during read"
                raise NativeError(msg)
    except OSError as error:
        msg = "Private evidence artifact is unavailable or unreadable"
        raise NativeError(msg) from error
    else:
        return data
