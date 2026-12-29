"""Read-only validation of original artifact ownership and quota ancestry."""

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.artifacts.readers import (
    retention_file_pin,
    retention_record,
)

RETENTION_OWNER_SCHEMA = 2
RETENTION_MEMBERS_SCHEMA = 2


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
    membership = retention_record(directory / "retention-members.json")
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
    context = retention_record(directory / "run-context.json")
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
        owner = retention_record(directory / "artifact-owner.json")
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
