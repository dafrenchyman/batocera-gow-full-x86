"""Observe original resource pulse modules."""

import subprocess
from pathlib import Path
from typing import Unpack

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from batocera_gow.host.remote_payload.native import target
from batocera_gow.host.remote_payload.native.observations.snapshot import (
    snapshot as observe_snapshot,
)
from tests.integration.local.native.observations.protocol_fixtures import (
    CASE,
    CONTAINER,
    WOLF_ID,
    ProcessTranscript,
    RunOptions,
    allow_snapshot,
    native_request,
)
from tests.integration.local.native.observations.pulse_fixtures import (
    assert_admitted_pulse_snapshot,
    assert_original_pulse_queries,
    module_first_containers,
    script_module_first_pulse_lists,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "foreign-default",
        "lobby-remains",
        "bad-link",
        "duplicate",
        "owned-app",
        "wrong-app-id",
        "unrelated-app-route",
        "multiple-apps",
    ],
)
def test_snapshot_reobserves_after_owned_pulse_module_withdraws_first(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    healthy_wolf: dict[str, Json],
    pulse_withdrawal_lobby: tuple[dict[str, Json], dict[str, Json]],
    fault: str,
) -> None:
    """Endpoint lists can predate the module list during owned shutdown."""
    lobby_row, listed = pulse_withdrawal_lobby
    lobby = str(lobby_row["id"])
    request = native_request(tmp_path, "snapshot")
    request.update(lobby_id=lobby, runner=lobby_row["runner"])
    outgoing = "foreign_sink" if fault == "foreign-default" else "virtual_sink_" + lobby
    first, fresh = ProcessTranscript(), ProcessTranscript()
    lobby_remains = fault == "lobby-remains"
    containers = module_first_containers(
        tmp_path / "test-runs" / CASE, healthy_wolf, outgoing, fault
    )
    lobbies: list[Json] = [lobby_row] if lobby_remains else []
    before_lobbies: list[Json] = (
        [{**lobby_row, "connected_sessions": []}] if lobby_remains else []
    )
    allow_snapshot(
        boundary=first,
        containers=containers,
        lobbies=before_lobbies,
        wolf=healthy_wolf,
        idle_pulse=True,
    )
    allow_snapshot(
        boundary=fresh,
        containers=containers if lobby_remains else [],
        lobbies=lobbies,
        wolf=healthy_wolf,
        idle_pulse=True,
    )
    queries = script_module_first_pulse_lists(first, outgoing=outgoing, fault=fault)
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
    health = native_records.record(snapshot["health"])
    accepted = fault in ("none", "lobby-remains", "owned-app")
    audio = native_records.record(health["pulse_audio"])
    assert audio["healthy"] is accepted
    if accepted:
        assert snapshots == 2
        assert_admitted_pulse_snapshot(
            snapshot=snapshot,
            lobbies=[listed] if lobby_remains else [],
            boundary=first,
            queries=queries,
        )
        if fault == "owned-app":
            assert [record(row)["id"] for row in sequence(snapshot["containers"])] == [
                WOLF_ID
            ]
            fresh_queries = {
                argv[-1]: argv for argv in fresh.outputs if "pactl" in argv
            }
            assert_original_pulse_queries(
                audio=audio, boundary=fresh, queries=fresh_queries
            )
        if lobby_remains:
            owned, _wolf = sequence(snapshot["containers"])
            assert record(owned)["id"] == CONTAINER
            assert record(owned)["running"] is False
    else:
        assert snapshots == 1
        assert "pulse_transition" not in snapshot
        if fault in ("wrong-app-id", "unrelated-app-route", "multiple-apps"):
            failure = native_records.record(audio["failure"])
            assert (
                failure["message"] == "Configured audio module is missing or ambiguous"
            )
            assert_original_pulse_queries(audio=audio, boundary=first, queries=queries)
