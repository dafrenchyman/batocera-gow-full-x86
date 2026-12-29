"""Mutable serial execution state borrowed by focused native operations."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.contracts import Clock, Transport
from batocera_gow.host.native.reports.retained import RetainedEvidence
from batocera_gow.host.native.validation.audio_contracts import PulseSample
from batocera_gow.host.native_request import RecoveryDeadline
from batocera_gow.runtime.integration_cases import CaseDefinition


class CoordinationState(Protocol):
    """Borrow the actual foreground owner; no copied state or cleanup authority."""

    config: NativeConfig
    transport: Transport
    clock: Clock
    artifacts: Artifacts | RetainedEvidence
    run_id: str
    recovery_deadline: RecoveryDeadline | None
    report_artifact_root: Path
    wolf_id: str | None
    service_health_observations: list[str]
    pulse_samples: list[PulseSample]
    previous_pulse_sample: PulseSample | None
    service_health: dict[str, object]
    interrupted: str | None
    replay_selections: dict[str, dict[str, object]]
    phase: str
    timings: list[dict[str, object]]
    cases: list[NativeCase]
    preflight: dict[str, object]
    parent_input: dict[str, object] | None
    parent_input_evidence: str | None
    parent_input_environment: Mapping[str, str]
    context: RunContext | None
    retention_snapshot: dict[str, object] | None
    original_retention: dict[str, object] | None
    original_retention_upload: dict[str, object] | None
    active_definition: CaseDefinition | None
    invocation_deadline: float

    def base(self, action: str, case: NativeCase | None = None) -> dict[str, object]:
        """Assemble the current owned request."""
        ...

    def call(
        self,
        action: str,
        deadline: float,
        case: NativeCase | None = None,
        **values: object,
    ) -> dict[str, object]:
        """Dispatch under the original deadlines and adopt ownership first."""
        ...

    def pause(self, deadline: float) -> None:
        """Wait without exceeding the original phase deadline."""
        ...

    def discover(
        self,
        deadline: float,
        case: NativeCase | None,
        *,
        enforce_ownership: bool = True,
    ) -> dict[str, object]:
        """Observe independent owned identities without changing the deadline."""
        ...

    def cleanup_case(self, case: NativeCase) -> None:
        """Attempt each independent cleanup under the actual owner."""
        ...
