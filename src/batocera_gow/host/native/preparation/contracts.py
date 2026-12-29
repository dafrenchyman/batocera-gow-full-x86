"""Borrow the serial session's original state without owning its lifecycle."""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol

from batocera_gow.host.development.snapshot import DevelopmentSnapshot
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.contracts import Transport
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.delivery.contracts import ImageRetirement
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.host.qualification.parent_checks import ParentInputChecks
from batocera_gow.runtime.integration_cases import CaseDefinition


class SessionCleanup(ImageRetirement, Protocol):
    """Borrow already-authorized output and image retirement operations."""

    @property
    def output(self) -> OutputRetention:
        """Use the original output owner's reference observations."""
        ...

    def retire_output(self) -> dict[str, object]:
        """Retire eligible output while preserving the selected build."""
        ...


class SessionState(Protocol):
    """Expose current foreground state to preparation and evidence operations.

    Implementations keep the only mutable state and finalizer. Borrowers update
    these same attributes; this contract creates no session or resource owner.
    """

    config: NativeConfig
    parent_input: ParentInputChecks
    report_evidence: dict[str, object]
    preparation: dict[str, object]
    blocked: str | None
    retain_reservation: bool
    running: bool
    reservation: tuple[Coordinator, NativeCase] | None
    development: DevelopmentSnapshot | None
    development_workspace: Path | None
    development_workspace_pin: list[int] | None
    remote_development_started: bool
    retention_started: bool
    local_namespace_started: bool
    local_namespace_removed: bool

    @property
    def snapshot(self) -> BuildSnapshot:
        """Read the original verified image selection."""
        ...

    @property
    def transport(self) -> Transport:
        """Use the already-selected target boundary."""
        ...

    @property
    def images(self) -> LocalImages:
        """Use the selected local image inspection boundary."""
        ...

    @property
    def artifacts(self) -> Artifacts:
        """Publish through the original foreground evidence owner."""
        ...

    @property
    def context(self) -> RunContext:
        """Update the original durable foreground checkpoint."""
        ...

    @property
    def workflow_cleanup(self) -> SessionCleanup | None:
        """Borrow the invocation's existing retirement authorization."""
        ...

    @property
    def definitions(self) -> Sequence[CaseDefinition]:
        """Read the prepared selector inventory in its original order."""
        ...

    @property
    def applicable(self) -> Mapping[str, CaseDefinition]:
        """Read the selected image's applicable case declarations."""
        ...

    @property
    def reports(self) -> Mapping[str, dict[str, object]]:
        """Read completed case outcomes without a second report inventory."""
        ...

    @property
    def psx_selections(self) -> dict[str, dict[str, object]]:
        """Retain paired renderer selections in the original shared mapping."""
        ...

    @property
    def emergency_contexts(self) -> list[Path]:
        """Append original independent publication locations."""
        ...

    @property
    def session_required(self) -> bool:
        """Read whether preparation admitted session services."""
        ...

    @property
    def invocation_deadline(self) -> float:
        """Keep the original absolute foreground deadline."""
        ...

    def coordinator(
        self, *, config: NativeConfig, artifacts: Artifacts, run_id: str
    ) -> Coordinator:
        """Construct a case owner using the foreground's clock and transport."""
        ...

    def finish(self) -> dict[str, object]:
        """Enter the sole foreground finalizer with its original retry guard."""
        ...
