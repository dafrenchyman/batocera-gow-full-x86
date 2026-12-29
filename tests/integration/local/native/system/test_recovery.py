"""Test recovery."""

import json
import os
import subprocess
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.recovery.operation import reconcile_run
from tests.integration.local.native.system.protocol_fixtures import (
    DeliveredFailureTransport,
    SystemProtocolTransport,
    configured,
    install_delivered_image,
)
from tests.integration.local.native.validation.coordination_fixtures import config

FIXTURE = Path(__file__).parent / "executable_fixtures/docker_protocol.py"


@pytest.mark.parametrize("interrupt", [False, True])
def test_full_device_free_failure_lifecycle_retains_actual_probe_refusal_and_cleans(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    interrupt: bool,
) -> None:
    """The maintained probe refuses non-PID1 without fabricated success."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        coordinator = Coordinator(
            config=native,
            transport=SystemProtocolTransport(interrupt=interrupt),
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        result = coordinator.run()
        assert result["status"] == "failed"
        assert result["acceptance_complete"] is False
        assert result["cleanup_complete"] is True
        rows = sequence(result["cases"])
        assert len(rows) == 1
        row = record(rows[0])
        assert row["case_id"] == "system/packaged-runtime"
        assert record(row["cleanup"])["status"] == "passed"
        original = artifacts.path / str(row["artifact_directory"]) / "system-probe.json"
        probe = json.loads(original.read_bytes())
        assert probe["status"] == "failed"
        assert probe["substeps"] == []
        assert probe["original_failure"]["class"] == "RuntimeError"
        assert "root container PID1" in probe["original_failure"]["message"]
        assert not (tmp_path / "container.json").exists()
        assert list((tmp_path / "test-runs").iterdir()) == []
        if interrupt:
            assert result["interruption"] == "KeyboardInterrupt"
            assert row["behavior"] == "interrupted"
            assert record(row["original_failure"])["class"] == "KeyboardInterrupt"


@pytest.mark.parametrize("policy", ["create:missing-kill", "start:missing-kill"])
def test_saved_system_cleanup_reconciles_original_after_policy_failure_without_replay(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    policy: str,
) -> None:
    """Saved ownership and fresh authority recover only the original failed actor."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_POLICY", policy)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    transport = SystemProtocolTransport()
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "selection": native.image_selection.record(),
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "local_namespace": None,
                "host_root": str(tmp_path),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            config=native,
            transport=transport,
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"), 2
        )
        case = NativeCase(
            name="system/packaged-runtime",
            canonical_id="system/packaged-runtime",
            case_id=uuid.uuid4().hex + "-001",
            token=uuid.uuid4().hex,
            payload={},
            runner={},
        )
        coordinator.call("image_allocate", coordinator.clock.now() + 3, case)
        case.create_dispatched = True
        with pytest.raises(NativeError, match="policy"):
            coordinator.call(
                "image_system_create", coordinator.clock.now() + 3, case, debug="0"
            )
        assert case.container_id is None
        context.settled("failed", cleanup_complete=False)
        original_context = (artifacts.path / "run-context.json").read_bytes()
        command_path = tmp_path / "commands.jsonl"
        before = command_path.read_bytes()
        recovered = reconcile_run(
            artifacts.path,
            operation="cleanup",
            transport=transport,
            target="test-target",
            authorized_target="test-target",
            host_root=str(tmp_path),
            authorized_root=str(tmp_path),
            enabled=True,
        )
        assert recovered["status"] == "completed"
        assert recovered["acceptance_complete"] is False
        assert recovered["test_execution_resumed"] is False
        assert not (tmp_path / "test-runs" / case.case_id).exists()
        assert not (tmp_path / "container.json").exists()
        assert (artifacts.path / "run-context.json").read_bytes() == original_context
        later = command_path.read_bytes()[len(before) :]
        assert b'"create"' not in later
        assert b'"start"' not in later
        assert b'"logs"' in later
        assert b'"rm"' in later


@pytest.mark.parametrize(
    "policy", ["create:missing-kill", "create:user", "start:missing-kill"]
)
def test_delivered_create_policy_refusal_stays_failed_after_owned_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    policy: str,
) -> None:
    """Original refusal and receipts cross the payload and reducer unchanged."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_POLICY", policy)
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    native = replace(
        config(("system/packaged-runtime",)),
        host_root=str(tmp_path),
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    install_delivered_image(root=tmp_path, image=native.image, build_id=native.build_id)
    sibling = subprocess.Popen(  # noqa: S603 - Owned independent process must survive failed-policy cleanup.
        [
            sys.executable,
            str(Path(__file__).parents[2] / "processes/sleep_child.py"),
        ],
    )
    try:
        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            coordinator = Coordinator(
                config=native,
                transport=DeliveredFailureTransport("start", "nonzero"),
                clock=SystemClock(),
                artifacts=artifacts,
                run_id=uuid.uuid4().hex,
            )
            coordinator.run()
            saved = json.loads((artifacts.path / "report.json").read_bytes())
            assert saved["status"] == "failed"
            assert saved["acceptance_complete"] is False
            row = saved["cases"][0]
            assert row["behavior"] == "failed"
            assert row["cleanup"]["status"] == "passed"
            original = row["original_failure"]["details"]["original_failure"]
            assert original["class"] == "NativeError"
            assert (
                original["message"]
                == "System container lower-level isolation policy differs"
            )
            receipts = original["operations"]
            assert receipts[0]["operation"] == "system.docker.create"
            assert all(receipt["settled"] is True for receipt in receipts)
            assert any(
                receipt["operation"] == "system.docker.start" for receipt in receipts
            ) is policy.startswith("start:")
            directory = artifacts.path / row["artifact_directory"]
            collection = json.loads(
                (directory / "system-host-collection.json").read_bytes()
            )
            assert collection["operations"][-1]["operation"] == "system.docker.logs"
            assert collection["console_observation"] == "observed"
            assert not (tmp_path / "container.json").exists()
            assert not (tmp_path / "test-runs" / coordinator.cases[0].case_id).exists()
            assert sibling.poll() is None
    finally:
        sibling.terminate()
        sibling.wait(timeout=3)
