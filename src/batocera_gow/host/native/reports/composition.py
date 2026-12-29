"""Compare explicit whole-case sources and their immutable context and private media."""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.saved_context import (
    compatible_context,
    saved_context,
)
from batocera_gow.host.native.reports.saved_contracts import (
    SavedReader,
    is_session_report,
    same_facts,
)
from batocera_gow.host.native.reports.saved_origins import (
    bound_case_row,
    read_bound_case_report,
    saved_case_origin,
)
from batocera_gow.host.native.reports.session_summary import PARENT_CASE_REPORT
from batocera_gow.host.qualification.admission import stock_inspection_scope
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection


def case_origin(
    path: Path,
    report: dict[str, object],
    identifier: str,
    *,
    read_current: Callable[[Path], dict[str, object]],
) -> Path:
    """Resolve the exact bound original with the caller's current reader."""
    bindings = report.get("report_evidence")
    if isinstance(bindings, dict):
        return saved_case_origin(
            root=path.parent,
            binding=record(bindings.get(identifier)),
            case_id=identifier,
            read_current=read_current,
        )
    return path


def _selected_media(path: Path, row: Mapping[str, object]) -> object:
    """Read retained selection metadata only, never the named private media."""
    if not text(row.get("case_id")).startswith("duckstation/"):
        return None
    files = record(record(row.get("evidence")).get("files"))
    reference = files.get("selection.json")
    if reference is None:
        legacy = text(row.get("legacy_name"))
        reference = files.get(legacy + "-selection.json")
    if reference is None:
        # Current emulator producers retain the private selection alongside
        # their allowlisted captures, under its original legacy filename.
        reference = text(row.get("legacy_name")) + "-selection.json"
    directory = retained_artifact_path(path.parent, row.get("artifact_directory"))
    return record(
        json.loads(read_private_artifact(retained_artifact_path(directory, reference)))
    )


@dataclass(frozen=True)
class CompositionSource:
    """Keep an explicit whole-run origin or its selected parent-input case."""

    owner: Path
    report: dict[str, object]
    case_id: str | None = None


def composition_source(path: Path, validation: SavedReader) -> CompositionSource:
    """Bind a direct parent case to its owning session before composition."""
    if path.name != PARENT_CASE_REPORT:
        return CompositionSource(path, validation.read(path))

    # Parent-input cases are direct children of the foreground session. Their
    # small case reports carry no independent run context or cleanup proof.
    owner = path.parent.parent / "session-report.json"
    workspace = validation.read(owner)
    if is_session_report(workspace):
        for identifier, value in record(workspace["report_evidence"]).items():
            binding = record(value)
            if (
                "path" in binding
                and retained_artifact_path(owner.parent, binding["path"]) == path
                and get_case(identifier).adapter == "parent-input"
            ):
                return CompositionSource(owner, workspace, identifier)
    message = "Explicit parent-input case is not bound to its owning session"
    raise NativeError(message)


def _require_compatible_stock_inspection(
    selection: ImageSelection,
    scopes: Sequence[tuple[tuple[str, ...], dict[str, object]]],
) -> None:
    """Allow a source to omit only stock files selected by other scenarios."""
    base, prefixes = stock_inspection_scope(selection, ())
    complete, _ = stock_inspection_scope(selection, ("all",))
    case_specific = {
        path
        for path in complete - base
        if not path.startswith("/etc/hotkeygen/")
        and not (path.startswith(prefixes) and path.endswith(".py"))
    }
    observed: dict[str, object] = {}
    message = "Saved stock dependency inventory differs"
    for _, inventory in scopes:
        for path, metadata in inventory.items():
            if path in observed and not same_facts(observed[path], metadata):
                raise NativeError(message)
            observed[path] = metadata
    for selectors, inventory in scopes:
        required, _ = stock_inspection_scope(selection, selectors)
        if observed.keys() - inventory.keys() - (case_specific - required):
            raise NativeError(message)


def _composition_scope(
    path: Path, *, session: bool
) -> tuple[dict[str, object], tuple[str, ...], dict[str, object]]:
    original = saved_context(path)
    context = compatible_context(original, session=session)
    configuration = record(context["configuration"])
    inventory = record(configuration.pop("inventory", None))
    context["configuration"] = configuration
    selectors = tuple(text(value) for value in sequence(original["selectors"]))
    return context, selectors, inventory


def offered_cases(
    *,
    sources: Sequence[CompositionSource],
    selection: ImageSelection,
    read_current: Callable[[Path], dict[str, object]],
) -> dict[str, tuple[Path, dict[str, object]]]:
    """Collect nonconflicting whole cases with matching immutable context/media."""
    scopes = {
        source.owner: _composition_scope(
            source.owner, session=is_session_report(source.report)
        )
        for source in sources
    }
    context = scopes[sources[0].owner][0]
    _require_compatible_stock_inspection(
        selection,
        [(selectors, inventory) for _, selectors, inventory in scopes.values()],
    )
    first = sources[0].report
    offered: dict[str, tuple[Path, dict[str, object]]] = {}
    paired_media: object = None
    for source in sources:
        path, report = source.owner, source.report
        if (
            report.get("image") != first.get("image")
            or report.get("build_id") != first.get("build_id")
            or ImageSelection.from_record(report) != selection
            or not same_facts(scopes[path][0], context)
        ):
            message = (
                "Saved integration image/build/selection or private context differs"
            )
            raise NativeError(message)
        for value in sequence(report.get("cases")):
            row = record(value)
            identifier = text(row.get("case_id"))
            if source.case_id is not None and identifier != source.case_id:
                continue
            if identifier in offered:
                message = "Duplicate or conflicting complete case origins"
                raise NativeError(message)
            offered[identifier] = (path, row)
            if identifier.startswith("duckstation/") and row.get("status") == "passed":
                origin = case_origin(
                    path=path,
                    report=report,
                    identifier=identifier,
                    read_current=read_current,
                )
                if is_session_report(report):
                    _, original = read_bound_case_report(
                        root=path.parent,
                        binding=record(record(report["report_evidence"])[identifier]),
                        case_id=identifier,
                        read_current=read_current,
                    )
                    row = bound_case_row(original, identifier)
                media = _selected_media(origin, row)
                if paired_media is not None and media != paired_media:
                    message = "Saved DuckStation private media constraints differ"
                    raise NativeError(message)
                paired_media = media
    return offered
