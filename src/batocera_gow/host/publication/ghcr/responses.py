"""Bounded registry response and safe transfer-failure contracts."""

# WireError refers to the Response class declared later in this module.
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping

    from batocera_gow.host.remote_payload.json_data import Json


@dataclass(frozen=True)
class TransferDiagnostics:
    """Keep bounded client observations, never a response header value or URL."""

    phase: str
    body_bytes_to_client: int
    body_bytes_sent: int | None
    headers_elapsed_ms: int | None

    def record(self) -> dict[str, Json]:
        """Serialize only allowlisted failure diagnostics."""
        return {
            "phase": self.phase,
            "body_bytes_to_client": self.body_bytes_to_client,
            "body_bytes_sent": self.body_bytes_sent,
            "headers_elapsed_ms": self.headers_elapsed_ms,
        }


class WireError(RuntimeError):
    """Report a safe error and whether the local client stopped."""

    def __init__(
        self,
        message: str,
        *,
        settled: bool = True,
        diagnostics: TransferDiagnostics | None = None,
        ack_candidate: Response | None = None,
    ) -> None:
        """Record a fixed diagnostic and the independently observed local result."""
        super().__init__(message)
        self.settled = settled
        self.diagnostics = diagnostics
        self.ack_candidate = ack_candidate


@dataclass(frozen=True)
class Response:
    """One terminal HTTP response; its repr excludes headers and body."""

    status: int
    headers: Mapping[str, str] = field(repr=False)
    body: bytes = field(default=b"", repr=False)

    def __post_init__(self) -> None:
        """Normalize header names at the protocol seam."""
        headers = {name.lower(): value for name, value in self.headers.items()}
        object.__setattr__(self, "headers", MappingProxyType(headers))


class RegistryWire(Protocol):
    """Execute one registry request without retries or redirects."""

    def request(
        self,
        method: str,
        target: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
        timeout: float,
    ) -> Response:
        """Send a request within its timeout and return a bounded response."""
        ...
