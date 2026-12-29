"""Observe original resource pulse nondefault."""

import json
import subprocess
from pathlib import Path
from typing import Unpack

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json, decode, record, sequence
from batocera_gow.host.remote_payload.native import target
from batocera_gow.host.remote_payload.native.observations.snapshot import (
    snapshot as observe_snapshot,
)
from tests.integration.local.native.observations.protocol_fixtures import (
    CASE,
    WOLF_STARTED,
    ProcessTranscript,
    RunOptions,
    allow_snapshot,
    native_container,
    native_request,
)
from tests.integration.local.native.observations.pulse_fixtures import (
    assert_original_pulse_queries,
    module_first_containers,
    script_nondefault_pulse_split,
    script_withdrawn_pulse_lists,
)


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "protected-drift",
        "foreign-app",
        "exited",
        "paused",
        "source-withdrawn",
        "sink-withdrawn",
        "pair-withdrawn",
        "pair-withdrawn-still-running",
        "wrong-surviving-link",
    ],
)
def test_snapshot_reobserves_nondefault_owned_module_withdrawal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    healthy_wolf: dict[str, Json],
    pulse_withdrawal_lobby: tuple[dict[str, Json], dict[str, Json]],
    fault: str | None,
) -> None:
    """Retain a protected default while the owned non-default module is withdrawn."""
    lobby, _ = pulse_withdrawal_lobby
    outgoing = "virtual_sink_" + str(lobby["id"])
    request = native_request(tmp_path, "snapshot")
    request.update(lobby_id=lobby["id"], runner=lobby["runner"])
    first, fresh = ProcessTranscript(), ProcessTranscript()
    containers = module_first_containers(
        tmp_path / "test-runs" / CASE,
        healthy_wolf,
        outgoing,
        "wrong-app-id" if fault == "foreign-app" else "owned-app",
    )
    if fault in ("exited", "paused"):
        state: dict[str, Json] = {
            "Running": False,
            "Paused": fault == "paused",
            "Status": fault,
        }
        containers[0] = {**record(containers[0]), "State": state}
    allow_snapshot(first, containers, [lobby], healthy_wolf)
    allow_snapshot(
        fresh,
        containers if fault == "pair-withdrawn-still-running" else [],
        [],
        healthy_wolf,
    )
    for boundary in (first, fresh):
        (modules,) = (key for key in boundary.outputs if key[-1] == "modules")
        module_rows = sequence(decode(boundary.outputs[modules]))
        boundary.outputs[modules] = json.dumps(
            [*module_rows, {"name": "module-always-sink", "argument": ""}]
        )
    queries = script_nondefault_pulse_split(first, outgoing, fault)
    if fault == "protected-drift":
        key = queries["sinks"]
        (protected,) = sequence(decode(fresh.outputs[key]))
        fresh.outputs[key] = json.dumps(
            [{**record(protected), "description": "Different protected sink"}]
        )
    snapshots = 0

    def run(
        args: list[str], **options: Unpack[RunOptions]
    ) -> subprocess.CompletedProcess[str]:
        nonlocal snapshots
        if "http://localhost/api/v1/sessions" in args:
            snapshots += 1
        return (first if snapshots == 1 else fresh)(args, **options)

    monkeypatch.setattr(subprocess, "run", run)
    snapshot = observe_snapshot(target.Operations(request))
    if fault in (
        None,
        "exited",
        "source-withdrawn",
        "sink-withdrawn",
        "pair-withdrawn",
    ):
        transition = native_records.record(snapshot["pulse_transition"])
        assert transition["admitted"] is True
        assert snapshot["lobbies"] == []
        assert transition["reobserved_owned_container_running"] is False
        health = native_records.record(transition["discarded_health"])
        audio = native_records.record(health["pulse_audio"])
        assert audio["healthy"] is (fault == "exited")
        assert snapshots == 2
    else:
        audio = native_records.record(record(snapshot["health"])["pulse_audio"])
        assert audio["healthy"] is (fault == "paused")
        if fault in ("foreign-app", "paused", "wrong-surviving-link"):
            assert "pulse_transition" not in snapshot
            assert snapshots == 1
        else:
            assert record(snapshot["pulse_transition"])["admitted"] is False
            assert snapshots == 2
    assert_original_pulse_queries(audio=audio, boundary=first, queries=queries)


