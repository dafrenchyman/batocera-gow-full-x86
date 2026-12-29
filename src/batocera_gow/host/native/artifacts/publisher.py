"""Private evidence publisher and its shared resource lifetime."""

import json
import os
import re
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Self, cast

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.artifacts.allocation import (
    ArtifactAllocation,
    check_artifact_path,
    reopen_artifact_directories,
)
from batocera_gow.host.native.artifacts.inventory import refresh_retention_usage
from batocera_gow.host.native.artifacts.publication import ArtifactPublication
from batocera_gow.host.native.artifacts.quota import (
    ArtifactLimits,
    ArtifactQuota,
    run_owner,
)
from batocera_gow.host.native.artifacts.readers import retention_file_pin
from batocera_gow.host.native.artifacts.registration import (
    RETENTION_OWNER_SCHEMA,
    retention_registration,
)
from batocera_gow.host.native.artifacts.retention import ArtifactRetention

if TYPE_CHECKING:
    from batocera_gow.host.native.artifacts.contracts import ArtifactState


class Artifacts:
    """Publish private evidence with shared peak-byte quotas and pinned paths.

    Atomic replacement charges old and new bytes until promotion. Failed
    temporary cleanup retains its actual bytes against subsequent writes.
    Closing a publisher releases descriptors, never retained evidence.
    """

    case_id: str | None
    descriptor: int
    history_root: Path
    quota: ArtifactQuota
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
        self.quota = parent.quota if parent is not None else ArtifactQuota()
        if parent is not None:
            check_artifact_path(parent)
            parent_fd = os.dup(parent.descriptor)
        else:
            parent_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        self.descriptor = -1
        self.history_descriptor = -1
        self.quota_descriptor = -1
        self.retention = ArtifactRetention()
        self.pin = ArtifactAllocation(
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
    def _quota(self) -> Iterator["ArtifactState"]:
        owner = run_owner(self)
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
        ArtifactPublication(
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
        result.retention = ArtifactRetention(
            registered=True, members=members, registration=owner
        )
        result.parent = None
        try:
            reopen_artifact_directories(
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
            result.quota = ArtifactQuota()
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
            refresh_retention_usage(self, owner)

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
