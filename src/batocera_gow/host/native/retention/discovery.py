"""Bounded original evidence owners and explicit consumer-origin discovery."""

from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.reports.retirement_records import (
    read_retention_record,
    retention_member_path,
)

MAX_HISTORY_OWNERS = 4096


def _registered_evidence_owners(directory: Path) -> set[Path]:
    owners: set[Path] = set()
    for current in (directory, *directory.parents):
        marker = current / "artifact-owner.json"
        if not marker.exists() and not marker.is_symlink():
            continue
        owner = read_retention_record(marker)
        pin = current.lstat()
        if owner.get("directory") != str(current) or owner.get("pin") != [
            pin.st_dev,
            pin.st_ino,
        ]:
            # Copied history is not an owner; explicit source edges still apply.
            continue
        retention_registration(current)
        owners.add(current)
    return owners


def _bound_evidence_origins(
    directory: Path, bindings: Mapping[str, object]
) -> Iterator[Path]:
    for binding in bindings.values():
        entry = record(binding)
        if "retired_origin" in entry:
            yield Path(text(record(entry["retired_origin"]).get("report")))
        elif "path" in entry:
            yield retention_member_path(directory, entry["path"])


def _document_origins(directory: Path, document: Path) -> list[Path]:
    value = read_retention_record(document)
    pending: list[Path] = []
    for key in (
        "shared_run_report",
        "review_source_report",
        "original_session_path",
        "source_report",
    ):
        origin = value.get(key)
        if isinstance(origin, str):
            reference = Path(origin)
            if not reference.is_absolute() or ".." in reference.parts:
                message = "Evidence consumer origin is not an original absolute path"
                raise NativeError(message)
            pending.append(reference)
    composition = value.get("composition")
    if isinstance(composition, dict):
        pending.extend(
            Path(text(item)) for item in sequence(composition.get("from_runs"))
        )
    phases = value.get("phases")
    if isinstance(phases, dict):
        pending.extend(
            retention_member_path(directory, phase["evidence"])
            for phase in phases.values()
            if isinstance(phase, dict) and isinstance(phase.get("evidence"), str)
        )
    review = value.get("review_origin")
    if isinstance(review, dict) and isinstance(review.get("source_report"), str):
        pending.append(Path(text(review["source_report"])))
    bindings = value.get("report_evidence")
    if isinstance(bindings, dict):
        pending.extend(_bound_evidence_origins(directory, bindings))
    return pending


def evidence_owners(paths: Sequence[Path]) -> tuple[Path, ...]:
    """Discover bounded original owners and explicitly named evidence origins."""
    pending = list(paths)
    visited: set[Path] = set()
    owners: set[Path] = set()
    while pending:
        path = pending.pop().absolute()
        if path in visited:
            continue
        if len(visited) >= MAX_HISTORY_OWNERS:
            message = "Evidence consumer origin inventory exceeds its bound"
            raise NativeError(message)
        visited.add(path)
        directory = path if path.is_dir() else path.parent
        owners.update(_registered_evidence_owners(directory))
        documents = (directory / "run-context.json",) + (
            (path,) if path.is_file() and path.suffix == ".json" else ()
        )
        for document in documents:
            if document.exists():
                pending.extend(_document_origins(directory, document))
        pending.extend(
            candidate
            for name in ("report.json", "session-report.json")
            if (candidate := directory / name).exists() and candidate not in visited
        )
    return tuple(sorted(owners))
