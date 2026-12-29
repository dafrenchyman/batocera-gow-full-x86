"""Public-safe lifecycle indexes and aggregate session outcome precedence."""

from collections.abc import Mapping, Sequence

from batocera_gow.common.records import text
from batocera_gow.runtime.integration_cases import get_case

SESSION_SCHEMA = 1
PARENT_CASE_REPORT = "parent-case-report.json"
_SESSION_OUTCOMES = {
    "accepted",
    "blocked",
    "failed",
    "inapplicable",
    "incomplete",
    "interrupted",
    "not-due",
    "not-required",
    "not-run",
    "not-started",
    "passed",
    "running",
    "skipped-no-media",
    "unreviewed",
    "visual review pending",
}
_SESSION_STAGES = {
    "preparation",
    "startup",
    "launcher",
    "rendered",
    "scenario",
    "cleanup",
}


def session_case_summary(row: Mapping[str, object]) -> dict[str, object]:
    """Index one lifecycle without copying its observations or original errors."""
    result: dict[str, object] = {"case_id": get_case(text(row.get("case_id"))).id}
    for key in ("status", "behavior", "diagnostics", "visual_acceptance"):
        value = row.get(key)
        if isinstance(value, str) and value in _SESSION_OUTCOMES:
            result[key] = value
    reached = row.get("reached_stages")
    if isinstance(reached, list):
        result["reached_stages"] = list(
            dict.fromkeys(
                stage
                for stage in reached
                if isinstance(stage, str) and stage in _SESSION_STAGES
            )
        )
    cleanup = row.get("cleanup")
    if isinstance(cleanup, dict) and cleanup.get("status") in ("passed", "incomplete"):
        result["cleanup"] = {"status": cleanup["status"]}
    return result


def aggregate_status(rows: Sequence[Mapping[str, object]]) -> str:
    """Failure outranks incomplete execution, which outranks pending review."""
    statuses = [
        row.get("status") for row in rows if row.get("status") != "inapplicable"
    ]
    if "failed" in statuses:
        return "failed"
    if not statuses:
        return "incomplete"
    if any(
        status in ("blocked", "interrupted", "not-run", "incomplete", "running")
        for status in statuses
    ):
        return "interrupted" if "interrupted" in statuses else "incomplete"
    if "visual review pending" in statuses:
        return "visual review pending"
    return "passed" if all(status == "passed" for status in statuses) else "failed"
