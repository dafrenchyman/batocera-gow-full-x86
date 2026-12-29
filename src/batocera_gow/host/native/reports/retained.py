"""Read-only retained evidence without execution or publication authority."""

from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError


@dataclass(frozen=True)
class RetainedEvidence:
    """Borrow an evidence directory without publication or execution authority."""

    path: Path

    def put(
        self,
        name: str,  # noqa: ARG002 - required publication protocol keyword.
        data: bytes,  # noqa: ARG002 - read-only implementation refuses all writes.
    ) -> None:
        """Refuse publication during local-only evidence consumption."""
        msg = "Historical evidence validation cannot publish artifacts"
        raise NativeError(msg)

    def request(
        self,
        value: dict[str, object],  # noqa: ARG002 - required transport keyword.
        timeout: float,  # noqa: ARG002 - read-only implementation refuses requests.
    ) -> dict[str, object]:
        """Refuse any attempt to turn historical validation into native execution."""
        msg = "Historical evidence validation cannot execute native operations"
        raise NativeError(msg)

    def close(self) -> None:
        """Refuse closing a borrowed historical evidence directory."""
        msg = "Historical evidence validation owns no publication descriptor"
        raise NativeError(msg)
