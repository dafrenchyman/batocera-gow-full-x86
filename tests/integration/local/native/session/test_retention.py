"""Retire only due owned workflow evidence at each authorized boundary."""

import json
import os
import time
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.host.native import session as native_session
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.native.retention import workflow as retention_workflow
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import DEFAULT_EXPIRY_SECONDS
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from tests.integration.local.native.session.retention_fixtures import (
    WorkflowRetentionTransport,
    settled_retention_history,
)
from tests.integration.local.native.session.session_fixtures import (
    SessionWorld,
    native_receiver_config,
)
from tests.integration.local.output.reference_fixtures import scanner, synthetic_proc


@pytest.mark.parametrize("boundary", ["start", "between", "finish", "cleanup"])
def test_native_workflow_retires_due_owned_evidence_at_each_boundary(
    tmp_path: Path,
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    """Only the authorized workflow withdraws the owned bytes once due."""
    snapshot, _config, images, current = session_inputs
    root = tmp_path / "owned-target"
    original, ended = settled_retention_history(current.history_root, root)
    payload = original / "failure.log"
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    references = scanner(visibility, proc, system, [])
    monkeypatch.setattr(retention_workflow, "ReferenceScanner", lambda **_: references)
    passes: list[dict[str, object]] = []
    run_pass = DiagnosticRetention.workflow_pass

    def record_pass(
        retirement: DiagnosticRetention, history_root: Path
    ) -> list[dict[str, object]]:
        result = run_pass(retirement, history_root)
        passes.extend(result)
        return result

    monkeypatch.setattr(DiagnosticRetention, "workflow_pass", record_pass)
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    target_visibility = tmp_path / "target-visibility"
    target_visibility.mkdir()
    synthetic_proc(target_visibility)
    transport = WorkflowRetentionTransport(world=world, visibility=target_visibility)

    def retention_clock() -> float:
        due = (
            boundary in ("start", "cleanup")
            or (boundary == "between" and any(current.path.glob("*/report.json")))
            or (
                boundary == "finish"
                and (current.path / "session-report.json").is_file()
            )
        )
        return ended + (DEFAULT_EXPIRY_SECONDS + 1 if due else 1)

    monkeypatch.setattr(time, "time", retention_clock)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    with current:
        if boundary == "cleanup":
            current.close()
            result = reconcile_run(
                original,
                operation="cleanup",
                transport=transport,
                target=transport.target,
                authorized_target=transport.target,
                host_root=str(root),
                authorized_root=str(root),
                enabled=True,
            )
            assert result["status"] == "completed"
            assert result["test_execution_resumed"] is False
        else:
            session = NativeSession(
                snapshot=snapshot,
                config=replace(
                    native_receiver_config(),
                    build_id=snapshot.build_id,
                    host_root=str(root),
                    selectors=("transport/lifecycle",),
                ),
                transport=transport,
                images=images,
                artifacts=current,
            )
            with session:
                assert payload.exists() is (boundary != "start"), passes
                assert session.run("transport/lifecycle")["status"] == "passed"
                assert payload.exists() is (boundary == "finish"), passes
            assert (current.path / "session-report.json").is_file()
        assert not payload.exists(), passes
        assert (
            json.loads((original / "retention-outcome.json").read_bytes())["status"]
            == "retired"
        )
