"""Effect-free diagnostic eligibility and original recorded retirement status."""

from pathlib import Path

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.reports.retirement_records import (
    RetirementIncompleteError,
    read_optional_retirement_record,
    read_retention_record,
    read_retirement_completion,
    read_retirement_receipt,
    verify_retention_member,
)
from batocera_gow.host.native.retention.originals import (
    admit_original_report,
    reviewed_original,
)
from batocera_gow.host.native.retention.policy import RetentionPolicy


def preview_retention(
    directory: Path, *, policy: RetentionPolicy, now: float
) -> dict[str, object]:
    """Read eligibility and typed retirement state without effects or queries."""
    directory = directory.absolute()
    try:
        receipt = read_retirement_receipt(directory)
    except RetirementIncompleteError as error:
        completion = read_retirement_completion(directory)
        if completion is None:
            message = "Diagnostic completion changed during preview"
            raise NativeError(message) from error
        reason = completion["reason"]
        return {
            "directory": str(directory),
            "eligibility": reason,
            "retirement": {
                "status": "incomplete",
                "reason": reason,
                "error": type(error).__name__,
            },
        }
    if receipt is not None:
        return {
            "directory": str(directory),
            "eligibility": receipt["reason"],
            "retirement": {"status": "retired", "reason": receipt["reason"]},
        }
    for name in ("retention-intent.json", "retention-outcome.json"):
        if read_optional_retirement_record(directory, name) is not None:
            message = "Diagnostic retirement has no original completion"
            raise NativeError(message)
    context = read_retention_record(directory / "run-context.json")
    _owner, members = retention_registration(directory)
    for name, expected in members.items():
        verify_retention_member(directory, name, expected)
    _path, report, _assessments, _cases = admit_original_report(
        directory, context=context
    )
    return {
        "directory": str(directory),
        "eligibility": policy.eligibility(
            context=context, now=now, reviewed=reviewed_original(report)
        ),
        "retirement": None,
    }
