"""Pinned reconciliation records and effect-free settlement admission."""

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import (
    read_private_artifact,
    retention_file_pin,
)
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.recovery.origins import (
    context_paths,
    original_history_root,
    saved_boundary,
    staging_settled,
)

RECONCILIATION_SCHEMA = 1


RECONCILIATION_OWNER = "reconciliation-owner.json"


RECONCILIATION_REPORT = "reconciliation-report.json"


RECONCILIATION_CHECKPOINT = "reconciliation-resources.json"


RECONCILIATION_SETTLEMENT = "reconciliation-settlement.json"


RECONCILIATION_MEMBERS = (
    RECONCILIATION_OWNER,
    RECONCILIATION_REPORT,
    RECONCILIATION_CHECKPOINT,
)


def original_contexts(
    directory: Path, contexts: list[tuple[Path, dict[str, object]]]
) -> list[dict[str, object]]:
    """Project the original context identities and retained resource bindings."""
    return [
        {
            "path": path.relative_to(directory).as_posix(),
            "image": context.get("image"),
            "build_id": context.get("build_id"),
            "retention_originals": sequence(context.get("retention_originals", [])),
        }
        for path, context in contexts
    ]


def original_context_binding(
    path: Path, context: dict[str, object]
) -> dict[str, object]:
    """Pin the registered original context without adopting adjacent evidence."""
    owner, members = retention_registration(path.parent)
    published = record(members.get(path.name))
    pin = retention_file_pin(directory=path.parent, name=path.name, exact_change=True)
    if any(pin[key] != published.get(key) for key in ("file", "parent")) or (
        record(json.loads(read_private_artifact(path, pin=pin))) != context
    ):
        message = "Original reconciliation context changed"
        raise NativeError(message)
    return {"owner_token": owner["owner_token"], "pin": pin}


def _reconciliation_directory_pin(path: Path) -> list[int]:
    descriptor = open_directory(path)
    try:
        metadata = os.fstat(descriptor)
        if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            message = "Reconciliation evidence location is not private"
            raise NativeError(message)
        return identity(metadata)
    finally:
        os.close(descriptor)


def reconciliation_location(
    directory: Path, *, expected_pin: list[int] | None = None
) -> dict[str, object]:
    """Bind the private operation directory, history and foreground owner."""
    directory_pin = _reconciliation_directory_pin(directory)
    if expected_pin is not None and directory_pin != expected_pin:
        message = "Reconciliation publication directory changed"
        raise NativeError(message)
    return {
        "directory": str(directory),
        "directory_pin": directory_pin,
        "history_root": str(directory.parent),
        "history_pin": _reconciliation_directory_pin(directory.parent),
        "foreground_pin": retention_file_pin(
            directory=directory, name=".foreground-owner", exact_change=True
        ),
    }


def _reconciliation_origins(
    original: Path, owner: dict[str, object]
) -> list[tuple[Path, dict[str, object]]]:
    contexts = [
        (path, record(json.loads(read_private_artifact(path))))
        for path in context_paths(original)
    ]
    boundary = record(owner.get("boundary"))
    host_root = owner.get("host_root")
    original_history_root(contexts[0][1], original)
    if set(boundary) != {"target", "target_kind", "target_identity"} or (
        not isinstance(host_root, str) or not Path(host_root).is_absolute()
    ):
        message = "Reconciliation operation target boundary is unresolved"
        raise NativeError(message)
    for _path, context in contexts:
        saved_boundary(context=context, boundary=boundary, host_root=host_root)
    if owner.get("context_bindings") != [
        original_context_binding(path, context) for path, context in contexts
    ]:
        message = "Reconciliation operation lost its registered originals"
        raise NativeError(message)
    return contexts


