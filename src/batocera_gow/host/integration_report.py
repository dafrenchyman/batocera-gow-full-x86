"""Read-only admission of current complete foreground reports and their origins."""

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import groupby, pairwise
from pathlib import Path

from batocera_gow.host.audio_health import (
    AudioObservationError,
    PulseSample,
    assess_preservation,
    require_pulse_case_preservation,
)
from batocera_gow.host.integration_evidence import retained_artifact_path
from batocera_gow.host.integration_results import (
    PARENT_CASE_REPORT,
    SESSION_SCHEMA,
    aggregate_status,
    reduce_case,
    session_case_summary,
)
from batocera_gow.host.integration_retention import (
    admit_retired_report,
    admitted_shared_proof,
)
from batocera_gow.host.native_artifacts import read_private_artifact
from batocera_gow.host.native_freshness import stock_inspection_scope
from batocera_gow.host.native_remote import (
    NativeError,
    open_directory,
    record,
    sequence,
    text,
)
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    get_case,
    resolve_selectors,
)
from batocera_gow.runtime.selection import ImageSelection

_REPORT_SCHEMA = 3
_CONTEXT_SCHEMA = 2
_ORIGIN_SCHEMA = 1
_MAX_ORIGIN_DEPTH = 32
_MAX_SAVED_REPORTS = 4096
_MAX_COMPOSITION_ORIGINS = 128
_MAX_REVIEW_CAPTURES = 128
_MIN_HEALTH_OBSERVATIONS = 2


