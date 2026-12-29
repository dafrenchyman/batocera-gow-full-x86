"""Apply complete retained case reviews without executing native phases."""

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.reports.regression import outcome_counts
from batocera_gow.host.native.reports.retired import admit_retired_report
from batocera_gow.host.native.reports.review_admission import consume_native_review
from batocera_gow.host.native.reports.review_copy import case_directories, copy_case
from batocera_gow.host.native.reports.review_origins import compare_review_captures
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.reports.saved_contracts import is_session_report
from batocera_gow.host.native.reports.saved_origins import (
    bound_case_row,
    read_bound_case_report,
)
from batocera_gow.host.native.reports.session_summary import (
    PARENT_CASE_REPORT,
    aggregate_status,
    session_case_summary,
)
from batocera_gow.host.native.retention.protection import protect_evidence
from batocera_gow.host.native.retention.workflow import workflow_retention
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.runtime.integration_cases import get_case, resolve_selectors
from batocera_gow.runtime.selection import ImageSelection


@dataclass(frozen=True)
class ReviewBuild:
    """Keep the selected snapshot and separately supplied review identities."""

    snapshot: BuildSnapshot
    build_id: str
    selection: ImageSelection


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
                read_current=validate_saved_run,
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
                read_current=validate_saved_run,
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
                read_current=validate_saved_run,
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
            copy_case(
                source=source.parent,
                artifacts=self.artifacts,
                prefix=prefix,
                reviewed=selected_review is not None,
                directories=case_directories(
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
