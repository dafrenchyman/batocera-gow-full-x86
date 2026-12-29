"""Test publication."""

import json
import os
import subprocess
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.public_summary import public_summary
from tests.integration.local.native.system.protocol_fixtures import (
    DeliveredFailureTransport,
    SystemProtocolTransport,
    assert_failed_system_streams,
    configured,
    install_delivered_image,
)
from tests.integration.local.native.validation.coordination_fixtures import config

FIXTURE = Path(__file__).parent / "executable_fixtures/docker_protocol.py"


@pytest.mark.parametrize(
    "name", ["system-host-create.json", "system-probe.json", "case-observations.json"]
)
def test_system_publication_collision_retains_root_and_independent_original_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    """A genuine exclusive-file collision cannot authorize remote state retirement."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    original_put = Artifacts.put
    collided = False

    def collide(owner: Artifacts, filename: str, data: bytes) -> None:
        nonlocal collided
        if filename == name and not collided:
            collided = True
            original_put(owner, filename, data)
        return original_put(owner, filename, data)

    monkeypatch.setattr(Artifacts, "put", collide)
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
            transport=SystemProtocolTransport(),
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=uuid.uuid4().hex,
        )
        coordinator.run()
        saved = json.loads((artifacts.path / "report.json").read_bytes())
        assert collided is True
        assert saved["status"] == "failed"
        assert saved["cleanup_complete"] is False
        row = saved["cases"][0]
        assert row["cleanup"]["actor_settled"] is True
        assert row["cleanup"]["container_absent"] is True
        assert row["diagnostic_failures"]
        assert (tmp_path / "test-runs" / coordinator.cases[0].case_id).is_dir()
        assert not (tmp_path / "container.json").exists()
        directory = artifacts.path / row["artifact_directory"]
        assert (directory / "integration-manifest.json").is_file()
        collection = json.loads(
            (directory / "system-host-collection.json").read_bytes()
        )
        assert collection["console_observation"] == "observed"
        assert collection["operations"][-1]["operation"] == "system.docker.logs"
        if name == "system-host-create.json":
            assert row["original_failure"]["class"] in (
                "NativeError",
                "FileExistsError",
            )


@pytest.mark.parametrize("target", ["start", "logs"])
@pytest.mark.parametrize("mode", ["nonzero", "timeout"])
def test_delivered_system_failure_retains_prior_receipts_original_streams_and_siblings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    mode: str,
) -> None:
    """Real failed children cross the payload, request error and saved report."""
    state, request = configured(tmp_path, monkeypatch)
    state.remove(record(request["pin"]))
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_BODY", "refusal")
    monkeypatch.setenv("GOW_SYSTEM_PROTOCOL_FAILURE", target + ":" + mode)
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
    sibling = subprocess.Popen(  # noqa: S603 - Owned unrelated local sleeper proves cleanup isolation.
        [
            sys.executable,
            str(Path(__file__).parents[2] / "processes/sleep_child.py"),
        ],
    )
    try:
        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            coordinator = Coordinator(
                config=native,
                transport=DeliveredFailureTransport(target, mode),
                clock=SystemClock(),
                artifacts=artifacts,
                run_id=uuid.uuid4().hex,
            )
            coordinator.run()
            saved = json.loads((artifacts.path / "report.json").read_bytes())
            assert saved["status"] == "failed"
            assert saved["acceptance_complete"] is False
            row = saved["cases"][0]
            directory = artifacts.path / row["artifact_directory"]
            if target == "start":
                failure = row["original_failure"]["details"]["original_failure"]
                assert [
                    receipt["operation"] for receipt in failure["operations"][:-1]
                ] == [
                    "system.docker.create",
                    "system.docker.ps",
                    "system.docker.inspect",
                ]
                assert row["original_failure"]["details_truncated"] is False
            else:
                collection = json.loads(
                    (directory / "system-host-collection.json").read_bytes()
                )
                failure = collection["console_failure"]
                assert [
                    receipt["operation"] for receipt in failure["operations"][:-1]
                ] == [
                    "system.docker.ps",
                    "system.docker.inspect",
                ]
                probe = json.loads((directory / "system-probe.json").read_bytes())
                assert probe["status"] == "failed"
                assert "root container PID1" in probe["original_failure"]["message"]
                assert collection["state"]["ExitCode"] != 0
                assert (directory / "integration-manifest.json").exists()
            assert_failed_system_streams(
                failure=record(failure),
                target=target,
                mode=mode,
            )
            assert sibling.poll() is None
            summary = json.dumps(public_summary(saved))
            assert str(tmp_path) not in summary
            assert "private-system" not in summary
            assert all(
                key not in summary
                for key in (
                    "private_output",
                    "operations",
                    "original_failure",
                    "operands",
                )
            )
    finally:
        sibling.terminate()
        sibling.wait(timeout=3)