@dataclass
class _SavedValidation:
    """One bounded structural DFS and a separate shared-parent DFS per admission."""

    active: set[Path] = field(default_factory=set)
    reports: dict[Path, dict[str, object]] = field(default_factory=dict)
    proofs: dict[Path, list[dict[str, object]]] = field(default_factory=dict)
    session_failures: dict[Path, list[object]] = field(default_factory=dict)

    def read(self, path: Path, *, require_all: bool = False) -> dict[str, object]:
        path = path.absolute()
        if (
            path in self.active
            or len(self.active) >= _MAX_ORIGIN_DEPTH
            or len(self.reports) >= _MAX_SAVED_REPORTS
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
        path = path.absolute()
        if "composition" in self.read(path):
            self.proofs[path] = []
            return []
        if path in parents or len(parents) >= _MAX_ORIGIN_DEPTH:
            message = "Cyclic or excessive saved shared-run parents"
            raise NativeError(message)
        if path not in self.proofs:
            report = self.read(path)
            self.proofs[path] = _shared_proof(
                path=path, report=report, validation=self, parents=parents | {path}
            )
        return self.proofs[path]

    def admit_shared(self) -> list[dict[str, object]]:
        # A parent owns children structurally; a child's shared-parent pointer is
        # not a structural cycle. Only parent-to-parent DFS edges detect cycles.
        while any(path not in self.proofs for path in self.reports):
            for path in tuple(self.reports):
                self.shared(path)
        return [assessment for proof in self.proofs.values() for assessment in proof]


def validate_saved_run(path: Path, *, require_all: bool = False) -> dict[str, object]:
    """Validate complete original cases and all applicable original shared proof."""
    validation = _SavedValidation()
    report = validation.read(path, require_all=require_all)
    validation.admit_shared()
    return report


def is_session_report(report: Mapping[str, object]) -> bool:
    """Distinguish the current session index from whole-case originals."""
    version = report.get("session_schema")
    return type(version) is int and version == SESSION_SCHEMA


def _relative(root: Path, value: object) -> Path:
    return retained_artifact_path(root, value)


def saved_case_origin(
    *,
    root: Path,
    binding: Mapping[str, object],
    case_id: str,
    validation: _SavedValidation | None = None,
) -> Path:
    """Resolve one original relative case or exact validated retired owner.

    External origins are permitted only by this versioned prior-completion
    contract. They are never filesystem aliases, copied owner registrations or
    replacement lifecycle rows.
    """
    if "retired_origin" not in binding:
        if set(binding) != {"path", "pin"}:
            message = "Original session case has no private publication pin"
            raise NativeError(message)
        return _relative(root, binding.get("path"))
    if set(binding) != {"retired_origin"}:
        message = "Ambiguous retained case origin binding"
        raise NativeError(message)
    origin = record(binding.get("retired_origin"))
    if (
        set(origin) != {"schema", "report", "case_id"}
        or type(origin.get("schema")) is not int
        or origin.get("schema") != _ORIGIN_SCHEMA
        or origin.get("case_id") != case_id
    ):
        message = "Unsupported retained case origin binding"
        raise NativeError(message)
    path = Path(text(origin.get("report")))
    if not path.is_absolute() or ".." in path.parts:
        message = "Retained case origin must identify its exact original owner"
        raise NativeError(message)
    report = (
        validation.read(path) if validation is not None else validate_saved_run(path)
    )
    if admit_retired_report(path=path, report=report, context=_context(path)) is None:
        message = "External case origin has no validated prior completion"
        raise NativeError(message)
    if not any(
        record(row).get("case_id") == case_id for row in sequence(report.get("cases"))
    ):
        message = "Retained case origin does not contain the whole selected case"
        raise NativeError(message)
    return path


def read_bound_case_report(
    *,
    root: Path,
    binding: Mapping[str, object],
    case_id: str,
    maximum: int = 16 * 1024**2,
    validation: _SavedValidation | None = None,
) -> tuple[Path, dict[str, object]]:
    """Reopen one bounded original, without trusting a replacement at its path."""
    origin = saved_case_origin(
        root=root, binding=binding, case_id=case_id, validation=validation
    )
    pin = record(binding.get("pin")) if "path" in binding else None
    return origin, record(json.loads(read_private_artifact(origin, maximum, pin=pin)))


def bound_case_row(report: Mapping[str, object], identifier: str) -> dict[str, object]:
    """Require the original to identify exactly the bound whole case."""
    rows = sequence(report.get("cases"))
    if len(rows) == 1:
        row = record(rows[0])
        if row.get("case_id") == identifier:
            return row
    message = "Original session binding does not identify its whole case"
    raise NativeError(message)


def _saved_composition(
    report: dict[str, object], *, require_all: bool, validation: _SavedValidation
) -> dict[str, object]:
    """Recompute the declared original inputs rather than trust aggregate fields."""
    binding = record(report.get("composition"))
    paths = tuple(Path(text(value)) for value in sequence(binding.get("from_runs")))
    requested = tuple(text(value) for value in sequence(binding.get("require")))
    if (
        not paths
        or len(paths) > _MAX_COMPOSITION_ORIGINS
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


def _saved_selection(report: Mapping[str, object]) -> ImageSelection:
    """Require the current packaged report contract and immutable image identity."""
    if (
        type(report.get("schema")) is not int
        or report.get("schema") != _REPORT_SCHEMA
        or type(report.get("manifest_version")) is not int
        or report.get("manifest_version") != MANIFEST_VERSION
        or report.get("mode") != "packaged"
    ):
        message = "Unsupported current integration report contract"
        raise NativeError(message)
    selection = ImageSelection.from_record(report)
    if (
        not isinstance(report.get("image"), str)
        or re.fullmatch(r"sha256:[a-f0-9]{64}", text(report.get("image"))) is None
        or not isinstance(report.get("build_id"), str)
        or re.fullmatch(r"[a-f0-9]{32}", text(report.get("build_id"))) is None
    ):
        message = "Saved integration image/build origin is absent"
        raise NativeError(message)
    return selection


def _validate_saved_context(
    context: Mapping[str, object],
    report: Mapping[str, object],
    selection: ImageSelection,
) -> dict[str, object]:
    """Require settled original execution and unchanged packaged configuration."""
    if (
        context.get("status") in (None, "running")
        or context.get("status") != report.get("status")
        or context.get("image") != report.get("image")
        or context.get("build_id") != report.get("build_id")
        or context.get("cleanup_complete") is not True
        or report.get("cleanup_complete") is not True
        or report.get("experimental_overlay")
        or report.get("session_error")
        or type(context.get("schema")) is not int
        or context.get("schema") != _CONTEXT_SCHEMA
        or type(context.get("manifest_version")) is not int
        or context.get("manifest_version") != MANIFEST_VERSION
        or not _same(context.get("selection"), selection.record())
    ):
        message = "Foreground integration context is incomplete or contradictory"
        raise NativeError(message)
    configuration = record(context.get("configuration"))
    if (
        context.get("mode") != "packaged"
        or configuration.get("execution_mode") != "packaged"
        or configuration.get("development_snapshot") is not None
        or configuration.get("development_mounts") != []
        or report.get("development_snapshot") is not None
        or configuration.get("image") != report.get("image")
        or configuration.get("build_id") != report.get("build_id")
        or ImageSelection.from_record(configuration) != selection
    ):
        message = "Saved integration packaged context or overrides differ"
        raise NativeError(message)
    return configuration


def _validate_saved_target(
    context: Mapping[str, object], configuration: Mapping[str, object]
) -> None:
    """Bind target identity to its original local machine or explicit SSH target."""
    kind, target = context.get("target_kind"), context.get("target")
    if any(
        key not in context or key not in configuration
        for key in ("target_kind", "target", "target_identity")
    ):
        message = "Saved target-complete identity fields are absent"
        raise NativeError(message)
    target_identity = context.get("target_identity")
    if (
        kind not in ("ssh", "local")
        or not isinstance(target, str)
        or not target
        or (kind == "ssh" and target_identity is not None)
        or (
            kind == "local"
            and (
                target != "local"
                or not isinstance(target_identity, dict)
                or set(target_identity) != {"machine_id"}
                or not isinstance(target_identity.get("machine_id"), str)
                or re.fullmatch(
                    r"[a-f0-9]{32}", text(target_identity.get("machine_id"))
                )
                is None
            )
        )
        or configuration.get("target_kind") != kind
        or configuration.get("target") != target
        or not _same(configuration.get("target_identity"), target_identity)
        or "local_namespace" not in configuration
    ):
        message = "Saved target-complete context is absent or contradictory"
        raise NativeError(message)


def _complete_inventory(
    rows: Sequence[Mapping[str, object]], selection: ImageSelection
) -> bool:
    required = {
        case.id for case in resolve_selectors(("all",)) if case.applicable(selection)
    }
    complete = {
        text(row.get("case_id")) for row in rows if row.get("status") == "passed"
    }
    return complete == required


@dataclass
class _SavedCases:
    """Admit canonical rows against their containing run and whole-case origins."""

    path: Path
    report: dict[str, object]
    context: dict[str, object]
    selection: ImageSelection
    validation: _SavedValidation

    def read(self) -> list[dict[str, object]]:
        rows = [record(value) for value in sequence(self.report.get("cases"))]
        identifiers = [text(row.get("case_id")) for row in rows]
        if len(identifiers) != len(set(identifiers)):
            message = "Duplicate integration case origins"
            raise NativeError(message)
        committed = [
            text(record(value).get("id"))
            for value in sequence(self.context.get("inventory"))
        ]
        if identifiers != committed:
            message = "Saved integration inventory differs from committed selection"
            raise NativeError(message)
        if is_session_report(self.report):
            return self.session(rows)
        return [self.reduce(row) for row in rows]

    def parent(
        self,
        *,
        identifier: str,
        original: dict[str, object],
        origin: Path,
        row: dict[str, object],
    ) -> None:
        raw = record(original.get("parent_origin"))
        if (
            origin.name != PARENT_CASE_REPORT
            or raw.get("path") != "parent-input-report.json"
        ):
            message = "Original parent case binding differs"
            raise NativeError(message)
        retained = record(
            json.loads(
                read_private_artifact(
                    _relative(origin.parent, raw["path"]), pin=record(raw.get("pin"))
                )
            )
        )
        if (
            row.get("image") != self.report.get("image")
            or row.get("build_id") != self.report.get("build_id")
            or row.get("behavior") != retained.get("status")
            or retained.get("cleanup_complete") is not True
        ):
            message = "Original parent case origin or behavior differs"
            raise NativeError(message)
        reduced = reduce_case(
            definition=get_case(identifier),
            row=row,
            selection=self.selection,
            directory=origin.parent,
        )
        if reduced.get("status") != row.get("status") or reduced.get(
            "diagnostics"
        ) != row.get("diagnostics"):
            message = "Retained parent case contract is unavailable"
            raise NativeError(message)

    def coordinator(self, origin: Path, original: dict[str, object]) -> None:
        checked = self.validation.read(origin)
        if not _same(checked, original):
            message = "Original coordinator report changed during admission"
            raise NativeError(message)
        if (
            checked.get("image") != self.report.get("image")
            or checked.get("build_id") != self.report.get("build_id")
            or ImageSelection.from_record(checked) != self.selection
            or not _same(
                _compatible_context(_context(origin)), _compatible_context(self.context)
            )
        ):
            message = (
                "Integration case image/build/selection/target context origin differs"
            )
            raise NativeError(message)

    def session(self, rows: list[dict[str, object]]) -> list[dict[str, object]]:
        bindings = record(self.report.get("report_evidence"))
        expected = {
            text(row.get("case_id"))
            for row in rows
            if row.get("status") not in ("inapplicable", "not-run")
        }
        if set(bindings) != expected:
            message = "Original session cases are missing, duplicated or unbound"
            raise NativeError(message)
        admitted: list[dict[str, object]] = []
        for summary in rows:
            identifier = text(summary.get("case_id"))
            definition = get_case(identifier)
            if identifier not in expected:
                status = (
                    "not-run"
                    if definition.applicable(self.selection)
                    else "inapplicable"
                )
                if summary != {"case_id": identifier, "status": status}:
                    message = "Unexecuted session case contains contradictory facts"
                    raise NativeError(message)
                admitted.append(summary)
                continue
            if not definition.applicable(self.selection):
                message = "Inapplicable session case claims an original"
                raise NativeError(message)
            origin, original = read_bound_case_report(
                root=self.path.parent,
                binding=record(bindings[identifier]),
                case_id=identifier,
                validation=self.validation,
            )
            row = bound_case_row(original, identifier)
            if definition.adapter == "parent-input":
                self.parent(
                    identifier=identifier, original=original, origin=origin, row=row
                )
            else:
                self.coordinator(origin, original)
            if not _same(session_case_summary(row), summary):
                message = "Session outcome differs from its complete original case"
                raise NativeError(message)
            admitted.append(row)
        return admitted

    def reduce(self, row: dict[str, object]) -> dict[str, object]:
        definition = get_case(text(row.get("case_id")))
        if (
            definition.applicable(self.selection)
            and row.get("status") not in ("not-run", "inapplicable")
            and (
                row.get("image") != self.report.get("image")
                or row.get("build_id") != self.report.get("build_id")
            )
        ):
            message = "Saved case origin differs from its containing run"
            raise NativeError(message)
        if (
            row.get("status") in ("not-run", "inapplicable")
            and row.get("artifact_directory") is None
        ):
            if row.get("behavior") not in (None, "not-run") or row.get("evidence"):
                message = "Unexecuted case contains contradictory lifecycle facts"
                raise NativeError(message)
            return row
        directory = (
            _relative(self.path.parent, row.get("artifact_directory"))
            if definition.applicable(self.selection)
            else self.path.parent
        )
        reduced = reduce_case(
            definition=definition,
            row=row,
            selection=self.selection,
            directory=directory,
        )
        if reduced.get("status") != row.get("status") or reduced.get(
            "diagnostics"
        ) != row.get("diagnostics"):
            message = "Retained required integration evidence is unavailable"
            raise NativeError(message)
        return reduced


def _validate_saved_run(
    path: Path, *, require_all: bool, validation: _SavedValidation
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
    selection = _saved_selection(report)
    context = _context(path)
    configuration = _validate_saved_context(
        context=context, report=report, selection=selection
    )
    _validate_saved_target(context, configuration)
    selectors = tuple(text(item) for item in sequence(context.get("selectors")))
    declarations = [case.record(selection) for case in resolve_selectors(selectors)]
    if not _same(context.get("inventory"), declarations):
        message = "Saved integration case contracts differ from committed inventory"
        raise NativeError(message)
    retired = admit_retired_report(path=path, report=report, context=context)
    if retired is not None:
        retired_rows = [record(row) for row in sequence(retired.get("cases"))]
        complete = _complete_inventory(retired_rows, selection)
        if require_all and not complete:
            message = "Saved integration report does not cover the complete inventory"
            raise NativeError(message)
        return retired
    _validate_review_origin(
        path=path,
        report=report,
        selection=selection,
        configuration=configuration,
        validation=validation,
    )
    admitted = _SavedCases(
        path=path,
        report=report,
        context=context,
        selection=selection,
        validation=validation,
    ).read()
    status = aggregate_status(admitted)
    complete = _complete_inventory(admitted, selection)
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


def _same(left: object, right: object) -> bool:
    """Retained structured facts compare recursively, including scalar types."""
    return (
        assess_preservation({"value": left}, {"value": right}).get("equivalent") is True
    )


def _reviewed_rows(
    original: Mapping[str, object],
    row: dict[str, object],
    review: dict[str, object],
) -> list[dict[str, object]]:
    """Change only the selected pending row's visual acceptance fields."""
    original_rows = [record(value) for value in sequence(original.get("cases"))]
    matches = [
        value for value in original_rows if value.get("case_id") == row.get("case_id")
    ]
    if len(matches) != 1 or matches[0].get("status") != "visual review pending":
        message = "Review cannot repair an original failed automated case"
        raise NativeError(message)
    expected_row = {
        **matches[0],
        "visual_acceptance": "accepted",
        "visual_review": review,
        "status": "passed",
    }
    if not _same(row, expected_row):
        message = "Review changed nonvisual original lifecycle facts"
        raise NativeError(message)
    return [expected_row if value is matches[0] else value for value in original_rows]


def _validate_canonical_review(
    *,
    path: Path,
    report: dict[str, object],
    accepted: list[dict[str, object]],
    selection: ImageSelection,
    validation: _SavedValidation,
) -> None:
    """Require exact copied source bytes, context, captures and review attestation."""
    binding = record(report.get("review_origin"))
    source_path = Path(text(binding.get("source_report")))
    if (
        len(accepted) != 1
        or not source_path.is_absolute()
        or ".." in source_path.parts
        or binding
        != {
            "case_id": accepted[0].get("case_id"),
            "report": "original-report.json",
            "review": "visual-review.json",
            "source_report": str(source_path),
        }
    ):
        message = "Canonical review origin is invalid"
        raise NativeError(message)
    original_path = path.parent / "original-report.json"
    source = validation.read(source_path)
    original = validation.read(original_path)
    if (
        not _same(source, original)
        or read_private_artifact(source_path) != read_private_artifact(original_path)
        or not _same(_context(source_path), _context(original_path))
    ):
        message = "Canonical review changed its immutable source origin"
        raise NativeError(message)
    compare_review_captures(
        reviewed_path=path, original_path=source_path, report=report
    )
    if original.get("review_origin") is not None:
        message = "A review cannot replace another reviewed lifecycle"
        raise NativeError(message)
    review = record(
        json.loads(read_private_artifact(path.parent / "visual-review.json"))
    )
    row = accepted[0]
    if not _same(review, row.get("visual_review")) or any(
        review.get(key) != report.get(key) for key in ("run_id", "image", "build_id")
    ):
        message = "Canonical review differs from its immutable review record"
        raise NativeError(message)
    expected_rows = _reviewed_rows(original=original, row=row, review=review)
    status = aggregate_status(expected_rows)
    complete = _complete_inventory(expected_rows, selection)
    expected = {
        **original,
        "cases": expected_rows,
        "status": status,
        "acceptance_complete": status == "passed",
        "packaged_acceptance": status == "passed",
        "full_regression_gate": status == "passed" and complete,
        "review_origin": binding,
    }
    if not _same(report, expected):
        message = "Reviewed report changed nonvisual original fields"
        raise NativeError(message)


def _validate_review_origin(
    path: Path,
    report: dict[str, object],
    *,
    selection: ImageSelection,
    configuration: dict[str, object],
    validation: _SavedValidation,
) -> None:
    """A reviewed row must derive only from its immutable pending original."""
    accepted = [
        record(row)
        for row in sequence(report.get("cases"))
        if record(row).get("visual_acceptance") == "accepted"
        and get_case(text(record(row).get("case_id"))).review(selection)
    ]
    if not accepted or is_session_report(report):
        return
    if path.name == "original-report.json":
        message = "An original pending report cannot already contain accepted review"
        raise NativeError(message)
    if report.get("review_origin") is None:
        if report.get("original_report_path") != "original-report.json":
            message = "Accepted visual review has no immutable original origin"
            raise NativeError(message)
        from batocera_gow.host.native_integration import validate_retained_review  # noqa: PLC0415 - reuse the native retained-review validator without writing.

        if (
            validate_retained_review(
                report_path=path.parent / "original-report.json",
                reviewed_path=path,
                stock_inventory=record(configuration.get("inventory")),
                project_root=Path(text(configuration.get("project_root"))),
                read_current=validation.read,
            )
            != report
        ):
            message = "Native reviewed origin differs"
            raise NativeError(message)
        return
    _validate_canonical_review(
        path=path,
        report=report,
        accepted=accepted,
        selection=selection,
        validation=validation,
    )


def compare_review_captures(
    *, reviewed_path: Path, original_path: Path, report: Mapping[str, object]
) -> None:
    """Compare every full bounded reviewed capture against immutable originals."""
    selection = ImageSelection.from_record(report)
    count = 0
    for value in sequence(report.get("cases")):
        row = record(value)
        definition = get_case(text(row.get("case_id")))
        if not definition.review(selection):
            continue
        relative = row.get("artifact_directory")
        reviewed_directory = _relative(reviewed_path.parent, relative)
        original_directory = _relative(original_path.parent, relative)
        files = record(record(row.get("evidence")).get("files"))
        reached = sequence(row.get("reached_stages"))
        for requirement in definition.evidence(selection):
            if (
                not requirement.name.endswith(".png")
                or requirement.stage not in reached
            ):
                continue
            count += 1
            if count > _MAX_REVIEW_CAPTURES:
                message = "Reviewed capture inventory exceeds its finite bound"
                raise NativeError(message)
            reference = files.get(requirement.name)
            if read_private_artifact(
                _relative(reviewed_directory, reference)
            ) != read_private_artifact(_relative(original_directory, reference)):
                message = "Reviewed capture bytes differ from immutable originals"
                raise NativeError(message)
    if not count:
        message = "Reviewed case has no complete retained capture"
        raise NativeError(message)


def saved_report_path(path: Path) -> Path:
    """Resolve only fixed report names inside an explicitly selected run.

    No sibling runs, timestamps or newest-pass discovery are consulted.
    """
    if not path.is_dir():
        return path.absolute()
    for name in ("session-report.json", "report.json", "progress.json"):
        candidate = path / name
        if candidate.exists() or candidate.is_symlink():
            return candidate.absolute()
    message = "Explicit run has no retained report"
    raise NativeError(message)


def _context(path: Path) -> dict[str, object]:
    name = (
        "original-run-context.json"
        if path.name == "original-report.json"
        else "run-context.json"
    )
    return record(json.loads(read_private_artifact(path.parent / name)))


def _compatible_context(context: Mapping[str, object]) -> dict[str, object]:
    """Compare complete declared dependency/target/media inputs, not run IDs."""
    configuration = record(context.get("configuration"))
    selection = ImageSelection.from_record(configuration)
    selectors = tuple(text(value) for value in sequence(context.get("selectors")))
    session_required = any(
        case.applicable(selection) and case.adapter != "device-free-system"
        for case in resolve_selectors(selectors)
    )
    if (
        not _same(configuration.get("selectors"), list(selectors))
        or configuration.get("session_required") is not session_required
    ):
        message = "Saved session requirement differs from its selected adapters"
        raise NativeError(message)
    return {
        "target": text(context.get("target")),
        "host_root": text(context.get("host_root")),
        "configuration": {
            key: value
            for key, value in configuration.items()
            if key not in ("selectors", "local_namespace", "session_required")
        },
    }


def _validate_shared_parent(
    *,
    path: Path,
    report: dict[str, object],
    context: dict[str, object],
    validation: _SavedValidation,
    parents: frozenset[Path],
) -> None:
    """Follow the shared-parent DFS and verify its whole-case ownership bindings."""
    parent = context.get("shared_run_report")
    if parent is None:
        return
    parent_path = Path(text(parent))
    if not parent_path.is_absolute() or ".." in parent_path.parts:
        message = "Shared parent must identify its explicit original report"
        raise NativeError(message)
    validation.shared(parent_path, parents=parents)
    parent_report = validation.read(parent_path)
    if (
        parent_report.get("image") != report.get("image")
        or parent_report.get("build_id") != report.get("build_id")
        or not _same(
            _compatible_context(_context(parent_path)), _compatible_context(context)
        )
    ):
        message = "Saved shared-run image/build/target context differs"
        raise NativeError(message)
    bindings = record(parent_report.get("report_evidence"))
    expected_original = report
    if (
        report.get("review_origin") is not None
        or report.get("original_report_path") == "original-report.json"
    ):
        expected_original = record(
            json.loads(read_private_artifact(path.parent / "original-report.json"))
        )
    identifiers = [
        text(record(row).get("case_id")) for row in sequence(report.get("cases"))
    ]
    for identifier in identifiers:
        _, retained = read_bound_case_report(
            root=parent_path.parent,
            binding=record(bindings.get(identifier)),
            case_id=identifier,
            validation=validation,
        )
        if not (_same(retained, expected_original) or _same(retained, report)):
            message = "Saved shared-run binding does not own this complete case"
            raise NativeError(message)
    if not identifiers:
        message = "Saved shared-run binding has no original case"
        raise NativeError(message)


def _pulse_case_scope(
    directory: Path, row: dict[str, object]
) -> dict[str, object] | None:
    """Join report ownership to the original case-local observation record."""
    owner = record(row.get("ownership"))
    if (
        row.get("status") not in ("passed", "visual review pending")
        and owner.get("create_dispatched") is False
    ):
        return None
    original = record(
        json.loads(read_private_artifact(directory / "case-observations.json"))
    )
    configuration = record(original.get("configuration"))
    if (
        not _same(original.get("schema"), 1)
        or original.get("case_id") != row.get("case_id")
        or configuration.get("image") != row.get("image")
        or configuration.get("build_id") != row.get("build_id")
        or any(
            not _same(owner.get(key), original.get(source))
            for key, source in (
                ("case_id", "resource_case_id"),
                ("lobby_id", "lobby_id"),
                ("container_id", "container_id"),
                ("state_identity", "pin"),
            )
        )
    ):
        message = "Original Pulse lobby ownership differs from the case observations"
        raise NativeError(message)
    return original


def _pulse_case_directories(
    root: Path, report: Mapping[str, object]
) -> tuple[dict[Path, tuple[int, dict[str, object], str]], set[Path]]:
    """Index session case directories and identify those that need observations."""
    rows: dict[Path, tuple[int, dict[str, object], str]] = {}
    required = set()
    for ordinal, value in enumerate(sequence(report.get("cases"))):
        row = record(value)
        definition = get_case(text(row.get("case_id")))
        if definition.adapter != "session":
            continue
        owner = row.get("ownership")
        must_observe = row.get("status") in ("passed", "visual review pending") or (
            isinstance(owner, dict) and owner.get("create_dispatched") is True
        )
        if row.get("artifact_directory") is None:
            if must_observe:
                message = "Original Pulse case observation owner is missing"
                raise NativeError(message)
            continue
        directory = _relative(root, row["artifact_directory"])
        if directory in rows:
            message = "Original Pulse case ownership is ambiguous"
            raise NativeError(message)
        rows[directory] = (ordinal, row, definition.legacy_name)
        if must_observe:
            required.add(directory)
    return rows, required


def _pulse_case_batches(
    *, path: Path, report: Mapping[str, object], origins: list[str]
) -> list[tuple[dict[str, object], list[tuple[str, str]]]]:
    """Bind ordered health artifacts to their original case directory and phase."""
    rows, required = _pulse_case_directories(path.parent, report)
    phases = [
        text(timing.get("phase"))
        for value in sequence(report.get("timings"))
        if (timing := record(value)).get("operation") == "snapshot"
    ]
    if len(phases) != len(origins):
        message = "Original Pulse observations lack their ordered snapshot phases"
        raise NativeError(message)
    keyed = []
    for phase, origin in zip(phases, origins, strict=True):
        artifact = _relative(path.parent, origin)
        keyed.append((artifact.parent, phase, origin))
    batches = []
    last_case = -1
    for directory, entries in groupby(keyed, key=lambda entry: entry[0]):
        if directory not in rows or rows[directory][0] <= last_case:
            message = "Original Pulse observation belongs to a different case or order"
            raise NativeError(message)
        last_case, row, legacy = rows[directory]
        required.discard(directory)
        samples = [
            (phase.removeprefix(legacy + ":"), origin)
            for _, phase, origin in entries
            if phase == "preflight" or phase.startswith(legacy + ":")
        ]
        if not samples:
            message = "Original Pulse case observations or phase bindings are missing"
            raise NativeError(message)
        batches.append((row, samples))
    if required or sum(len(entries) for _, entries in batches) != len(origins):
        message = "Original Pulse case observations or phase bindings are missing"
        raise NativeError(message)
    return batches


def _service_preservation(
    path: Path, report: Mapping[str, object]
) -> list[dict[str, object]]:
    """Recompute shared preservation without changing the original observations."""
    origins = [
        text(value) for value in sequence(report.get("service_health_observations"))
    ]
    if len(origins) < _MIN_HEALTH_OBSERVATIONS or len(set(origins)) != len(origins):
        message = (
            "Original before/after shared service health observations "
            "are missing or ambiguous"
        )
        raise NativeError(message)
    assessments: list[dict[str, object]] = []
    previous: PulseSample | None = None
    preflight = record(report.get("preflight"))
    server = "unix:" + str(Path(text(preflight.get("runtime_local"))) / "pulse-socket")
    for row, entries in _pulse_case_batches(path=path, report=report, origins=origins):
        samples = [
            PulseSample(
                phase,
                origin,
                record(
                    json.loads(read_private_artifact(_relative(path.parent, origin)))
                ),
            )
            for phase, origin in entries
        ]
        boundaries = pairwise(
            [previous.origin, *(sample.origin for sample in samples)]
            if previous is not None
            else [sample.origin for sample in samples]
        )
        directory = _relative(path.parent, row["artifact_directory"])
        try:
            original = _pulse_case_scope(directory, row)
            derived = require_pulse_case_preservation(
                samples,
                preflight=preflight,
                previous=previous,
                case=row if original is not None else None,
                witnesses=original if original is not None else {},
            )
        except AudioObservationError as error:
            raise NativeError(str(error)) from error
        assessments.extend(
            {
                **assessment,
                "run": str(path),
                "image": report.get("image"),
                "build_id": report.get("build_id"),
                "selected_server": server,
                "before_origin": before,
                "after_origin": after,
            }
            for assessment, (before, after) in zip(derived, boundaries, strict=True)
        )
        previous = samples[-1]
    if previous is None or not _same(previous.health, report.get("service_health")):
        message = "Saved latest service health differs from its original observation"
        raise NativeError(message)
    return assessments


def _case_local_failures(
    report: Mapping[str, object], context: Mapping[str, object]
) -> list[object]:
    """Recognize failed case evidence without substituting for shared proof."""
    failures: list[object] = []
    for value in sequence(report.get("cases")):
        row = record(value)
        failures.append(row.get("original_failure"))
        cleanup = row.get("cleanup")
        if (
            row.get("status") == "failed"
            and isinstance(cleanup, dict)
            and cleanup.get("status") == "passed"
        ):
            # A failed read-only collection after the scenario does not
            # invalidate independently proven shared-resource cleanup.
            failures.extend(
                value
                for value in sequence(row.get("diagnostic_failures", []))
                if _cleanup_collection_failure(record(value), row, context)
            )
    return failures


def _cleanup_collection_failure(
    failure: dict[str, object],
    row: dict[str, object],
    context: Mapping[str, object],
) -> bool:
    """Join late collection to the case's original read-only operation."""
    operands = failure.get("operands")
    if failure.get("operation") != "collect" or not isinstance(operands, dict):
        return False
    stage = text(row.get("legacy_name")) + ":cleanup"
    return any(
        operation.get("operation") == "collect"
        and operation.get("case_id") == row.get("case_id")
        and operation.get("stage") == stage
        and _same(operation.get("started"), operands.get("started"))
        and _same(operation.get("deadline"), operands.get("deadline"))
        for value in sequence(context.get("operations"))
        if (operation := record(value)).get("status") == "entered"
    )


def _shared_proof(
    path: Path,
    report: dict[str, object],
    *,
    validation: _SavedValidation,
    parents: frozenset[Path],
) -> list[dict[str, object]]:
    """Recompute original health; annotations never create missing operands."""
    context = _context(path)
    retired = admitted_shared_proof(path=path, report=report, context=context)
    if retired is not None:
        return retired
    _validate_shared_parent(
        path=path,
        report=report,
        context=context,
        validation=validation,
        parents=parents,
    )
    if any(
        report.get(key)
        for key in (
            "session_error",
            "interruption",
            "publication_failure",
            "publication_error",
            "errors",
        )
    ):
        message = "Saved shared-run failure is unresolved"
        raise NativeError(message)
    if report.get("preservation_assessments"):
        message = "Saved assessment annotations are not original preservation proof"
        raise NativeError(message)
    case_failures = validation.session_failures.get(path)
    if case_failures is None:
        case_failures = _case_local_failures(report, context)
    failures = [
        context.get("original_failure"),
        *sequence(context.get("secondary_failures", [])),
    ]
    if any(
        failure is not None and failure not in case_failures for failure in failures
    ):
        message = "Saved shared ownership or prerequisite failure is unresolved"
        raise NativeError(message)
    if is_session_report(report):
        if record(report.get("preparation")).get("status") != "passed":
            message = "Saved shared image preparation is unresolved"
            raise NativeError(message)
        return []
    definitions = [
        get_case(text(record(row).get("case_id")))
        for row in sequence(report.get("cases"))
        if record(row).get("status") in ("passed", "visual review pending")
    ]
    if not any(definition.adapter == "session" for definition in definitions):
        return []
    return _service_preservation(path, report)


def _case_origin(path: Path, report: dict[str, object], identifier: str) -> Path:
    bindings = report.get("report_evidence")
    if isinstance(bindings, dict):
        return saved_case_origin(
            root=path.parent,
            binding=record(bindings.get(identifier)),
            case_id=identifier,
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
    directory = _relative(path.parent, row.get("artifact_directory"))
    return record(json.loads(read_private_artifact(_relative(directory, reference))))


@dataclass(frozen=True)
class _CompositionSource:
    owner: Path
    report: dict[str, object]
    case_id: str | None = None


def _composition_source(path: Path, validation: _SavedValidation) -> _CompositionSource:
    if path.name != PARENT_CASE_REPORT:
        return _CompositionSource(path, validation.read(path))

    # Parent-input cases are direct children of the foreground session. Their
    # small case reports carry no independent run context or cleanup proof.
    owner = path.parent.parent / "session-report.json"
    workspace = validation.read(owner)
    if is_session_report(workspace):
        for identifier, value in record(workspace["report_evidence"]).items():
            binding = record(value)
            if (
                "path" in binding
                and _relative(owner.parent, binding["path"]) == path
                and get_case(identifier).adapter == "parent-input"
            ):
                return _CompositionSource(owner, workspace, identifier)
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
            if path in observed and not _same(observed[path], metadata):
                raise NativeError(message)
            observed[path] = metadata
    for selectors, inventory in scopes:
        required, _ = stock_inspection_scope(selection, selectors)
        if observed.keys() - inventory.keys() - (case_specific - required):
            raise NativeError(message)


def _composition_scope(
    path: Path,
) -> tuple[dict[str, object], tuple[str, ...], dict[str, object]]:
    original = _context(path)
    context = _compatible_context(original)
    configuration = record(context["configuration"])
    inventory = record(configuration.pop("inventory", None))
    context["configuration"] = configuration
    selectors = tuple(text(value) for value in sequence(original["selectors"]))
    return context, selectors, inventory


def _offered_cases(
    *,
    sources: Sequence[_CompositionSource],
    selection: ImageSelection,
) -> dict[str, tuple[Path, dict[str, object]]]:
    """Collect nonconflicting whole cases with matching immutable context/media."""
    scopes = {
        path: _composition_scope(path)
        for path in dict.fromkeys(source.owner for source in sources)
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
            or not _same(scopes[path][0], context)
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
                origin = _case_origin(path=path, report=report, identifier=identifier)
                if is_session_report(report):
                    _, original = read_bound_case_report(
                        root=path.parent,
                        binding=record(record(report["report_evidence"])[identifier]),
                        case_id=identifier,
                    )
                    row = bound_case_row(original, identifier)
                media = _selected_media(origin, row)
                if paired_media is not None and media != paired_media:
                    message = "Saved DuckStation private media constraints differ"
                    raise NativeError(message)
                paired_media = media
    return offered


def compose_saved_runs(
    paths: Sequence[Path],
    *,
    require: Sequence[str] = ("all",),
    _validation: _SavedValidation | None = None,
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
    validation = _validation if _validation is not None else _SavedValidation()
    sources = [_composition_source(path, validation) for path in origins]
    assessments = validation.admit_shared()
    first = sources[0].report
    selection = ImageSelection.from_record(first)
    required = resolve_selectors(require)
    offered = _offered_cases(sources=sources, selection=selection)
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
        original = _case_origin(
            path=path, report=original_report, identifier=definition.id
        )
        case_origins[definition.id] = {
            "run": str(path),
            "case_report": str(original),
        }
    status = aggregate_status(rows)
    complete = _complete_inventory(rows, selection)
    return {
        "schema": _REPORT_SCHEMA,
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


def _public_cases(
    report: Mapping[str, object], outcomes: set[str]
) -> list[dict[str, object]]:
    """Project known case IDs, dispositions and declared successful stage names."""
    rows: list[dict[str, object]] = []
    for item in sequence(report.get("cases", [])):
        row = record(item)
        identifier = row.get("case_id")
        if not isinstance(identifier, str):
            continue
        try:
            definition = get_case(identifier)
        except ValueError:
            continue
        safe: dict[str, object] = {"case_id": definition.id}
        for key in ("status", "behavior", "diagnostics", "visual_acceptance"):
            value = row.get(key)
            if isinstance(value, str) and value in outcomes:
                safe[key] = value
        stages = row.get("reached_stages")
        if isinstance(stages, list):
            safe["reached_stages"] = [
                stage
                for stage in stages
                if isinstance(stage, str) and stage in definition.successful_stages()
            ]
        rows.append(safe)
    return rows


def public_summary(report: dict[str, object]) -> dict[str, object]:
    """Export safe known values only, never arbitrary nested report content."""
    outcomes = {
        "passed",
        "failed",
        "blocked",
        "interrupted",
        "incomplete",
        "not-run",
        "inapplicable",
        "visual review pending",
        "not-due",
        "accepted",
        "unreviewed",
        "not-required",
        "not-started",
    }
    result: dict[str, object] = {
        key: report.get(key) is True
        for key in ("acceptance_complete", "cleanup_complete", "evidence_complete")
    }
    for key, pattern in (
        ("image", r"sha256:[a-f0-9]{64}"),
        ("build_id", r"[a-f0-9]{32}"),
    ):
        value = report.get(key)
        if isinstance(value, str) and re.fullmatch(pattern, value):
            result[key] = value
    for key in ("schema", "manifest_version"):
        if type(report.get(key)) is int:
            result[key] = report[key]
    for key, allowed in (
        ("status", outcomes),
        ("mode", {"packaged", "development"}),
        ("debug", {"0", "1"}),
    ):
        value = report.get(key)
        if isinstance(value, str) and value in allowed:
            result[key] = value
    result["cases"] = _public_cases(report, outcomes)
    return result


def export_public_summary(path: Path, report: dict[str, object]) -> None:
    """Exclusively write only the public allowlist to an explicit existing parent.

    The caller must request this output. Reporting/composition without export
    opens no writable descriptors and creates no locks or evidence records.
    """
    payload = (
        json.dumps(public_summary(report), indent=2, sort_keys=True).encode() + b"\n"
    )
    parent = open_directory(path.absolute().parent)
    try:
        descriptor = os.open(
            path.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=parent,
        )
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(parent)
    finally:
        os.close(parent)
