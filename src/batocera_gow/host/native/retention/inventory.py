"""Pinned original retirement inventory and descriptor-relative member removal."""

import os
import stat
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.reports.retirement_records import (
    read_retention_record,
    read_retirement_receipt,
    retention_equivalent,
    retention_member_path,
    verify_retention_member,
)

_RECEIPTS = frozenset(
    {
        "artifact-owner.json",
        "retention-completion.json",
        "retention-intent.json",
        "retention-members.json",
        "retention-outcome.json",
        "run-context.json",
        "progress.json",
        "report.json",
        "parent-case-report.json",
        "session-report.json",
        "original-report.json",
        "original-session-report.json",
        "original-run-context.json",
        "visual-review.json",
        "qualification-report.json",
        "original-qualification-report.json",
        "preservation-reuse.json",
        "packaged-check.json",
        "saved-native-composition.json",
        "retention-original-failure.json",
        "reconciliation-report.json",
        "reconciliation-resources.json",
    }
)


def _unavailable(error: OSError) -> None:
    raise error


def _safe_inventory_members(descriptor: int, names: Sequence[str]) -> None:
    for name in names:
        metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        if (
            metadata.st_uid != os.getuid()
            or metadata.st_mode & 0o077
            or not (stat.S_ISREG(metadata.st_mode) or stat.S_ISDIR(metadata.st_mode))
        ):
            message = "Unsafe or foreign diagnostic retirement member"
            raise NativeError(message)
        if stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1:
            message = "Linked diagnostic retirement member refused"
            raise NativeError(message)


def _nested_retired_owner(directory: Path, child: Path) -> bool:
    marker = child / "artifact-owner.json"
    try:
        child_owner = read_retention_record(marker)
    except NativeError:
        try:
            marker.lstat()
        except FileNotFoundError:
            return False
        raise
    child_pin = child.lstat()
    history_root = Path(text(child_owner.get("history_root")))
    outer_history = Path(
        text(
            read_retention_record(directory / "artifact-owner.json").get("history_root")
        )
    )
    if not child.is_relative_to(history_root) or not history_root.is_relative_to(
        outer_history
    ):
        message = "Nested diagnostic owner history escapes its original scope"
        raise NativeError(message)
    history = open_directory(history_root)
    try:
        history_pin = os.fstat(history)
    finally:
        os.close(history)
    if (
        child_owner.get("directory") != str(child)
        or child_owner.get("pin") != [child_pin.st_dev, child_pin.st_ino]
        or child_owner.get("history_pin") != [history_pin.st_dev, history_pin.st_ino]
        or read_retirement_receipt(child) is None
    ):
        message = "Nested registered evidence must settle retention first"
        raise NativeError(message)
    return True


def _inventory_member_pin(descriptor: int, name: str) -> dict[str, object]:
    metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
    parent_pin = os.fstat(descriptor)
    return {
        "file": [
            metadata.st_dev,
            metadata.st_ino,
            metadata.st_size,
            metadata.st_mtime_ns,
        ],
        "parent": [parent_pin.st_dev, parent_pin.st_ino],
    }


def retirement_inventory(
    directory: Path, *, missing_allowed: frozenset[str] = frozenset()
) -> tuple[dict[str, object], tuple[str, ...]]:
    """Inventory exact safe original members and already-settled nested owners."""
    _owner, members = retention_registration(directory)
    files: dict[str, object] = {}
    children: list[str] = []
    root = open_directory(directory)
    try:
        for parent, directories, names, descriptor in os.fwalk(
            ".", dir_fd=root, follow_symlinks=False, onerror=_unavailable
        ):
            _safe_inventory_members(descriptor, (*directories, *names))
            for name in tuple(directories):
                child = directory / parent / name
                if _nested_retired_owner(directory, child):
                    directories.remove(name)
                    children.append(child.relative_to(directory).as_posix())
            for name in names:
                relative = (Path(parent) / name).as_posix().removeprefix("./")
                if name not in {
                    "retention-members.json",
                    ".foreground-owner",
                    "retention-completion.json",
                    "retention-intent.json",
                    "retention-outcome.json",
                }:
                    expected = _inventory_member_pin(descriptor, name)
                    declared = record(members.get(relative, {}))
                    if not retention_equivalent(
                        {
                            "file": declared.get("file"),
                            "parent": declared.get("parent"),
                        },
                        expected,
                    ):
                        message = "Unknown or changed diagnostic publication member"
                        raise NativeError(message)
                if (
                    name in _RECEIPTS
                    or name.startswith(".")
                    or name.endswith(("-selection.json", "-qualification.json"))
                ):
                    continue
                files[relative] = _inventory_member_pin(descriptor, name)
    finally:
        os.close(root)
    for name, member_pin in members.items():
        if name in missing_allowed or any(
            Path(name).is_relative_to(child) for child in children
        ):
            continue
        verify_retention_member(directory, name, member_pin)
    return dict(sorted(files.items())), tuple(sorted(children))


def unlink_retirement_member(directory: Path, name: str, pin: object) -> None:
    """Unlink one unchanged original member and fsync its actual parent."""
    path = retention_member_path(directory, name)
    parent = open_directory(path.parent)
    try:
        metadata = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        expected = record(pin)
        parent_pin = os.fstat(parent)
        if (
            [parent_pin.st_dev, parent_pin.st_ino] != expected.get("parent")
            or [
                metadata.st_dev,
                metadata.st_ino,
                metadata.st_size,
                metadata.st_mtime_ns,
            ]
            != expected.get("file")
            or not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or metadata.st_mode & 0o077
            or metadata.st_nlink != 1
        ):
            message = "Diagnostic artifact replaced before retirement"
            raise NativeError(message)
        os.unlink(path.name, dir_fd=parent)
        os.fsync(parent)
    finally:
        os.close(parent)
