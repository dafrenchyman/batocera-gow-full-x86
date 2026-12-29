"""Test lobby stop."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json
from batocera_gow.host.remote_payload.native import target
from tests.integration.local.native.observations.protocol_fixtures import (
    CASE,
    ProcessTranscript,
    allow_snapshot,
    native_container,
)
from tests.integration.local.native.operations.lobby_fixtures import (
    lobby_completion_boundary,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "invalid-pin",
        "authorization",
        "unknown-http",
        "wrong-http-status",
        "wrong-curl-code",
        "integer-success",
        "extra-error-field",
        "malformed-json",
        "nonobject-json",
        "oversized-body",
        "missing-status",
        "ambiguous-status",
        "startup-unresolved",
        "changed-root",
        "changed-home",
        "changed-control",
        "changed-marker",
        "lease-remains",
        "lease-symlink",
        "retained-actor",
        "other-owner",
        "other-home",
        "lobby-present",
        "lobby-id",
        "lobby-name",
        "lobby-runner",
        "query-prefix",
        "query-foreign",
        "query-duplicate",
        "query-unavailable",
        "snapshot-unavailable",
        "snapshot-malformed",
        "lobbies-unavailable",
        "pulse-empty",
        "pulse-unavailable",
        "wolf-id",
        "wolf-start",
        "wolf-stopped",
        "wolf-paused",
        "wolf-restarting",
        "pulse-socket",
    ],
)
def test_native_lobby_stop_accepts_only_proven_natural_disappearance(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    healthy_wolf: dict[str, Json],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """The documented missing-ID response cannot fail an independently closed run."""
    request, home, boundary = native_run
    request.update(
        action="revoke",
        lobby_id="lobby-1",
        lobby_pin="private-lobby-pin",
        runner={},
        startup_resolved=True,
    )
    lease = home / ".native-control/lease"
    lease.write_text('{"expires":9999999999}', encoding="utf-8")
    assert target.Operations(request).dispatch() == {"confirmed": True}
    assert not lease.exists()
    foreign = Path(str(request["host_root"])).parent / "foreign-preserved.txt"
    foreign.write_bytes(b"unrelated bytes")
    fixture = Path(__file__).parent / "executable_fixtures/completed_child.py"
    with subprocess.Popen(  # noqa: S603 - selected Python and fixed owned sibling fixture; no shell.
        [sys.executable, str(fixture)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdout is not None
        assert child.stdout.readline() == "ready\n"
        assert child.poll() is None
        descriptor = os.pidfd_open(child.pid)
        before = Path(f"/proc/{child.pid}/stat").read_text().rsplit(") ", 1)[1].split()
        assert int(before[19]) > 0
        container = native_container(home)
        container["State"] = {"Running": True, "Pid": child.pid, "Status": "running"}
        lobby: Json = {
            "id": "lobby-1",
            "name": CASE,
            "started_by_profile_id": "fixture-profile",
            "runner": {},
            "connected_sessions": [],
            "pin_required": True,
        }
        allow_snapshot(
            boundary=boundary,
            containers=[container],
            lobbies=[lobby],
            wolf=healthy_wolf,
        )

        completed_request = lobby_completion_boundary(
            native_run=native_run, child=child, wolf=healthy_wolf, fault=fault
        )

        monkeypatch.setattr(subprocess, "run", completed_request)
        request["action"] = "stop_lobby"
        if fault == "startup-unresolved":
            request["startup_resolved"] = False
        try:
            if fault == "none":
                stopped = target.Operations(request).dispatch()
                assert stopped == {"already_absent": True}
                assert not lease.exists()
                request["action"] = "remove_state"
                assert target.Operations(request).dispatch() == {"removed": True}
                assert not home.exists()
            else:
                with pytest.raises((native_records.NativeError, OSError, ValueError)):
                    target.Operations(request).dispatch()
        finally:
            os.close(descriptor)
    writes = [call for call in boundary.calls if call[1] is not None]
    assert len(writes) == 1
    assert json.loads(writes[0][1] or "") == {
        "lobby_id": "lobby-1",
        "pin": "private-lobby-pin",
    }
    assert "private-lobby-pin" not in " ".join(writes[0][0])
    assert foreign.read_bytes() == b"unrelated bytes"


@pytest.mark.parametrize("damage", ["absent", "name", "runner", "none"])
def test_native_lobby_stop_revalidates_name_profile_and_runner_before_effect(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    damage: str,
    healthy_wolf: dict[str, Json],
) -> None:
    """An observed lobby ID alone is not authority to stop another run's lobby."""
    request, home, boundary = native_run
    lobby: Json = {
        "id": "lobby-1",
        "name": "foreign" if damage == "name" else CASE,
        "started_by_profile_id": "fixture-profile",
        "pin_required": True,
        "connected_sessions": [],
        "runner": {},
    }
    allow_snapshot(
        boundary=boundary,
        containers=[],
        lobbies=[] if damage == "absent" else [lobby],
        wolf=healthy_wolf,
    )
    boundary.api["lobbies/stop"] = {"success": True}
    request.update(
        action="stop_lobby",
        lobby_id="lobby-1",
        lobby_pin="private-lobby-pin",
        runner={"name": "foreign"} if damage == "runner" else {},
    )
    if damage in {"name", "runner"}:
        with pytest.raises(native_records.NativeError, match="Lobby identity changed"):
            target.Operations(request).dispatch()
    else:
        assert target.Operations(request).dispatch() == (
            {"already_absent": True} if damage == "absent" else {"success": True}
        )
    writes = [call for call in boundary.calls if call[1] is not None]
    if damage == "none":
        assert len(writes) == 1
        assert json.loads(writes[0][1] or "") == {
            "lobby_id": "lobby-1",
            "pin": "private-lobby-pin",
        }
        assert "private-lobby-pin" not in " ".join(writes[0][0])
    else:
        assert writes == []
    assert home.exists()
