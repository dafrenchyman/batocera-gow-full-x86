"""Serial failure barriers and independent owned cleanup."""

from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.coordination import Coordinator
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


def test_owned_container_departure_ends_startup_without_opening_input(
    tmp_path: Path,
) -> None:
    """A known startup exit is a case failure, not uncertainty about creation."""

    class ExitedDuringStartup(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            if self.running and not self.leased:
                self.running = self.container = self.lobby = False
                return {"files": {}}
            return super().evidence(request)

    world = ExitedDuringStartup(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    assert sequence(row["errors"])[0] == (
        "Owned container exited before startup completed"
    )
    assert record(row["cleanup"])["status"] == "passed"
    assert "input" not in world.effects
    assert report["cleanup_complete"] is True


def test_family_activity_is_preserved_without_blocking_owned_cases(
    tmp_path: Path,
) -> None:
    """A foreign session alone does not authorize refusal or family-app mutation."""
    world = World(FakeClock())
    world.busy = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "visual review pending"
    assert world.busy is True
    assert world.effects.count("create") == 2
    assert world.effects.count("remove_state") == 2


@pytest.mark.parametrize("running", [False, True])
def test_foreign_container_binding_the_owned_home_stops_input(
    tmp_path: Path, *, running: bool
) -> None:
    """A stopped container can still reference owned state and is not harmless."""

    class CollisionWorld(World):
        def snapshot(self) -> dict[str, object]:
            observed = super().snapshot()
            if self.active is not None:
                containers = sequence(observed["containers"])
                containers.append(
                    {
                        "id": "b" * 64,
                        "owner": "foreign-owner",
                        "home": [
                            str(
                                Path("/etc/wolf/test-runs")
                                / text(self.active["case_id"])
                            )
                        ],
                        "native": True,
                        "running": running,
                        "paused": False,
                    }
                )
                observed["containers"] = containers
            return observed

    world = CollisionWorld(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert "input" not in world.effects
    assert world.effects.count("create") == 1
    assert record(sequence(report["cases"])[1])["status"] == "not-run"


def test_unhealthy_native_service_prevents_all_allocation_and_input(
    tmp_path: Path,
) -> None:
    """Actual infrastructure failure is nonpassing even with no unrelated session."""
    world = World(FakeClock())
    world.health_failure = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert world.effects == []
    rows = [record(value) for value in sequence(report["cases"])]
    assert [row["status"] for row in rows] == ["failed", "not-run"]
    failure = record(rows[0]["original_failure"])
    assert failure["operation"] == "preflight"
    assert failure["message"] == "Native Wolf/Pulse health or service identity failed"


@pytest.mark.parametrize(
    "fault", ["late_contention", "discovery_loss", "change_identity"]
)
def test_late_activity_or_lost_discovery_stops_subsequent_input_and_cases(
    tmp_path: Path, fault: str
) -> None:
    """Interruptions do not delete foreign resources or start another case."""
    world = World(FakeClock())
    setattr(world, fault, True)
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert report["interruption"] is not None
    assert world.effects.count("create") == 1
    assert world.effects.count("input") == 1
    assert "release" in world.effects
    assert record(sequence(report["cases"])[1])["status"] == "not-run"


@pytest.mark.parametrize(
    "fault",
    [
        "bad_isolation",
        "bad_report",
        "missing_receiver",
        "capture_loss",
        "withhold_report",
        "fail_collect",
    ],
)
def test_failed_prerequisite_assertion_or_evidence_cannot_pass(
    tmp_path: Path, fault: str
) -> None:
    """Malformed/missing assertions and evidence are not repaired by cleanup."""
    world = World(FakeClock())
    setattr(world, fault, True)
    _, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    assert report["status"] == "failed"
    assert world.effects.count("create") == 1
    assert "release" in world.effects
    if fault == "bad_isolation":
        assert "input" not in world.effects
    assert "remove_state" in world.effects
    if fault == "capture_loss":
        case = record(sequence(report["cases"])[0])
        assert case["behavior"] == "passed"
        assert case["diagnostics"] == "failed"


def test_lost_create_response_recovers_observed_owned_container_but_never_retries(
    tmp_path: Path,
) -> None:
    """Owned cleanup cannot authorize another case without service preservation."""
    world = World(FakeClock())
    world.lost_create = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    creates = [r for r in world.requests if r["action"] == "create"]
    assert [r["case_id"] for r in creates] == ["1" * 32 + "-001-frontend"]
    removed = [r["case_id"] for r in world.requests if r["action"] == "remove_state"]
    assert removed == [creates[0]["case_id"]]
    first, later = [record(v) for v in sequence(report["cases"])]
    assert first["status"] == "failed"
    assert record(first["original_failure"])["message"] == "Lost create response"
    assert record(first["cleanup"])["status"] == "passed"
    assert any(
        record(failure)["operation"] == "service-preservation"
        for failure in sequence(first["diagnostic_failures"])
    )
    assert later["case_id"] == "transport/lifecycle"
    assert later["status"] == "not-run"
    assert "input" not in world.effects


def test_late_unobserved_startup_retains_state_even_after_lobby_stop(
    tmp_path: Path,
) -> None:
    """One empty Docker scan is not a cancellation barrier."""
    world = World(FakeClock())
    world.lost_create = world.late_start = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert "stop_lobby" in world.effects
    assert "remove_state" not in world.effects
    row = record(sequence(report["cases"])[0])
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "incomplete"
    assert cleanup["state_removed"] is False
    assert world.effects.count("create") == 1


def test_independent_stop_failure_still_attempts_container_cleanup(
    tmp_path: Path,
) -> None:
    """A failed stop response remains nonpassing even if later cleanup succeeds."""
    world = World(FakeClock())
    world.fail_stop = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert "stop_container" in world.effects
    assert "remove_container" in world.effects
    assert "remove_state" in world.effects
    assert world.effects.count("create") == 1


def test_expired_scenario_has_fresh_finite_cleanup_budgets(tmp_path: Path) -> None:
    """Exact boundary expiry cannot suppress release or teardown."""
    world = World(FakeClock())
    world.withhold_report = True
    coordinator, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    assert not list(coordinator.artifacts.path.rglob("*resolution-contract.json"))
    assert "remove_state" in world.effects
    cleanup_times = [
        row for row in coordinator.timings if str(row["phase"]).endswith(":cleanup")
    ]
    assert cleanup_times
    assert all(
        float(text_value) > 0
        for text_value in [row["call_budget"] for row in cleanup_times]
        if isinstance(text_value, (float, int))
    )


def test_operator_interruption_revokes_input_and_still_cleans(tmp_path: Path) -> None:
    """An interrupted native request cannot open another lease or case."""

    class InterruptedWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "lease":
                msg = "Operator signal"
                raise InterruptedError(msg)
            return super().request(value, timeout)

    world = InterruptedWorld(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert report["interruption"] == "Operator signal"
    assert world.effects.count("create") == 1
    assert "input" not in world.effects
    assert "release" in world.effects
    assert "remove_state" in world.effects


def test_late_allocation_response_retains_unknown_identity(tmp_path: Path) -> None:
    """An effect at a call deadline is not treated as a safe acknowledgement."""

    class LateWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if value.get("action") == "allocate":
                self.clock.sleep(timeout)
            return result

    world = LateWorld(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert world.effects == ["allocate"]
    first = record(sequence(report["cases"])[0])
    assert record(first["cleanup"])["status"] == "incomplete"
    assert record(sequence(report["cases"])[1])["status"] == "not-run"


def test_local_evidence_collision_cannot_suppress_owned_teardown(
    tmp_path: Path,
) -> None:
    """Real publication failure leaves foreign evidence untouched and fails."""
    world = World(FakeClock())
    run_id = "4" * 32
    artifacts = Artifacts(tmp_path, run_id)
    foreign = b"previous owner's evidence"
    artifacts.put("frontend-startup.json", foreign)
    coordinator = Coordinator(
        config(("frontend/full",)), world, world.clock, artifacts, run_id
    )
    try:
        report = coordinator.run()
    finally:
        artifacts.close()
    assert report["status"] == "failed"
    assert (tmp_path / run_id / "frontend-startup.json").read_bytes() == foreign
    assert "remove_state" in world.effects
    assert world.effects.count("create") == 1
