"""Saved SSH recovery deadline, partial evidence and CLI admission contracts."""

import json
import os
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.cli import main
from batocera_gow.host.native.configuration import Budgets, NativeConfig
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.recovery import operation, reconciliation
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.native.transport.delivered import DeliveredTransport
from batocera_gow.host.native_request import Exchange, RecoveryDeadline
from tests.integration.local.native.operations.recovery_fixtures import (
    FilesystemTransport,
)
from tests.integration.local.native.recovery.state_fixtures import (
    allocate_recovery_case,
    recovery_host,
)
from tests.integration.local.native.recovery.workspace_fixtures import (
    saved_development,
    workspace_context,
)
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


class RecoveryDeadlineTransport(DeliveredTransport):
    """Use the real owned subprocess exchange without a network or Docker target."""

    target_kind: str = "ssh"
    target: str = "test-target"
    target_identity: dict[str, str] | None = None

    def __init__(self, transcript: Path, mode: str) -> None:
        """Retain the wire budget seen by the real helper process."""
        super().__init__()
        self.transcript: Path = transcript
        self.mode: str = mode
        self.recovery_exchanges: list[Exchange] = []

    def request_before(
        self, value: dict[str, object], deadline: RecoveryDeadline
    ) -> dict[str, object]:
        """Retain the actual supervisor's observations from each exchange."""
        try:
            return super().request_before(value, deadline)
        finally:
            if self.last_exchange is not None:
                self.recovery_exchanges.append(self.last_exchange)

    def observation_command(self) -> list[str]:
        """Run the checked local deadline fixture across the actual helper pipes."""
        fixture = (
            Path(__file__).parents[1]
            / "transport/executable_fixtures/native_deadline.py"
        )
        return [sys.executable, str(fixture), "0", str(self.transcript), self.mode]


def allocate_saved_reservation(context: RunContext, native: NativeConfig) -> Path:
    """Allocate and retain only this original reservation before interruption."""
    artifacts = context.artifacts
    coordinator = Coordinator(
        config=native,
        transport=FilesystemTransport(),
        clock=SystemClock(),
        artifacts=artifacts,
        run_id=artifacts.path.name,
    )
    coordinator.context = context
    coordinator.preflight = coordinator.call(
        "image_preflight", coordinator.clock.now() + 2
    )
    reservation = allocate_recovery_case(coordinator)
    context.settled("interrupted", cleanup_complete=False)
    return reservation


@pytest.fixture
def interrupted_ssh_origin(
    tmp_path: Path, development_workspace: Path
) -> tuple[Path, Path, Path, Path]:
    """Capture original-owned state and a frozen workspace before control is lost."""
    host_root, _foreign = recovery_host(tmp_path)
    native = replace(
        config(),
        host_root=str(host_root),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
        budgets=Budgets(),
    )
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = workspace_context(
            artifacts=artifacts, workspace=development_workspace, native=native
        )
        development = saved_development(development_workspace)
        context.state["development"] = development
        reservation = allocate_saved_reservation(context, native)
        origin = artifacts.path
    with Artifacts(origin.parent, uuid.uuid4().hex) as artifacts:
        unrelated = RunContext(
            artifacts,
            {
                key: context.state[key]
                for key in (
                    "image",
                    "build_id",
                    "target",
                    "target_kind",
                    "target_identity",
                    "host_root",
                    "configuration",
                )
            },
        )
        other_reservation = allocate_saved_reservation(unrelated, native)
    return origin, reservation, Path(str(development["path"])), other_reservation


def test_saved_ssh_cleanup_settles_case_and_reservation_without_terminal_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing probe JSON must not spend the deadline needed for owned teardown."""
    host_root, foreign = recovery_host(tmp_path)
    clock = FakeClock()
    clock.value = SystemClock().now()
    monkeypatch.setattr(operation, "SystemClock", lambda: clock)
    monkeypatch.setattr(reconciliation, "SystemClock", lambda: clock)
    world = World(clock)
    world.withhold_report = True
    saw_partial_evidence = False

    class Transport(FilesystemTransport):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Keep reservation operations real and stand in for the Wolf session."""
            if str(value["action"]).startswith("image_"):
                return super().request(value, timeout)
            return world.request(value, timeout)

        def request_before(
            self, value: dict[str, object], deadline: RecoveryDeadline
        ) -> dict[str, object]:
            nonlocal saw_partial_evidence
            timeout = deadline.remaining(clock.now())
            if value["action"] == "collect":
                if saw_partial_evidence:
                    # A later transfer can occupy its full wire deadline.
                    clock.sleep(timeout)
                    message = "Probe report still missing"
                    raise TimeoutError(message)
                saw_partial_evidence = True
            return self.request(value, timeout)

    transport = Transport()
    session = replace(config(("frontend/full",)), host_root=str(host_root), roots=None)
    image = replace(session, session_required=False, uid=os.getuid(), gid=os.getgid())
    scope = {
        "target": transport.target,
        "target_kind": transport.target_kind,
        "target_identity": transport.target_identity,
        "host_root": str(host_root),
        "image": image.image,
        "build_id": image.build_id,
        "selection": image.image_selection.record(),
    }
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as outer:
        outer_context = RunContext(
            outer, scope | {"configuration": image.context_record()}
        )
        reservation = allocate_saved_reservation(outer_context, image)
        child_id = uuid.uuid4().hex
        outer_context.state["case_directories"] = [child_id]
        outer_context.commit()
        with Artifacts(
            outer.path, child_id, parent=outer, case_id="frontend/full"
        ) as child:
            case_context = RunContext(
                child, scope | {"configuration": session.context_record()}
            )
            coordinator = Coordinator(session, transport, clock, child, child_id)
            coordinator.context = case_context
            coordinator.preflight = coordinator.call("preflight", clock.now() + 2)
            case = NativeCase(
                "frontend",
                child_id + "-001-frontend",
                uuid.uuid4().hex * 2,
                {},
                {},
                canonical_id="frontend/full",
            )
            coordinator.call("allocate", clock.now() + 2, case)
            case_context.settled("interrupted", cleanup_complete=False)
    originals = {
        directory / "run-context.json": (directory / "run-context.json").read_bytes()
        for directory in (outer.path, child.path)
    }

    result = reconcile_run(
        outer.path,
        operation="cleanup",
        transport=transport,
        target=transport.target,
        authorized_target=transport.target,
        host_root=str(host_root),
        authorized_root=str(host_root),
        enabled=True,
        output_root=tmp_path / "reconciliation",
        recovery_timeout_seconds=8.0,
    )

    assert result["status"] == "completed"
    statuses = {
        record(row)["role"]: record(row)["status"]
        for row in sequence(result["resources"])
    }
    assert statuses == {"session-case": "cleaned", "image-reservation": "cleaned"}
    assert case.case_id in world.cleaned
    assert not reservation.exists()
    assert foreign.read_bytes() == b"operator-state"
    evidence = Path(str(result["artifact_directory"]))
    assert list(evidence.rglob("frontend-startup.json"))
    assert not list(evidence.rglob("*probe.json"))
    assert result["acceptance_complete"] is False
    assert result["test_execution_resumed"] is False
    assert all(path.read_bytes() == data for path, data in originals.items())


