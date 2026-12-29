"""Effect-free refusal evidence validation shared by live and retained readers."""

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings


def validate_refusal_report(case: NativeCase, *, settings: ValidationSettings) -> None:
    """Require the declared fault and its separately retained refusal."""
    report = case.report
    if report is None:
        message = "Refusal probe lacks its original report"
        raise NativeError(message)
    refusal = record(report.get("expected_refusal", {}))
    fault = record(report.get("intentional_fault", {}))
    if (
        report.get("status") != "failed"
        or refusal.get("status") != "observed"
        or refusal.get("control") != settings.negative_control
        or fault.get("applied") is not True
        or fault.get("control") != settings.negative_control
        or record(report.get("original_failure", {})).get("class") != "TransitionError"
        or record(report.get("cleanup", {})).get("status") != "passed"
        or record(report.get("stock_integrity", {})).get("unchanged") is not True
        or case.name + "-selected.log" not in case.captures
    ):
        message = "Declared refusal boundary was not independently retained"
        raise NativeError(message)
    if settings.negative_control == "launcher-error" and (
        case.stock_game_stop_receipt is not None
        or case.name + "-stock-game-stop-receipt.json" in case.captures
    ):
        message = "Stock launcher refusal unexpectedly reached gameStop"
        raise NativeError(message)