def _settled_reconciliation_members(
    *,
    directory: Path,
    owner: dict[str, object],
    expected: list[dict[str, object]],
) -> bool:
    settlement_path = directory / RECONCILIATION_SETTLEMENT
    if not settlement_path.exists() and not settlement_path.is_symlink():
        return False
    settlement = record(json.loads(read_private_artifact(settlement_path)))
    members = record(settlement.get("members"))
    if (
        type(settlement.get("schema")) is not int
        or settlement.get("schema") != RECONCILIATION_SCHEMA
        or set(members) != set(RECONCILIATION_MEMBERS)
    ):
        message = "Invalid reconciliation settlement membership"
        raise NativeError(message)
    bound = {
        name: record(
            json.loads(
                read_private_artifact(directory / name, pin=record(members[name]))
            )
        )
        for name in RECONCILIATION_MEMBERS
    }
    report = bound[RECONCILIATION_REPORT]
    checkpoint = bound[RECONCILIATION_CHECKPOINT]
    boundary = record(owner["boundary"])
    resources = sequence(checkpoint.get("resources"))
    reported_resources = sequence(report.get("resources"))
    status = "cleaned" if owner["operation"] == "cleanup" else "collected"
    if (
        bound[RECONCILIATION_OWNER] != owner
        or report.get("schema") != RECONCILIATION_SCHEMA
        or report.get("status") != "completed"
        or report.get("acceptance_complete") is not False
        or report.get("test_execution_resumed") is not False
        or report.get("publication_failures") != []
        or report.get("artifact_directory") != str(directory)
        or report.get("target_kind") != boundary["target_kind"]
        or report.get("target_identity") != boundary["target_identity"]
        or checkpoint.get("schema") != RECONCILIATION_SCHEMA
        or checkpoint.get("phase") != "owned-resources-observed"
        or checkpoint.get("local_cleanup_started") is not False
        or checkpoint.get("original_contexts") != expected
        or reported_resources[: len(resources)] != resources
        or any(
            record(row).get("status") not in (status, "already-settled")
            for row in reported_resources
        )
        or any(
            value.get(key) != owner[key]
            for value in (report, checkpoint)
            for key in ("operation", "original_run")
        )
    ):
        message = "Reconciliation checkpoint or report differs from original binding"
        raise NativeError(message)
    return True


@dataclass(frozen=True)
class ReconciliationOperation:
    """Read-only view of the images and settlement of a validated operation."""

    original: Path
    operation: str
    images: tuple[object, ...]
    completed: bool
    originals_settled: bool


def reconciliation_operation(directory: Path) -> ReconciliationOperation | None:
    """Admit only maintained operation evidence bound to original registered runs.

    Missing ownership is not an operation. A registered operation without a
    settlement record is incomplete. Changed origins or control files refuse;
    callers must still inspect actual use before retiring any of its images.
    """
    directory = directory.absolute()
    path = directory / RECONCILIATION_OWNER
    if not path.exists() and not path.is_symlink():
        if any(
            member.exists() or member.is_symlink()
            for member in (
                directory / RECONCILIATION_REPORT,
                directory / RECONCILIATION_CHECKPOINT,
                directory / RECONCILIATION_SETTLEMENT,
            )
        ):
            message = "Reconciliation records have no original operation owner"
            raise NativeError(message)
        return None
    owner = record(json.loads(read_private_artifact(path)))
    location = reconciliation_location(directory)
    operation = text(owner.get("operation"))
    original = Path(text(owner.get("original_run")))
    if (
        type(owner.get("schema")) is not int
        or owner.get("schema") != RECONCILIATION_SCHEMA
        or re.fullmatch(r"[a-f0-9]{32}", directory.name) is None
        or operation not in ("collect", "cleanup")
        or not original.is_absolute()
        or ".." in original.parts
        or any(owner.get(key) != value for key, value in location.items())
        or any(
            member.exists() or member.is_symlink()
            for member in (
                directory / "run-context.json",
                directory / "artifact-owner.json",
            )
        )
    ):
        message = "Invalid or replaced reconciliation operation owner"
        raise NativeError(message)
    contexts = _reconciliation_origins(original, owner)
    return ReconciliationOperation(
        original=original,
        operation=operation,
        images=tuple(context.get("image") for _path, context in contexts),
        completed=_settled_reconciliation_members(
            directory=directory,
            owner=owner,
            expected=original_contexts(original, contexts),
        ),
        originals_settled=all(staging_settled(context) for _path, context in contexts),
    )
