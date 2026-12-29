"""Reopen and reduce complete original case rows against their containing run."""

import json
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.case_reduction import reduce_case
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
)
from batocera_gow.host.native.reports.session_summary import (
    PARENT_CASE_REPORT,
    session_case_summary,
)
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection


@dataclass
class SavedCases:
    """Admit canonical rows against their containing run and whole-case origins."""

    path: Path
    report: dict[str, object]
    context: dict[str, object]
    selection: ImageSelection
    validation: SavedReader

    def read(self) -> list[dict[str, object]]:
        """Require committed canonical case order before reading originals."""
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
        """Admit the pinned original parent result and independent cleanup."""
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
                    retained_artifact_path(origin.parent, raw["path"]),
                    pin=record(raw.get("pin")),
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
        """Revalidate the complete original and its immutable run context."""
        checked = self.validation.read(origin)
        if not same_facts(checked, original):
            message = "Original coordinator report changed during admission"
            raise NativeError(message)
        if (
            checked.get("image") != self.report.get("image")
            or checked.get("build_id") != self.report.get("build_id")
            or ImageSelection.from_record(checked) != self.selection
            or not same_facts(
                compatible_context(saved_context(origin)),
                compatible_context(self.context, session=True),
            )
        ):
            message = (
                "Integration case image/build/selection/target context origin differs"
            )
            raise NativeError(message)

    def session(self, rows: list[dict[str, object]]) -> list[dict[str, object]]:
        """Join compact outcomes to exactly their complete original cases."""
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
                read_current=self.validation.read,
            )
            row = bound_case_row(original, identifier)
            if definition.adapter == "parent-input":
                self.parent(
                    identifier=identifier, original=original, origin=origin, row=row
                )
            else:
                self.coordinator(origin, original)
            if not same_facts(session_case_summary(row), summary):
                message = "Session outcome differs from its complete original case"
                raise NativeError(message)
            admitted.append(row)
        return admitted

    def reduce(self, row: dict[str, object]) -> dict[str, object]:
        """Reduce reached evidence without repairing original lifecycle facts."""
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
            retained_artifact_path(self.path.parent, row.get("artifact_directory"))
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
