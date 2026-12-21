# pyright: reportImportCycles=false
# NativeSession.resume_review imports this module only when applying a review.
# Native Coordinator initialization has completed before this module imports its
# consume_native_review callback or invokes retained report/result consumers.
"""Apply complete retained case reviews without executing native phases."""

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.integration_evidence import retained_artifact_path
from batocera_gow.host.integration_report import (
    bound_case_row,
    compare_review_captures,
    is_session_report,
    read_bound_case_report,
    saved_report_path,
    validate_saved_run,
)
from batocera_gow.host.integration_results import (
    PARENT_CASE_REPORT,
    RunContext,
    aggregate_status,
    reduce_case,
    session_case_summary,
)
from batocera_gow.host.integration_retention import (
    admit_retired_report,
    protect_evidence,
    refuse_new_review,
    review_artifacts,
    workflow_retention,
)
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_freshness import BuildSnapshot
from batocera_gow.host.native_integration import consume_native_review
from batocera_gow.host.native_matrix import outcome_counts
from batocera_gow.host.native_remote import NativeError, record, sequence, text
from batocera_gow.host.native_review_judgments import validate_case_judgments
from batocera_gow.runtime.integration_cases import get_case, resolve_selectors
from batocera_gow.runtime.selection import ImageSelection

MAX_CASE_FILES = 4096
MAX_REVIEWER_LENGTH = 512


@dataclass(frozen=True)
class ReviewBuild:
    """Keep the selected snapshot and separately supplied review identities."""

    snapshot: BuildSnapshot
    build_id: str
    selection: ImageSelection


def _origin(root: Path, value: object) -> Path:
    return retained_artifact_path(root, value)


def _case_directories(report: dict[str, object], *, parent_input: bool) -> set[str]:
    """Select only the original case-owned directory names."""
    return (
        {"cases"}
        if parent_input
        else {
            Path(text(record(value).get("artifact_directory"))).parts[0]
            for value in sequence(report.get("cases"))
        }
    )


def _copyable_member(path: Path, *, source: Path, reviewed: bool) -> Path | None:
    """Exclude ownership controls and later reviews without following links."""
    if path.is_symlink():
        message = "Saved case evidence traverses a link"
        raise NativeError(message)
    if path.is_dir():
        return None
    if path.suffix not in (
        ".json",
        ".jsonl",
        ".png",
        ".log",
        ".stdout",
        ".stderr",
        ".xml",
    ):
        return None
    relative = path.relative_to(source)
    excluded_owner = path.name in {
        "artifact-owner.json",
        "retention-members.json",
        "retention-completion.json",
        "retention-intent.json",
        "retention-outcome.json",
        "retention-original-failure.json",
    }
    hidden = any(part.startswith(".") for part in relative.parts)
    replaced_review = reviewed and relative.as_posix() in (
        "report.json",
        "run-context.json",
        "progress.json",
    )
    if (
        excluded_owner
        or hidden
        or replaced_review
        or relative.as_posix()
        in (
            PARENT_CASE_REPORT,
            "parent-input-report.json",
        )
    ):
        return None
    return relative


def _copy_case(
    source: Path,
    artifacts: Artifacts,
    prefix: str,
    *,
    reviewed: bool,
    directories: set[str],
) -> None:
    """Copy only the declared original case tree, not later sibling reviews."""
    count = 0
    for child in source.iterdir():
        if child.is_symlink():
            message = "Saved case evidence traverses a link"
            raise NativeError(message)
        if child.is_dir() and child.name not in directories:
            continue
        paths = child.rglob("*") if child.is_dir() else (child,)
        for path in paths:
            count += 1
            if count > MAX_CASE_FILES:
                message = "Saved case file inventory exceeds its finite bound"
                raise NativeError(message)
            relative = _copyable_member(path, source=source, reviewed=reviewed)
            if relative is None:
                continue
            destination = (
                relative.as_posix()
                if not prefix
                else prefix + "/" + relative.as_posix()
            )
            artifacts.put_relative(destination, read_private_artifact(path))