@pytest.mark.parametrize(
    "fault", ["running-container", "wolf-restarted", "missing-unrelated-route"]
)
def test_snapshot_rejects_unsafe_pulse_reobservation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    healthy_wolf: dict[str, Json],
    pulse_withdrawal_lobby: tuple[dict[str, Json], dict[str, Json]],
    fault: str,
) -> None:
    """A still-listed lobby cannot excuse a running container or changed health."""
    lobby_row, listed = pulse_withdrawal_lobby
    lobby = str(lobby_row["id"])
    outgoing = "virtual_sink_" + lobby
    request = native_request(tmp_path, "snapshot")
    request.update(lobby_id=lobby, runner=lobby_row["runner"])
    first, fresh = ProcessTranscript(), ProcessTranscript()
    containers: list[Json] = []
    if fault == "running-container":
        # Without a socket binding, audio discovery can pass despite this row.
        owned = native_container(tmp_path / "test-runs" / CASE)
        owned["Config"] = {
            **record(owned["Config"]),
            "Env": [f"PULSE_SINK={outgoing}", f"PULSE_SOURCE={outgoing}.monitor"],
        }
        owned["State"] = {"Running": True, "Paused": False, "Status": "running"}
        containers.append(owned)
    restarted_at = "2026-12-11T12:00:00Z"
    fresh_wolf: dict[str, Json] = healthy_wolf
    if fault == "wolf-restarted":
        fresh_wolf = {
            **healthy_wolf,
            "State": {**record(healthy_wolf["State"]), "StartedAt": restarted_at},
        }
    allow_snapshot(
        boundary=first,
        containers=containers,
        lobbies=[lobby_row],
        wolf=healthy_wolf,
        idle_pulse=True,
    )
    allow_snapshot(
        boundary=fresh,
        containers=containers,
        lobbies=[lobby_row],
        wolf=fresh_wolf,
        idle_pulse=True,
    )
    queries = script_withdrawn_pulse_lists(first, outgoing=outgoing, fault="none")
    if fault == "missing-unrelated-route":
        argv = queries["info"]
        info = record(decode(fresh.outputs[argv]))
        info.update(
            default_sink_name="unrelated_sink",
            default_source_name="unrelated_sink.monitor",
        )
        fresh.outputs[argv] = json.dumps(info)
    snapshots = 0

    def run(
        args: list[str], **options: Unpack[RunOptions]
    ) -> subprocess.CompletedProcess[str]:
        nonlocal snapshots
        if "http://localhost/api/v1/sessions" in args:
            snapshots += 1
        return (first if snapshots == 1 else fresh)(args, **options)

    monkeypatch.setattr(subprocess, "run", run)
    snapshot = observe_snapshot(target.Operations(request))
    assert snapshots == 2
    assert snapshot["lobbies"] == [listed]
    health = record(snapshot["health"])
    assert health["wolf_started"] == WOLF_STARTED
    rejected = native_records.record(health["pulse_audio"])
    assert rejected["healthy"] is False
    assert_original_pulse_queries(audio=rejected, boundary=first, queries=queries)
    transition = record(snapshot["pulse_transition"])
    assert transition["admitted"] is False
    assert transition["reobserved_owned_lobby_present"] is True
    assert transition["reobserved_owned_container_running"] is (
        fault == "running-container"
    )
    discarded = record(transition["discarded_health"])
    assert discarded["wolf_started"] == (
        restarted_at if fault == "wolf-restarted" else WOLF_STARTED
    )
    assert record(discarded["pulse_audio"])["healthy"] is (
        fault != "missing-unrelated-route"
    )
