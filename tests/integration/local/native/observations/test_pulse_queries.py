"""Observe original resource pulse queries."""

import json
import subprocess
from pathlib import Path
from typing import Unpack

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from batocera_gow.host.remote_payload.native import target
from batocera_gow.host.remote_payload.native.observations.pulse import service_health
from batocera_gow.host.remote_payload.native.observations.snapshot import (
    snapshot as observe_snapshot,
)
from tests.integration.local.native.observations.protocol_fixtures import (
    CASE,
    ProcessTranscript,
    RunOptions,
    allow_snapshot,
    native_container,
    native_request,
)


@pytest.mark.parametrize(
    "fault", ["none", "configured-missing", "query-failed", "query-malformed"]
)
def test_logical_audio_health_uses_configured_routes_and_retains_failed_query_operands(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    healthy_wolf: dict[str, Json],
    fault: str,
) -> None:
    """Real response protocol must not replace a configured route with a default."""
    boundary = ProcessTranscript()
    allow_snapshot(boundary=boundary, containers=[], lobbies=[], wolf=healthy_wolf)
    observed = [native_records.record(healthy_wolf)]
    if fault == "configured-missing":
        backing = str(record(sequence(healthy_wolf["Mounts"])[0])["Source"])
        observed.append(
            {
                "Config": {
                    "Env": [
                        "PULSE_SERVER=/socket-root/session/pulse-socket",
                        "PULSE_SINK=missing-configured-sink",
                        "PULSE_SOURCE=missing-configured-sink.monitor",
                    ]
                },
                "State": {"Running": True},
                "Mounts": [
                    {
                        "Source": backing + "/session/pulse-socket",
                        "Destination": "/socket-root/session/pulse-socket",
                    }
                ],
            }
        )
    query = next(key for key in boundary.outputs if key[-1] == "sources")
    if fault == "query-failed":
        boundary.failures[query] = 125
    elif fault == "query-malformed":
        boundary.outputs[query] = "original malformed response"
    monkeypatch.setattr(subprocess, "run", boundary)
    health = service_health(
        target.Operations(native_request(tmp_path, "snapshot")), observed
    )
    audio = native_records.record(health["pulse_audio"])
    assert audio["healthy"] is (fault == "none")
    if fault in ("query-failed", "query-malformed"):
        raw = native_records.record(audio["raw"])
        result = native_records.record(native_records.record(raw["queries"])["sources"])
        assert result["status"] == (125 if fault == "query-failed" else 0)
        assert result["stdout"] == (
            "private-output"
            if fault == "query-failed"
            else "original malformed response"
        )
        assert result["stderr"] == ("private-error" if fault == "query-failed" else "")


@pytest.mark.parametrize("state", ["stopped", "running", "already-absent", "foreign"])
def test_snapshot_resamples_only_a_vanished_owned_audio_route(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    healthy_wolf: dict[str, Json],
    state: str,
) -> None:
    """Reinspect Docker and Pulse together without losing the rejected reads."""
    boundary = ProcessTranscript()
    lobby = "12345678-1234-1234-1234-123456789abc"
    request = native_request(tmp_path, "snapshot")
    request.update(lobby_id=lobby, runner={})
    outgoing = "virtual_sink_" + lobby if state != "foreign" else "foreign_sink"
    initially_absent = state in ("already-absent", "foreign")
    disappeared = state != "running"
    owned = native_container(tmp_path / "test-runs" / CASE)
    owned["State"] = {"Running": True}
    config = record(owned["Config"])
    config["Env"] = [f"PULSE_SINK={outgoing}", f"PULSE_SOURCE={outgoing}.monitor"]
    owned["Config"] = config
    allow_snapshot(boundary, [] if initially_absent else [owned], [], healthy_wolf)
    wolf = str(healthy_wolf["Id"])
    boundary.docker("inspect", wolf, output=[healthy_wolf])
    snapshots = 0

    def run(
        args: list[str], **options: Unpack[RunOptions]
    ) -> subprocess.CompletedProcess[str]:
        nonlocal snapshots
        reply = boundary(args, **options)
        if args[:2] == ["docker", "ps"]:
            snapshots += 1
            if snapshots > 1 and disappeared:
                return subprocess.CompletedProcess(args, 0, wolf + "\n", "")
        if snapshots == 1 and "--format=json" in args:
            if args[-1] == "info":
                info = record(json.loads(reply.stdout))
                info.update(
                    default_sink_name=outgoing,
                    default_source_name=outgoing + ".monitor",
                )
                return subprocess.CompletedProcess(args, 0, json.dumps(info), "")
            if args[-1] == "sinks":
                (sink,) = sequence(json.loads(reply.stdout))
                rows = [sink, {**record(sink), "name": outgoing, "index": 99}]
                return subprocess.CompletedProcess(args, 0, json.dumps(rows), "")
        return reply

    monkeypatch.setattr(subprocess, "run", run)
    snapshot = observe_snapshot(target.Operations(request))
    health = native_records.record(snapshot["health"])
    if state == "foreign":
        assert native_records.record(health["pulse_audio"])["healthy"] is False
        assert "pulse_transition" not in snapshot
        return
    transition = native_records.record(snapshot["pulse_transition"])
    assert transition["admitted"] is disappeared
    assert transition["reobserved_owned_lobby_present"] is False
    assert transition["reobserved_owned_container_running"] is not disappeared
    discarded = native_records.record(transition["discarded_health"])
    assert native_records.record(health["pulse_audio"])["healthy"] is disappeared
    assert native_records.record(discarded["pulse_audio"])["healthy"] is not disappeared
    containers = native_records.sequence(snapshot["containers"])
    assert len(containers) == (1 if disappeared else 2)