def apply_session_reviews(
    *,
    build: ReviewBuild,
    session_path: Path,
    reviewed_paths: Sequence[Path],
    stock_manifest: Path,
    artifacts: Artifacts,
) -> dict[str, object]:
    """Pin original evidence throughout this effectful local-only application."""
    with protect_evidence((session_path, *reviewed_paths)):
        return _SessionReviewApplication(
            build=build,
            session_path=session_path,
            reviewed_paths=reviewed_paths,
            stock_manifest=stock_manifest,
            artifacts=artifacts,
        ).apply()


@dataclass
class _SessionReviewApplication:
    """Apply whole-case review origins under the caller's evidence lifetime guard."""

    build: ReviewBuild
    session_path: Path
    reviewed_paths: Sequence[Path]
    stock_manifest: Path
    artifacts: Artifacts

    def apply(self) -> dict[str, object]:
        workflow_retention(
            artifacts=self.artifacts,
            project_root=self.build.snapshot.root,
            environment=os.environ,
        )
        original_bytes = read_private_artifact(self.session_path)
        session = validate_saved_run(self.session_path)
        if (
            not is_session_report(session)
            or session.get("review_resumption") is not None
            or session.get("image") != self.build.snapshot.image
            or session.get("build_id") != self.build.snapshot.build_id
            or self.build.build_id != self.build.snapshot.build_id
            or ImageSelection.from_record(session) != self.build.selection
        ):
            message = "Reviews require the immutable original session and exact build"
            raise NativeError(message)
        if not self.reviewed_paths:
            message = "Explicit retained case reviews are required"
            raise NativeError(message)
        rows = [record(value) for value in sequence(session.get("cases"))]
        bindings = record(session.get("report_evidence"))
        reviews = self.admit_reviews(bindings=bindings)
        original_context = record(
            json.loads(
                read_private_artifact(self.session_path.parent / "run-context.json")
            )
        )
        context = RunContext(
            self.artifacts,
            {
                **{
                    key: original_context.get(key)
                    for key in (
                        "image",
                        "build_id",
                        "selection",
                        "inventory",
                        "selectors",
                        "target",
                        "target_kind",
                        "target_identity",
                        "local_namespace",
                        "host_root",
                        "configuration",
                        "mode",
                    )
                },
                "original_session_path": str(self.session_path.resolve()),
                "owned_requests": {},
                "case_directories": [],
                "parent_case_directories": [],
            },
        )
        new_bindings, origins = self.publish_cases(
            rows=rows, bindings=bindings, reviews=reviews
        )
        rows = [
            session_case_summary(bound_case_row(reviews[identifier][1], identifier))
            if (identifier := text(row.get("case_id"))) in reviews
            else row
            for row in rows
        ]
        status = aggregate_status(rows)
        required = {
            case.id
            for case in resolve_selectors(("all",))
            if case.applicable(self.build.selection)
        }
        completed = {
            text(row.get("case_id")) for row in rows if row.get("status") == "passed"
        }
        derived = {
            **session,
            "counts": outcome_counts(rows),
            "status": status,
            "cases": rows,
            "report_evidence": new_bindings,
            "reviewed_reports": origins,
            "acceptance_complete": status == "passed",
            "packaged_acceptance": status == "passed",
            "full_regression_gate": status == "passed" and completed == required,
            "original_session_path": str(self.session_path.resolve()),
            "review_resumption": "local-only-no-phase-replay",
        }
        self.artifacts.put("original-session-report.json", original_bytes)
        self.artifacts.put(
            "session-report.json", json.dumps(derived, sort_keys=True).encode() + b"\n"
        )
        context.settled(status, cleanup_complete=True, keep_foreground=True)
        try:
            workflow_retention(
                artifacts=self.artifacts,
                project_root=self.build.snapshot.root,
                environment=os.environ,
            )
            validate_saved_run(self.artifacts.path / "session-report.json")
        finally:
            context.close()
        return derived

    def admit_reviews(
        self,
        *,
        bindings: dict[str, object],
    ) -> dict[str, tuple[Path, dict[str, object]]]:
        reviews: dict[str, tuple[Path, dict[str, object]]] = {}
        for path in self.reviewed_paths:
            offered = record(json.loads(read_private_artifact(path)))
            offered_rows = [record(value) for value in sequence(offered.get("cases"))]
            if len(offered_rows) != 1:
                message = "A retained review must identify one complete canonical case"
                raise NativeError(message)
            identifier = text(offered_rows[0].get("case_id"))
            if identifier in reviews or identifier not in bindings:
                message = "Unknown or duplicate reviewed case origin"
                raise NativeError(message)
            definition = get_case(identifier)
            if not definition.review(self.build.selection):
                message = "Selected case has no declared visual review"
                raise NativeError(message)
            original, _ = read_bound_case_report(
                root=self.session_path.parent,
                binding=record(bindings[identifier]),
                case_id=identifier,
            )
            admitted = self.admit_review(path, original=original, offered=offered)
            reviews[identifier] = (path, admitted)

        return reviews

    def admit_review(
        self,
        path: Path,
        *,
        original: Path,
        offered: dict[str, object],
    ) -> dict[str, object]:
        if offered.get("review_origin") is not None:
            admitted = validate_saved_run(path)
            if read_private_artifact(
                path.parent / "original-report.json"
            ) != read_private_artifact(original):
                message = "Canonical review differs from the original session case"
                raise NativeError(message)
            prior_context = record(
                json.loads(read_private_artifact(path.parent / "run-context.json"))
            )
            if (
                admit_retired_report(path=path, report=admitted, context=prior_context)
                is None
            ):
                compare_review_captures(
                    reviewed_path=path, original_path=original, report=admitted
                )
        else:
            admitted = consume_native_review(
                report_path=original,
                reviewed_path=path,
                stock_manifest=self.stock_manifest,
                project_root=self.build.snapshot.root,
            )
        return admitted

    def publish_cases(
        self,
        *,
        rows: Sequence[dict[str, object]],
        bindings: dict[str, object],
        reviews: dict[str, tuple[Path, dict[str, object]]],
    ) -> tuple[dict[str, object], dict[str, object]]:
        new_bindings: dict[str, object] = {}
        origins: dict[str, object] = {}
        for ordinal, row in enumerate(rows):
            identifier = text(row.get("case_id"))
            if identifier not in bindings:
                continue
            definition = get_case(identifier)
            source, original = read_bound_case_report(
                root=self.session_path.parent,
                binding=record(bindings[identifier]),
                case_id=identifier,
            )
            prefix = "case-" + str(ordinal).zfill(4)
            selected_review = reviews.get(identifier)
            retained_path = (
                selected_review[0] if selected_review is not None else source
            )
            retained_report = (
                selected_review[1] if selected_review is not None else original
            )
            context_path = retained_path.parent / "run-context.json"
            retained_context = (
                record(json.loads(read_private_artifact(context_path)))
                if context_path.exists()
                else {}
            )
            if (
                admit_retired_report(
                    path=retained_path, report=retained_report, context=retained_context
                )
                is not None
            ):
                # Reuse the exact approved whole-case origin. A copied receipt could
                # never transfer its original owner/inode identity to this publisher.
                new_bindings[identifier] = {
                    "retired_origin": {
                        "schema": 1,
                        "report": str(retained_path.absolute()),
                        "case_id": identifier,
                    },
                }
                if selected_review is not None:
                    origins[identifier] = {
                        "original": str(source),
                        "review": str(retained_path.absolute()),
                    }
                continue
            _copy_case(
                source.parent,
                self.artifacts,
                prefix,
                reviewed=selected_review is not None,
                directories=_case_directories(
                    original, parent_input=definition.adapter == "parent-input"
                ),
            )
            if selected_review is not None:
                reviewed_path = selected_review[0]
                self.publish_review(
                    identifier=identifier,
                    source=source,
                    prefix=prefix,
                    review=selected_review,
                )
                origins[identifier] = {
                    "original": str(source),
                    "review": str(reviewed_path.resolve()),
                }
            name = prefix + "/" + source.name
            if source.name == PARENT_CASE_REPORT:
                self.publish_parent_case(
                    prefix=prefix, source=source, original=original
                )
            new_bindings[identifier] = self.artifacts.published_binding(name)

        return new_bindings, origins

    def publish_parent_case(
        self, *, prefix: str, source: Path, original: dict[str, object]
    ) -> None:
        """Copy the pinned raw parent report and bind the derived row to that copy."""
        name = prefix + "/" + PARENT_CASE_REPORT
        raw_name = "parent-input-report.json"
        binding = record(original.get("parent_origin"))
        self.artifacts.put_relative(
            prefix + "/" + raw_name,
            read_private_artifact(
                source.parent / raw_name, pin=record(binding.get("pin"))
            ),
        )
        raw = self.artifacts.published_binding(prefix + "/" + raw_name)
        raw["path"] = raw_name
        self.artifacts.put_relative(
            name,
            json.dumps({**original, "parent_origin": raw}, sort_keys=True).encode()
            + b"\n",
        )

    def publish_review(
        self,
        *,
        identifier: str,
        source: Path,
        prefix: str,
        review: tuple[Path, dict[str, object]],
    ) -> None:
        reviewed_path, reviewed = review
        definition = get_case(identifier)
        reviewed_rows = [record(row) for row in sequence(reviewed.get("cases"))]
        if len(reviewed_rows) != 1 or reviewed_rows[0].get("case_id") != identifier:
            message = "Validated review changed the canonical case identity"
            raise NativeError(message)
        self.artifacts.put_relative(
            prefix + "/report.json",
            json.dumps(reviewed, sort_keys=True).encode() + b"\n",
        )
        self.artifacts.put_relative(
            prefix + "/original-report.json", read_private_artifact(source)
        )
        if reviewed.get("review_origin") is not None:
            self.artifacts.put_relative(
                prefix + "/visual-review.json",
                read_private_artifact(reviewed_path.parent / "visual-review.json"),
            )
        else:
            proof_name = definition.legacy_name + "-qualification.json"
            self.artifacts.put_relative(
                prefix + "/" + proof_name,
                read_private_artifact(reviewed_path.parent / proof_name),
            )
        leaf_context = record(
            json.loads(read_private_artifact(source.parent / "run-context.json"))
        )
        self.artifacts.put_relative(
            prefix + "/original-run-context.json",
            json.dumps(leaf_context, sort_keys=True).encode() + b"\n",
        )
        leaf_context.update(
            status=reviewed["status"],
            owned_requests={},
            case_directories=[],
            parent_case_directories=[],
        )
        self.artifacts.put_relative(
            prefix + "/run-context.json",
            json.dumps(leaf_context, sort_keys=True).encode() + b"\n",
        )


