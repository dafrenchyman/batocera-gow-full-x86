"""Resolve private causal replay inputs without opening media or launching actors."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.reports.saved_contracts import is_session_report
from batocera_gow.host.native.reports.saved_origins import read_bound_case_report
from batocera_gow.runtime.integration_cases import CaseDefinition
from batocera_gow.runtime.selection import ImageSelection


@dataclass(frozen=True)
class ReplayInput:
    """Keep a saved request separate from independently published consumption."""

    requested: dict[str, object]
    observed: dict[str, object] | None
    source: Path

    def private_record(self) -> dict[str, object]:
        """Describe original producer evidence without claiming current consumption."""
        return {
            "source": str(self.source),
            "original_requested": self.requested,
            "original_observed": self.observed,
            "comparison": (
                "prior-consumption-recorded"
                if self.observed is not None
                else "saved-request-unobserved"
            ),
        }


def _selection(path: Path) -> dict[str, object]:
    try:
        return record(json.loads(read_private_artifact(path, 1024 * 1024)))
    except (json.JSONDecodeError, UnicodeError, ValueError) as error:
        message = "replay-record-malformed"
        raise NativeError(message) from error


def _case_input(directory: Path, definition: CaseDefinition) -> ReplayInput:
    context = _selection(directory / "case-context.json")
    if context.get("case_id") != definition.id:
        message = "replay-case-mismatch"
        raise NativeError(message)
    name = definition.legacy_name
    requested_path = directory / (name + "-requested-selection.json")
    observed_path = directory / (name + "-observed-selection.json")
    # Absence alone is allowed. Unsafe existing paths still reach the private reader.
    requested = (
        _selection(requested_path)
        if requested_path.exists() or requested_path.is_symlink()
        else None
    )
    if requested is None:
        prepared_path = directory / (name + "-selection.json")
        if prepared_path.exists() or prepared_path.is_symlink():
            requested = _selection(prepared_path)
    observed = (
        _selection(observed_path)
        if observed_path.exists() or observed_path.is_symlink()
        else None
    )
    if requested is None and observed is None:
        message = "replay-selection-missing"
        raise NativeError(message)
    if requested is not None and observed is not None and requested != observed:
        message = "replay-request-consumption-mismatch"
        raise NativeError(message)
    return ReplayInput(
        requested=requested if requested is not None else observed or {},
        observed=observed,
        source=directory,
    )


def _reported_case_input(
    directory: Path,
    definition: CaseDefinition,
    rows: list[dict[str, object]],
    origins: dict[str, object] | None,
) -> ReplayInput:
    """Resolve a case relative to its original retained coordinator report."""
    case_root = directory
    case_rows = rows
    if origins is not None:
        origin, original_report = read_bound_case_report(
            root=directory,
            binding=record(origins.get(definition.id)),
            maximum=1024 * 1024,
            case_id=definition.id,
            read_current=validate_saved_run,
        )
        case_root = origin.parent
        case_rows = [record(row) for row in sequence(original_report.get("cases"))]
    matches = [
        row for row in case_rows if row.get("case_id", row.get("name")) == definition.id
    ]
    if len(matches) != 1:
        message = "replay-case-missing-or-ambiguous"
        raise NativeError(message)
    relative = Path(text(matches[0].get("artifact_directory")))
    if not relative.parts or relative.is_absolute() or ".." in relative.parts:
        message = "replay-case-path-unsafe"
        raise NativeError(message)
    return _case_input(case_root / relative, definition)


def load_replay(
    path: Path,
    definitions: Sequence[CaseDefinition],
    selection: ImageSelection,
) -> dict[str, ReplayInput]:
    """Resolve applicable emulator requests by canonical case ID.

    Only explicit case directories in the retained report are considered. Legacy
    selection.json files are preparation records, never proof of consumption.
    No directory scan, fallback selection or media metadata refresh is performed.
    """
    selected = [
        definition
        for definition in definitions
        if definition.probe == "emulator" and definition.applicable(selection)
    ]
    if not selected:
        message = "replay-no-media-case"
        raise NativeError(message)
    directory = (
        path.parent
        if path.name in ("report.json", "session-report.json", "case-context.json")
        else path
    )
    case_context = directory / "case-context.json"
    if case_context.exists() or case_context.is_symlink():
        if len(selected) != 1:
            message = "replay-ambiguous-case-input"
            raise NativeError(message)
        return {selected[0].id: _case_input(directory, selected[0])}
    report_path = directory / "report.json"
    session_path = directory / "session-report.json"
    if path.name == "session-report.json" or (
        not report_path.exists() and not report_path.is_symlink()
    ):
        report_path = session_path
    report = _selection(report_path)
    session = is_session_report(report)
    if not session and ("report_evidence" in report or report_path == session_path):
        message = "Unsupported current replay session contract"
        raise NativeError(message)
    origins = record(report.get("report_evidence")) if session else None
    rows = [record(row) for row in sequence(report.get("cases"))]
    result: dict[str, ReplayInput] = {}
    for definition in selected:
        result[definition.id] = _reported_case_input(
            directory=directory,
            definition=definition,
            rows=rows,
            origins=origins,
        )
    paired = [
        result[definition.id].requested
        for definition in selected
        if definition.legacy_name in ("psx-duckstation", "psx-duckstation-vulkan")
    ]
    if paired and any(request != paired[0] for request in paired[1:]):
        message = "replay-paired-disc-mismatch"
        raise NativeError(message)
    return result
