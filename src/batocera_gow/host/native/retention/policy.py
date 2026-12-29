"""Finite diagnostic eligibility, independent of capacity or removal authority."""

from collections.abc import Mapping
from dataclasses import dataclass

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.reports.retirement_records import retention_time

DEFAULT_EXPIRY_SECONDS = 3 * 24 * 60 * 60


@dataclass(frozen=True)
class RetentionPolicy:
    """Positive finite diagnostic eligibility, independent of disk pressure."""

    expiry_seconds: float = DEFAULT_EXPIRY_SECONDS

    def __post_init__(self) -> None:
        """Refuse disabled, negative, nonfinite and boolean expiry settings."""
        if retention_time(self.expiry_seconds) is None:
            message = "Diagnostic expiry must be positive finite seconds"
            raise NativeError(message)

    def eligibility(
        self,
        context: Mapping[str, object],
        *,
        now: float,
        reviewed: bool,
        reconciled: bool = False,
    ) -> str:
        """Describe eligibility only; actual non-use is a separate prerequisite."""
        current = retention_time(now)
        activity = retention_time(context.get("last_activity_utc"))
        if current is None or activity is None or activity > current:
            return "deferred-unknown-clock"
        ended = context.get("ended_utc")
        if ended is not None:
            boundary = retention_time(ended)
            if boundary is None or boundary > activity or boundary > current:
                return "deferred-unknown-clock"
        elif not reconciled:
            return "deferred-unreconciled"
        else:
            boundary = activity
        if reviewed and context.get("status") == "passed" and ended is not None:
            return "reviewed-success"
        return "expired" if current - boundary >= self.expiry_seconds else "retained"