def review_saved_case(
    *,
    report_path: Path,
    case_id: str,
    reviewer: str,
    judgments: dict[str, object],
) -> Path:
    """Review only currently available original captures under an exclusive lock."""
    report_path = saved_report_path(report_path)
    with protect_evidence((report_path,), exclusive=True):
        return _review_saved_case(
            report_path=report_path,
            case_id=case_id,
            reviewer=reviewer,
            judgments=judgments,
        )


def _review_saved_case(
    *,
    report_path: Path,
    case_id: str,
    reviewer: str,
    judgments: dict[str, object],
) -> Path:
    """Record independent content judgments against one current whole case.

    Reads only retained evidence. Publication creates a private child review;
    original reports and captures are never rewritten. Every declared reached
    capture needs its own explicit content attestation, not a PNG/pass annotation.
    """
    report_path = saved_report_path(report_path)
    refuse_new_review(report_path.parent)
    original_bytes = read_private_artifact(report_path)
    original = validate_saved_run(report_path)
    selection = ImageSelection.from_record(original)
    definition = get_case(case_id)
    if original.get("review_origin") or is_session_report(original):
        message = "Review requires an explicit original complete case report"
        raise NativeError(message)
    rows = [record(value) for value in sequence(original.get("cases"))]
    matching = [row for row in rows if row.get("case_id") == case_id]
    if len(matching) != 1 or not definition.review(selection):
        message = "Selected original case has no required content review"
        raise NativeError(message)
    row = matching[0]
    if (
        row.get("status") != "visual review pending"
        or row.get("behavior") != "passed"
        or row.get("diagnostics") != "passed"
    ):
        message = "Visual review cannot repair failed or incomplete automated evidence"
        raise NativeError(message)
    if not reviewer.strip() or len(reviewer) > MAX_REVIEWER_LENGTH:
        message = "An explicit bounded reviewer identity is required"
        raise NativeError(message)
    reached = sequence(row.get("reached_stages"))
    required = {
        requirement.name
        for requirement in definition.evidence(selection)
        if requirement.name.endswith(".png") and requirement.stage in reached
    }
    validate_case_judgments(
        definition=definition,
        selection=selection,
        judgments=judgments,
        captures=required,
    )
    files = record(record(row.get("evidence")).get("files"))
    review = {
        "schema": 2,
        "status": "accepted",
        "case": case_id,
        "run_id": original.get("run_id"),
        "image": original["image"],
        "build_id": original["build_id"],
        "reviewer": reviewer,
        "captures": {name: files[name] for name in sorted(required)},
        "judgments": judgments,
    }
    reviewed_row = {**row, "visual_acceptance": "accepted", "visual_review": review}
    reviewed_row = reduce_case(
        definition=definition,
        row=reviewed_row,
        selection=selection,
        directory=_origin(report_path.parent, row.get("artifact_directory")),
    )
    if reviewed_row.get("status") != "passed":
        message = "Retained case review failed original evidence admission"
        raise NativeError(message)
    reviewed_rows = [
        reviewed_row if value.get("case_id") == case_id else value for value in rows
    ]
    status = aggregate_status(reviewed_rows)
    required_all = {
        case.id for case in resolve_selectors(("all",)) if case.applicable(selection)
    }
    complete = {
        text(value.get("case_id"))
        for value in reviewed_rows
        if value.get("status") == "passed"
    }
    reviewed = {
        **original,
        "cases": reviewed_rows,
        "status": status,
        "acceptance_complete": status == "passed",
        "packaged_acceptance": status == "passed",
        "full_regression_gate": status == "passed" and complete == required_all,
        "review_origin": {
            "case_id": case_id,
            "report": "original-report.json",
            "review": "visual-review.json",
            "source_report": str(report_path.absolute()),
        },
    }
    with review_artifacts(report_path, case_id) as (artifacts, context):
        _copy_case(
            source=report_path.parent,
            artifacts=artifacts,
            prefix="",
            reviewed=True,
            directories=_case_directories(original, parent_input=False),
        )
        original_context = read_private_artifact(
            report_path.parent / "run-context.json"
        )
        artifacts.put("original-report.json", original_bytes)
        artifacts.put("original-run-context.json", original_context)
        artifacts.put(
            "visual-review.json", json.dumps(review, sort_keys=True).encode() + b"\n"
        )
        artifacts.put(
            "report.json", json.dumps(reviewed, sort_keys=True).encode() + b"\n"
        )
        context.settled(status, cleanup_complete=True, keep_foreground=True)
        path = artifacts.path / "report.json"
        validate_saved_run(path)
        return path
