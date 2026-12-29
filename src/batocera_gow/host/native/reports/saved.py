"""Bounded read-only admission and explicit composition of original saved reports."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.composition import (
    case_origin,
    composition_source,
    offered_cases,
)
from batocera_gow.host.native.reports.retired import admit_retired_report
from batocera_gow.host.native.reports.review_origins import validate_review_origin
from batocera_gow.host.native.reports.saved_cases import SavedCases
from batocera_gow.host.native.reports.saved_context import (
    saved_context,
    saved_selection,
    validate_saved_context,
    validate_saved_target,
)
from batocera_gow.host.native.reports.saved_contracts import (
    MAX_COMPOSITION_ORIGINS,
    MAX_ORIGIN_DEPTH,
    MAX_SAVED_REPORTS,
    REPORT_SCHEMA,
    complete_inventory,
    is_session_report,
    same_facts,
)
from batocera_gow.host.native.reports.saved_origins import saved_report_path
from batocera_gow.host.native.reports.session_summary import (
    aggregate_status,
    session_case_summary,
)
from batocera_gow.host.native.reports.shared_proof import shared_proof
from batocera_gow.host.native.validation.structured_preservation import (
    assess_preservation,
)
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION, resolve_selectors
from batocera_gow.runtime.selection import ImageSelection


@dataclass
class SavedAdmission:
    """One bounded structural DFS and a separate shared-parent DFS per admission."""

    active: set[Path] = field(default_factory=set)
    reports: dict[Path, dict[str, object]] = field(default_factory=dict)
    proofs: dict[Path, list[dict[str, object]]] = field(default_factory=dict)
    session_failures: dict[Path, list[object]] = field(default_factory=dict)

    def read(self, path: Path, *, require_all: bool = False) -> dict[str, object]:
        """Reopen one original under bounded structural traversal."""
        path = path.absolute()
        if (
            path in self.active
            or len(self.active) >= MAX_ORIGIN_DEPTH
            or len(self.reports) >= MAX_SAVED_REPORTS
        ):
            message = "Cyclic or excessive saved integration origins"
            raise NativeError(message)
        cached = self.reports.get(path)
        if cached is not None:
            if require_all and cached.get("full_regression_gate") is not True:
                message = (
                    "Saved integration report does not cover the complete inventory"
                )
                raise NativeError(message)
            return cached
        self.active.add(path)
        try:
            report = _validate_saved_run(
                path=path, require_all=require_all, validation=self
            )
            self.reports[path] = report
            return report
        finally:
            self.active.remove(path)

    def shared(
        self, path: Path, *, parents: frozenset[Path] = frozenset()
    ) -> list[dict[str, object]]:
        """Reopen original shared proof with its separate parent traversal."""
        path = path.absolute()
        if "composition" in self.read(path):
            self.proofs[path] = []
            return []
        if path in parents or len(parents) >= MAX_ORIGIN_DEPTH:
            message = "Cyclic or excessive saved shared-run parents"
            raise NativeError(message)
        if path not in self.proofs:
            report = self.read(path)
            self.proofs[path] = shared_proof(
                path=path, report=report, validation=self, parents=parents | {path}
            )
        return self.proofs[path]

    def admit_shared(self) -> list[dict[str, object]]:
        # A parent owns children structurally; a child's shared-parent pointer is
        # not a structural cycle. Only parent-to-parent DFS edges detect cycles.
        """Admit shared proof for every encountered complete original."""
        while any(path not in self.proofs for path in self.reports):
            for path in tuple(self.reports):
                self.shared(path)
        return [assessment for proof in self.proofs.values() for assessment in proof]


def validate_saved_run(path: Path, *, require_all: bool = False) -> dict[str, object]:
    """Validate complete original cases and all applicable original shared proof."""
    validation = SavedAdmission()
    report = validation.read(path, require_all=require_all)
    validation.admit_shared()
    return report


def _saved_composition(
    report: dict[str, object], *, require_all: bool, validation: SavedAdmission
) -> dict[str, object]:
    """Recompute the declared original inputs rather than trust aggregate fields."""
    binding = record(report.get("composition"))
    paths = tuple(Path(text(value)) for value in sequence(binding.get("from_runs")))
    requested = tuple(text(value) for value in sequence(binding.get("require")))
    if (
        not paths
        or len(paths) > MAX_COMPOSITION_ORIGINS
        or any(not origin.is_absolute() for origin in paths)
    ):
        message = "Invalid explicit saved composition origins"
        raise NativeError(message)
    recomputed = compose_saved_runs(
        paths=paths, require=requested, _validation=validation
    )
    if assess_preservation(report, recomputed).get("equivalent") is not True:
        message = "Saved composition differs from its complete original cases"
        raise NativeError(message)
    if require_all and recomputed.get("full_regression_gate") is not True:
        message = "Saved integration report does not cover the complete inventory"
        raise NativeError(message)
    return recomputed


def _validate_saved_run(
    path: Path, *, require_all: bool, validation: SavedAdmission
) -> dict[str, object]:
    """Reopen original evidence without replaying effects or promoting partial runs.

    Historical schemas remain historical. Current consumers require this exact
    manifest and settled context; a bare pass flag is not reusable acceptance.
    """
    report = record(json.loads(read_private_artifact(path)))
    if "reports" in report or (
        (
            "report_evidence" in report
            or "session_schema" in report
            or path.name == "session-report.json"
        )
        and not is_session_report(report)
    ):
        message = "Unsupported current integration session contract"
        raise NativeError(message)
    if "composition" in report:
        return _saved_composition(
            report=report, require_all=require_all, validation=validation
        )
    selection = saved_selection(report)
    context = saved_context(path)
    configuration = validate_saved_context(
        context=context, report=report, selection=selection
    )
    validate_saved_target(context, configuration)
    selectors = tuple(text(item) for item in sequence(context.get("selectors")))
    declarations = [case.record(selection) for case in resolve_selectors(selectors)]
    if not same_facts(context.get("inventory"), declarations):
        message = "Saved integration case contracts differ from committed inventory"
        raise NativeError(message)
    retired = admit_retired_report(path=path, report=report, context=context)
    if retired is not None:
        retired_rows = [record(row) for row in sequence(retired.get("cases"))]
        complete = complete_inventory(retired_rows, selection)
        if require_all and not complete:
            message = "Saved integration report does not cover the complete inventory"
            raise NativeError(message)
        return retired
    validate_review_origin(
        path=path,
        report=report,
        selection=selection,
        configuration=configuration,
        validation=validation,
    )
    admitted = SavedCases(
        path=path,
        report=report,
        context=context,
        selection=selection,
        validation=validation,
    ).read()
    status = aggregate_status(admitted)
    complete = complete_inventory(admitted, selection)
    if status != report.get("status") or report.get("acceptance_complete") is not (
        status == "passed"
    ):
        message = "Saved integration disposition contradicts original evidence"
        raise NativeError(message)
    if is_session_report(report) and (
        report.get("full_regression_gate") is not (status == "passed" and complete)
        or report.get("packaged_acceptance") is not (status == "passed")
        or (
            status in ("passed", "visual review pending")
            and report.get("evidence_complete") is not True
        )
    ):
        message = "Saved session gates contradict original evidence"
        raise NativeError(message)
    if is_session_report(report):
        validation.session_failures[path] = [
            row.get("original_failure") for row in admitted
        ]
    if require_all and not complete:
        message = "Saved integration report does not cover the complete inventory"
        raise NativeError(message)
    return report


def compose_saved_runs(
    paths: Sequence[Path],
    *,
    require: Sequence[str] = ("all",),
    _validation: SavedAdmission | None = None,
) -> dict[str, object]:
    """Admit explicit whole cases for one immutable packaged context, read-only.

    Returns case outcomes and explicit original paths without embedding reports.
    Missing, pending or failed cases remain nonpassing. Unsafe or conflicting
    originals and incompatible shared context refuse.
    """
    if not paths or not require:
        message = "Explicit run origins and required selectors are required"
        raise NativeError(message)
    origins = [saved_report_path(path) for path in paths]
    if len(set(origins)) != len(origins):
        message = "Duplicate explicit saved run origin"
        raise NativeError(message)
    if any(
        "composition" in record(json.loads(read_private_artifact(path)))
        for path in origins
    ):
        message = "Select original case/run reports, not a composed aggregate"
        raise NativeError(message)
    validation = _validation if _validation is not None else SavedAdmission()
    sources = [composition_source(path, validation) for path in origins]
    assessments = validation.admit_shared()
    first = sources[0].report
    selection = ImageSelection.from_record(first)
    required = resolve_selectors(require)
    offered = offered_cases(
        sources=sources, selection=selection, read_current=validate_saved_run
    )
    rows: list[dict[str, object]] = []
    case_origins: dict[str, object] = {}
    for definition in required:
        candidate = offered.get(definition.id)
        if candidate is None:
            rows.append(
                {
                    "case_id": definition.id,
                    "status": (
                        "not-run"
                        if definition.applicable(selection)
                        else "inapplicable"
                    ),
                    "behavior": "not-run",
                    "diagnostics": "not-due",
                }
            )
            continue
        path, row = candidate
        rows.append(session_case_summary(row))
        original_report = validation.read(path)
        if is_session_report(original_report) and row.get("status") in (
            "inapplicable",
            "not-run",
        ):
            continue
        original = case_origin(
            path=path,
            report=original_report,
            identifier=definition.id,
            read_current=validate_saved_run,
        )
        case_origins[definition.id] = {
            "run": str(path),
            "case_report": str(original),
        }
    status = aggregate_status(rows)
    complete = complete_inventory(rows, selection)
    return {
        "schema": REPORT_SCHEMA,
        "manifest_version": MANIFEST_VERSION,
        "image": first["image"],
        "build_id": first["build_id"],
        **selection.record(),
        "mode": "packaged",
        "debug": first.get("debug"),
        "status": status,
        "composition": {
            "from_runs": [str(path) for path in origins],
            "require": list(require),
        },
        "cases": rows,
        "required_selectors": list(require),
        "case_origins": case_origins,
        "preservation_assessments": assessments,
        "acceptance_complete": status == "passed",
        "full_regression_gate": status == "passed" and complete,
        "cleanup_complete": True,
        "evidence_complete": all(row.get("diagnostics") != "failed" for row in rows),
    }
