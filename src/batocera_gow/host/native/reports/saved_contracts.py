"""Current saved-report schemas and the explicit bounded admission contract."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from batocera_gow.common.records import text
from batocera_gow.host.native.reports.session_summary import SESSION_SCHEMA
from batocera_gow.host.native.validation.structured_preservation import (
    assess_preservation,
)
from batocera_gow.runtime.integration_cases import resolve_selectors
from batocera_gow.runtime.selection import ImageSelection

REPORT_SCHEMA = 3
CONTEXT_SCHEMA = 2
ORIGIN_SCHEMA = 1
MAX_ORIGIN_DEPTH = 32
MAX_SAVED_REPORTS = 4096
MAX_COMPOSITION_ORIGINS = 128


class SavedReader(Protocol):
    """Borrow one admission's structural and shared-parent traversal state."""

    session_failures: dict[Path, list[object]]

    def read(self, path: Path, *, require_all: bool = False) -> dict[str, object]:
        """Read one complete original under this bounded structural traversal."""
        ...

    def shared(
        self, path: Path, *, parents: frozenset[Path] = frozenset()
    ) -> list[dict[str, object]]:
        """Read shared proof under the separate shared-parent traversal."""
        ...

    def admit_shared(self) -> list[dict[str, object]]:
        """Admit all originals encountered by this structural traversal."""
        ...


def is_session_report(report: Mapping[str, object]) -> bool:
    """Distinguish the current session index from whole-case originals."""
    version = report.get("session_schema")
    return type(version) is int and version == SESSION_SCHEMA


def complete_inventory(
    rows: Sequence[Mapping[str, object]], selection: ImageSelection
) -> bool:
    """Compare passed canonical IDs with the complete applicable inventory."""
    required = {
        case.id for case in resolve_selectors(("all",)) if case.applicable(selection)
    }
    complete = {
        text(row.get("case_id")) for row in rows if row.get("status") == "passed"
    }
    return complete == required


def same_facts(left: object, right: object) -> bool:
    """Retained structured facts compare recursively, including scalar types."""
    return (
        assess_preservation({"value": left}, {"value": right}).get("equivalent") is True
    )