@pytest.mark.parametrize("recovery_seconds", [None, 3.0])
def test_saved_ssh_cleanup_shares_explicit_deadline_across_real_exchanges(
    interrupted_ssh_origin: tuple[Path, Path, Path, Path],
    tmp_path: Path,
    recovery_seconds: float | None,
) -> None:
    """The real wire budget decreases; omission keeps the saved call limit."""
    origin, reservation, snapshot, unrelated = interrupted_ssh_origin
    host_root = reservation.parent.parent
    transport = RecoveryDeadlineTransport(
        tmp_path / "wire.jsonl", "expire" if recovery_seconds is not None else "quick"
    )
    saved = origin / "run-context.json"
    original = saved.read_bytes()
    result = reconcile_run(
        directory=origin,
        operation="cleanup",
        transport=transport,
        target=transport.target,
        authorized_target=transport.target,
        host_root=str(host_root),
        authorized_root=str(host_root),
        enabled=True,
        recovery_timeout_seconds=recovery_seconds,
    )
    assert result["status"] == "incomplete"
    wire = [json.loads(line) for line in transport.transcript.read_text().splitlines()]
    preflight, removal = [row for row in wire if row[0] != "retention_inspect"]
    assert preflight[0] == "image_preflight"
    assert removal[0] == "image_remove_state"
    assert transport.last_exchange is not None
    if recovery_seconds is None:
        assert preflight[1] == pytest.approx(14.5, abs=0.05)
        assert removal[1] == 14.5
        assert wire == [
            ["retention_inspect", 14.0],
            preflight,
            removal,
            ["retention_inspect", 14.0],
        ]
    else:
        assert wire == [preflight, removal]
        first, second = transport.recovery_exchanges
        assert first.facts["settlement_deadline"] == second.facts["settlement_deadline"]
        assert 0 < removal[1] < preflight[1] < recovery_seconds
        resource = record(sequence(result["resources"])[0])
        refusal = record(resource["original_failure"])
        assert refusal["message"] == "Native operation failed closed: native/deadline"
        assert transport.last_exchange.facts["settled"] is True
        assert transport.last_exchange.facts["payload_received"] is True
    workspace = record(sequence(result["resources"])[-1])
    assert workspace["cleanup_complete"] is False
    assert "non_use_verified" not in workspace
    assert reservation.is_dir()
    assert unrelated.is_dir()
    assert snapshot.is_dir()
    assert (host_root / "protected-foreign").read_bytes() == b"operator-state"
    assert saved.read_bytes() == original


@pytest.mark.parametrize(
    ("status", "cleanup_complete"), [("interrupted", False), ("passed", True)]
)
def test_cli_recovery_timeout_upper_bound_requires_unsettled_ssh_origin(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    status: str,
    *,
    cleanup_complete: bool,
) -> None:
    """A real saved origin admits 120 seconds only while recovery is unresolved."""
    host_root, _foreign = recovery_host(tmp_path)
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host_root),
            },
        )
        context.settled(status, cleanup_complete=cleanup_complete)
        saved = artifacts.path / "run-context.json"
        original = saved.read_bytes()
        result = main(
            [
                "cleanup",
                "--from-run",
                str(artifacts.path),
                "--recovery-timeout-seconds",
                "120",
                "--authorize-native",
                "--ssh-target",
                "test-target",
                "--native-authorized-target",
                "test-target",
                "--host-root",
                str(host_root),
                "--native-authorized-root",
                str(host_root),
                "--output",
                str(tmp_path / "independent"),
            ]
        )
        assert saved.read_bytes() == original
    observed = capsys.readouterr()
    if cleanup_complete:
        assert result == 2
        assert not (tmp_path / "independent").exists()
    else:
        assert result == 0
        assert json.loads(observed.out)["status"] == "completed"
