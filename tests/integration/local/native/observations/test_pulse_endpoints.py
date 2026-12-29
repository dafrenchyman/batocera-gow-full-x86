"""Observe original resource pulse endpoints."""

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
    ProcessTranscript,
    RunOptions,
    allow_snapshot,
    native_container,
    native_request,
)
from tests.integration.local.native.observations.pulse_fixtures import (
    assert_admitted_pulse_snapshot,
    script_withdrawn_pulse_lists,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "owned-departs",
        "foreign-default",
        "unrelated-route",
        "duplicate-route",
        "bad-fallback-link",
        "duplicate-fallback",
        "missing-fallback",
        "query-failed",
        "lobby-remains",
    ],
)
def test_snapshot_reobserves_after_both_owned_pulse_endpoints_withdraw(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    healthy_wolf: dict[str, Json],
    pulse_withdrawal_lobby: tuple[dict[str, Json], dict[str, Json]],
    fault: str,
) -> None:
    """Keep the original split read and the real lobby row after restoration."""
    lobby_row, listed = pulse_withdrawal_lobby
    lobby = str(lobby_row["id"])
    request = native_request(tmp_path, "snapshot")
    request.update(lobby_id=lobby, runner=lobby_row["runner"])
    outgoing = "virtual_sink_" + lobby if fault != "foreign-default" else "foreign_sink"
    containers: list[Json] = []
    if fault in ("owned-departs", "unrelated-route", "duplicate-route"):
        route = "protected_sink" if fault == "unrelated-route" else outgoing
        app = native_container(tmp_path / "test-runs" / CASE)
        if fault != "owned-departs":
            app["Id"] = "c" * 64
        config = record(app["Config"])
        config["Env"] = [
            "PULSE_SERVER=/socket-root/session/pulse-socket",
            f"PULSE_SINK={route}",
            f"PULSE_SOURCE={route}.monitor",
        ]
        app.update(
            Config=config,
            State={"Running": True},
            Mounts=[*sequence(app["Mounts"]), *sequence(healthy_wolf["Mounts"])],
        )
        containers.append(app)
    lobby_remains = fault == "lobby-remains"
    before_lobbies: list[Json] = (
        [{**lobby_row, "connected_sessions": []}] if lobby_remains else []
    )
    lobbies: list[Json] = [lobby_row] if lobby_remains else []
    first, fresh = ProcessTranscript(), ProcessTranscript()
    allow_snapshot(
        boundary=first,
        containers=containers,
        lobbies=before_lobbies,
        wolf=healthy_wolf,
        idle_pulse=True,
    )
    allow_snapshot(
        boundary=fresh,
        containers=[],
        lobbies=lobbies,
        wolf=healthy_wolf,
        idle_pulse=True,
    )
    queries = script_withdrawn_pulse_lists(first, outgoing=outgoing, fault=fault)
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
    audio = native_records.record(health["pulse_audio"])
    accepted = fault in ("none", "owned-departs", "lobby-remains")
    assert audio["healthy"] is accepted
    if accepted:
        assert snapshots == 2
        assert_admitted_pulse_snapshot(
            snapshot=snapshot,
            lobbies=[listed] if lobby_remains else [],
            boundary=first,
            queries=queries,
        )
    else:
        assert snapshots == 1
        assert "pulse_transition" not in snapshot
