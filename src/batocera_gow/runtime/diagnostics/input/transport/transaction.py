"""Borrow one transport transaction without importing its orchestrator or helpers."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import os
    import subprocess
    from pathlib import Path

    from batocera_gow.runtime.input.process_pins import OwnedProcess
    from batocera_gow.runtime.input.sources import EventNode, Source

    from .contracts import DiagnosticOwner
    from .legacy import LegacyDiagnosticOwner


class _PreparationOperations(Protocol):
    """Read pinned preparation facts through the owner's existing helper."""

    def final_state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        """Observe the current final identity and its consumer admission."""
        ...

    def context_file(self) -> dict[str, object] | None:
        """Observe the selected owner's context record."""
        ...


class _EvidenceOperations(Protocol):
    """Publish through the owner's existing receipt helper."""

    def observer(self) -> dict[str, object]:
        """Describe the pinned compositor or legacy Worker."""
        ...

    def publish(self) -> None:
        """Publish the transaction's current root and durable receipts."""
        ...

    def publish_durable(self, payload: bytes) -> None:
        """Retain the exact receipt bytes in the owned durable result."""
        ...


class _DestructionOperations(Protocol):
    """Observe and settle removal through the owner's existing helper."""

    def terminal_observation(self) -> dict[str, object]:
        """Require actual creator, kernel, metadata and consumer FD absence."""
        ...

    def kill_final_creator(
        self, *, source: "Source", evidence: dict[str, object], deadline_ns: int
    ) -> None:
        """Signal and settle the pinned final creator by the existing deadline."""
        ...

    def observe_final_removal(
        self,
        evidence: dict[str, object],
        *,
        started_ns: int,
        deadline_ns: int,
        metadata_path: "Path",
        kernel: "tuple[EventNode, os.stat_result]",
    ) -> None:
        """Retain complete withdrawal observations within the removal deadline."""
        ...


class _PhaseOperations(Protocol):
    """Observe ordered events through the owner's existing phase helper."""

    def collect(
        self, duration: float
    ) -> tuple[dict[str, list[list[int]]], dict[str, bool]]:
        """Drain the independent readers under their liveness and event bounds."""
        ...

    @staticmethod
    def phase_values(operation: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Return the exact shortcut and final edge values for this phase."""
        ...

    def final_reader_removed(
        self, record: dict[str, object], removed: dict[str, bool]
    ) -> None:
        """Retain actual final-reader ENODEV separately from creator settlement."""
        ...

    def phase_state(
        self,
        operation: str,
        record: dict[str, object],
        events: dict[str, list[list[int]]],
        removed: dict[str, bool],
    ) -> None:
        """Validate exact observed edges and held keys for the ordered phase."""
        ...


class _SenderOperations(Protocol):
    """Operate the existing pad and settle the transaction's stock helper."""

    def chord(self, *, pressed: bool) -> None:
        """Send the fixed chord through the already-owned pad."""
        ...

    def stop_api(self) -> None:
        """Settle the owned stock helper and retain its cleanup receipt."""
        ...


class TransportTransaction(Protocol):
    """Borrow the diagnostic's live state without owning cleanup or finalization."""

    final: dict[str, object]
    admission: list[dict[str, object]]
    node_info: "os.stat_result | None"
    source_removed: bool
    final_removed: bool
    shortcut_killed: bool
    terminal: bool
    terminal_deadline: float | None
    durable_identity: tuple[int, int, int] | None
    durable_payload: bytes | None
    status: str
    api: "subprocess.Popen[bytes] | None"
    api_pin: "OwnedProcess | None"
    final_reader: int | None
    shortcut_reader: int | None
    shortcut: dict[str, object]

    @property
    def service(self) -> "DiagnosticOwner | LegacyDiagnosticOwner":
        """Borrow the original production authority without replacing it."""
        ...

    @property
    def binding(self) -> dict[str, object]:
        """Read the transport binding retained at preparation."""
        ...

    @property
    def compositor(self) -> dict[str, object]:
        """Read the pinned compositor or legacy Worker receipt."""
        ...

    @property
    def peer_identity(self) -> dict[str, object]:
        """Read the original receiver identity used in publication."""
        ...

    @property
    def cases(self) -> list[dict[str, object]]:
        """Read ordered case receipts finalized by the diagnostic owner."""
        ...

    @property
    def error(self) -> str | None:
        """Read the failure retained by the diagnostic owner."""
        ...

    @property
    def removals(self) -> dict[str, object]:
        """Borrow the shared removal and cleanup evidence records."""
        ...

    @property
    def preparation(self) -> dict[str, object] | None:
        """Read the owner's original prepared receipt."""
        ...

    @property
    def inputs(self) -> _PreparationOperations:
        """Borrow the existing final-admission and context observer."""
        ...

    @property
    def evidence(self) -> _EvidenceOperations:
        """Borrow the existing root and durable receipt publisher."""
        ...

    @property
    def destruction(self) -> _DestructionOperations:
        """Borrow the existing pinned-creator removal observer."""
        ...

    @property
    def phases(self) -> _PhaseOperations:
        """Borrow the existing bounded kernel-event observer."""
        ...

    @property
    def sender(self) -> _SenderOperations:
        """Borrow the existing fixed-chord and stock-helper operations."""
        ...

    def guard(self) -> None:
        """Revalidate the owner's live binding, pins, deadline and admission."""
        ...
