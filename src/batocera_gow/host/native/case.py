"""Observed native case state shared by execution and retained readers."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from batocera_gow.host.renderer_provider_observation import ProviderObservation


@dataclass
class NativeCase:
    """Observed ownership and lifecycle evidence for exactly one native home."""

    name: str
    case_id: str
    token: str
    payload: dict[str, object]
    runner: dict[str, object]
    pin: dict[str, object] | None = None
    lobby_id: str | None = None
    container_id: str | None = None
    create_dispatched: bool = False
    pulse_inspection: dict[str, object] | None = None
    pulse_absence: dict[str, object] | None = None
    pulse_exits: list[dict[str, object]] = field(default_factory=list)
    startup_resolved: bool = False
    gate_open: bool = False
    report: dict[str, object] | None = None
    startup_observations: list[dict[str, object]] = field(default_factory=list)
    startup_observations_truncated: bool = False
    captures: dict[str, str] = field(default_factory=dict)
    evidence_directory: Path | None = None
    source_bytes: dict[str, bytes] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    cleanup: dict[str, object] = field(
        default_factory=lambda: {"status": "not-run", "attempts": []}
    )
    isolation: dict[str, object] | None = None
    keyboard_binding: dict[str, object] | None = None
    keyboard_observation: dict[str, object] | None = None
    transport_binding: dict[str, object] | None = None
    transport_observation: dict[str, object] | None = None
    transport_consumers: dict[str, object] | None = None
    transport_checks: list[dict[str, object]] = field(default_factory=list)
    transport_expected: dict[str, object] = field(default_factory=dict)
    stock_game_stop_receipt: dict[str, object] | None = None
    interruption: str | None = None
    canonical_id: str | None = None
    reached_stages: list[str] = field(default_factory=list)
    original_failure: dict[str, object] | None = None
    diagnostic_failures: list[dict[str, object]] = field(default_factory=list)
    blocked_reason: str | None = None
    behavior_passed: bool = False
    provider_observer: "ProviderObservation | None" = None
    provider_settled: bool = False
