"""Restore original run and case byte charges from publication inventories."""

import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.artifacts.quota import history_usage, raise_scan_error
from batocera_gow.host.native.artifacts.readers import retention_record
from batocera_gow.host.native.artifacts.registration import (
    RETENTION_MEMBERS_SCHEMA,
    RETENTION_OWNER_SCHEMA,
)

if TYPE_CHECKING:
    from batocera_gow.host.native.artifacts.contracts import ArtifactState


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
        inventory = retention_record(directory / "retention-members.json")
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

    publisher: "ArtifactState"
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
        current: ArtifactState | None = self.publisher
        while current is not None:
            self.memory[current.path] = current.retention.members
            current = current.parent

    def collect(self, descriptor: int) -> None:
        for relative, directories, names, parent_fd in os.fwalk(
            ".",
            dir_fd=descriptor,
            follow_symlinks=False,
            onerror=raise_scan_error,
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
        declaration = retention_record(directory / "artifact-owner.json")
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


def refresh_retention_usage(publisher: "ArtifactState", owner: "ArtifactState") -> None:
    """Rescan the original shared run without resetting unknown-byte charges."""
    registration = record(
        publisher.retention.registration or owner.retention.registration
    )
    scope = record(registration.get("run_owner"))
    run = Path(text(scope.get("directory")))
    descriptor = open_directory(run)
    try:
        pin = os.fstat(descriptor)
        root = retention_record(run / "artifact-owner.json")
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
        owner.history_used = history_usage(publisher)
    finally:
        os.close(descriptor)
