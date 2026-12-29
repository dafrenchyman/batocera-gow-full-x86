"""Inspected Pulse routes, protected service health and withdrawal."""

from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.reports.saved import validate_saved_run
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_rows,
)
from tests.integration.local.native.validation.audio.fixtures import (
    FIXTURE_PULSE_SERVER,
    observe,
    pulse_idle_fallback,
    pulse_replacing_fallback,
    pulse_response,
    pulse_with_lobby,
)
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize(
    "fault",
    [
        "missing-route",
        "foreign-app",
        "lingering-route",
        "measured-latency",
        "invalid-latency",
        "protected-change",
    ],
)
def test_live_pulse_preservation_keeps_cleanup_and_private_evidence(
    tmp_path: Path, fault: str
) -> None:
    """Reject unproven ownership and withdrawal without masking real cleanup."""

    class FaultyPulseWorld(World):
        @override
        def inspection(self, request: dict[str, object]) -> dict[str, object]:
            result = super().inspection(request)
            if fault == "foreign-app":
                container = record(result["container"])
                configuration = record(container["Config"])
                configuration["Env"] = [
                    value
                    for value in sequence(configuration["Env"])
                    if not text(value).startswith("PULSE_SINK=")
                ] + ["PULSE_SINK=virtual_sink_unrelated"]
                container["Config"] = configuration
                result["container"] = container
            return result

        @override
        def snapshot(self) -> dict[str, object]:
            snapshot = super().snapshot()
            health = record(snapshot["health"])
            if self.running and fault == "missing-route":
                health["pulse_audio"] = observe(pulse_response(FIXTURE_PULSE_SERVER))
            if self.leased and not self.running and fault == "lingering-route":
                health["pulse_audio"] = observe(pulse_with_lobby())
            if (
                self.leased
                and self.running
                and fault in ("measured-latency", "invalid-latency", "protected-change")
            ):
                response = pulse_with_lobby()
                rows = fixture_rows(response["sinks"])
                rows[0]["latency"] = {
                    "actual": False if fault == "invalid-latency" else 5510.0,
                    "configured": 5000.0,
                }
                fixture_rows(response["sources"])[0]["state"] = "IDLE"
                fixture_rows(response["modules"])[1]["usage_counter"] = "3"
                if fault == "protected-change":
                    rows[0]["description"] = "Changed protected sink"
                response["sinks"] = rows
                health["pulse_audio"] = observe(response)
            snapshot["health"] = health
            return snapshot

    world = FaultyPulseWorld(FakeClock())
    coordinator, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    path = coordinator.artifacts.path / "report.json"
    if fault == "measured-latency":
        assert report["status"] == "passed"
        assert validate_saved_run(path) == report
        return
    assert report["status"] == "failed"
    with pytest.raises(NativeError, match="Saved shared-run failure is unresolved"):
        validate_saved_run(path)
    (row,) = [record(value) for value in sequence(report["cases"])]
    assert record(row["cleanup"])["status"] == "passed"
    if fault in ("missing-route", "foreign-app"):
        assert "input" not in world.effects
        assert report["interruption"] == (
            "Running owned lobby has no unique original configured Pulse route"
            if fault == "missing-route"
            else "Pulse route is unproven for the inspected owned container"
        )
    else:
        assert row["behavior"] == "passed"
        assert any(
            record(failure)["operation"] == "service-preservation"
            for failure in sequence(row["diagnostic_failures"])
        )
    assert all(
        (coordinator.artifacts.path / text(origin)).is_file()
        for origin in sequence(report["service_health_observations"])
    )


@pytest.mark.parametrize("selector", ["transport/lifecycle", "transport"])
def test_live_selected_session_restores_idle_pulse_fallback(
    tmp_path: Path, selector: str
) -> None:
    """A Wolf lobby temporarily replaces the real idle default in both readers."""

    class IdlePulseWorld(World):
        @override
        def snapshot(self) -> dict[str, object]:
            snapshot = super().snapshot()
            active = self.lobby and self.running
            response = (
                pulse_replacing_fallback()
                if active
                else pulse_idle_fallback(
                    owner=34 if self.leased else 12,
                    rate=48000 if self.leased else 44100,
                )
            )
            snapshot["health"] = {
                **record(snapshot["health"]),
                "pulse_audio": observe(response),
            }
            return snapshot

    coordinator, report = execute(
        tmp_path, IdlePulseWorld(FakeClock()), selectors=(selector,)
    )
    assert report["status"] == "passed"
    assert validate_saved_run(coordinator.artifacts.path / "report.json") == report


@pytest.mark.parametrize("persistent", [False, True], ids=["delayed", "persistent"])
def test_live_pulse_withdrawal_shares_cleanup_deadline(
    tmp_path: Path, *, persistent: bool
) -> None:
    """Wolf may remove the sink after Docker and the lobby are already gone."""

    class DelayedPulseWorld(World):
        first_empty: float | None = None

        @override
        def snapshot(self) -> dict[str, object]:
            snapshot = super().snapshot()
            if not self.leased:
                return snapshot
            now = self.clock.now()
            if not self.lobby and not self.container and self.first_empty is None:
                self.first_empty = now
            if persistent or self.first_empty is None or now - self.first_empty < 1.0:
                response = pulse_with_lobby()
                if not self.running:
                    response["routes"] = sequence(response["routes"])[:1]
                snapshot["health"] = {
                    **record(snapshot["health"]),
                    "pulse_audio": observe(response),
                }
            return snapshot

    world = DelayedPulseWorld(FakeClock())
    coordinator, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    (row,) = sequence(report["cases"])
    cleanup = record(record(row)["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["state_removed"] is True
    assert world.effects.count("create") == 1
    assert world.effects.count("remove_container") == 1
    assert world.effects.count("remove_state") == 1
    assert world.first_empty is not None
    # The first container-removal poll already used 0.5s of the 4s budget.
    assert world.clock.now() - world.first_empty == (3.5 if persistent else 1.0)
    path = coordinator.artifacts.path / "report.json"
    if persistent:
        assert report["status"] == "failed"
        assert report["interruption"] == (
            "Owned Pulse lobby route is still present after teardown"
        )
        with pytest.raises(NativeError, match="Saved shared-run failure is unresolved"):
            validate_saved_run(path)
    else:
        assert report["status"] == "passed"
        assert validate_saved_run(path) == report
