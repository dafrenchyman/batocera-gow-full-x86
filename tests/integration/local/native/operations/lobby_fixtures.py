"""Lobby fixtures."""

import copy
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Unpack

from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from tests.integration.local.native.observations.protocol_fixtures import (
    CASE,
    CONTAINER,
    ProcessTranscript,
    RunOptions,
    allow_snapshot,
    native_container,
)


def lobby_completion_http(fault: str) -> tuple[int, int, str, str]:
    """Model literal documented HTTP operands, not the application's decisions."""
    missing = '{"success":false,"error":"Invalid lobby ID"}'
    errors: dict[str, tuple[int, int, str]] = {
        "invalid-pin": (22, 500, '{"success":false,"error":"Invalid PIN"}'),
        "authorization": (22, 401, missing),
        "unknown-http": (22, 500, '{"success":false,"error":"Server unavailable"}'),
        "wrong-http-status": (22, 200, missing),
        "wrong-curl-code": (0, 500, missing),
        "integer-success": (22, 500, '{"success":0,"error":"Invalid lobby ID"}'),
        "extra-error-field": (
            22,
            500,
            '{"success":false,"error":"Invalid lobby ID","other":true}',
        ),
        "malformed-json": (22, 500, "{broken"),
        "nonobject-json": (22, 500, "[]"),
        "oversized-body": (22, 500, " " * 65536 + missing),
    }
    code, status, body = errors.get(fault, (22, 500, missing))
    return code, status, body, "curl: (22) The requested URL returned an HTTP error"


def lobby_completion_snapshot(
    fault: str, home: Path, lobby: Json, wolf: dict[str, Json]
) -> tuple[list[Json], list[Json], dict[str, Json]]:
    """Keep unrelated resources while damaging one independent absence operand."""
    foreign = native_container(home.parent / "foreign-home")
    foreign.update(
        Id="d" * 64,
        Name="/foreign-family",
        Config={"Labels": {"io.gow.integration.owner": "foreign"}},
    )
    containers: list[Json] = [foreign]
    lobbies: list[Json] = [
        {
            "id": "foreign-lobby",
            "name": "foreign-family",
            "started_by_profile_id": "other-profile",
            "runner": {"name": "other-runner"},
            "connected_sessions": [],
        }
    ]
    if fault in ("retained-actor", "other-owner", "other-home"):
        retained = native_container(home)
        if fault == "retained-actor":
            retained["Config"] = {"Labels": {}}
            retained["Mounts"] = []
        elif fault == "other-owner":
            retained["Id"] = "c" * 64
            retained["Mounts"] = []
        else:
            retained["Id"] = "c" * 64
            retained["Config"] = {"Labels": {}}
        containers.append(retained)
    lobby_changes: dict[str, dict[str, Json]] = {
        "lobby-present": {},
        "lobby-id": {"name": "other", "runner": {"name": "other"}},
        "lobby-name": {"id": "lobby-2", "runner": {"name": "other"}},
        "lobby-runner": {"id": "lobby-2", "name": "other"},
    }
    if fault in lobby_changes:
        lobbies.append({**record(lobby), **lobby_changes[fault]})
    observed = copy.deepcopy(wolf)
    state_changes: dict[str, dict[str, Json]] = {
        "wolf-start": {"StartedAt": "2026-11-23T00:00:00Z"},
        "wolf-stopped": {"Running": False},
        "wolf-paused": {"Paused": True},
        "wolf-restarting": {"Restarting": True},
    }
    observed["State"] = {**record(observed["State"]), **state_changes.get(fault, {})}
    if fault == "wolf-id":
        observed["Id"] = "e" * 64
    return containers, lobbies, observed


def damage_lobby_completion_state(
    fault: str, request: dict[str, object], home: Path, foreign: Path
) -> None:
    """Replace actual pinned paths/marker or leave real input authority observable."""
    if fault == "changed-root":
        root = Path(str(request["host_root"]))
        root.rename(root.with_name("retired-root"))
        root.mkdir(mode=0o700)
    elif fault == "changed-home":
        home.rename(home.with_name(CASE + "-retired"))
        home.mkdir(mode=0o750)
    elif fault == "changed-control":
        control = home / ".native-control"
        control.rename(control.with_name(".native-control-retired"))
        control.mkdir(mode=0o755)
    elif fault == "changed-marker":
        (home / ".native-owner").write_text("foreign-owner", encoding="utf-8")
    elif fault == "lease-remains":
        (home / ".native-control/lease").write_text('{"expires":0}', encoding="utf-8")
    elif fault == "lease-symlink":
        (home / ".native-control/lease").symlink_to(foreign)


def damage_lobby_completion_queries(fault: str, boundary: ProcessTranscript) -> None:
    """Refuse ambiguous exact-ID queries and independently failed health/discovery."""
    exact = ("docker", "ps", "-aq", "--no-trunc", "--filter", "id=" + CONTAINER)
    outputs = {
        "retained-actor": CONTAINER + "\n",
        "query-prefix": CONTAINER[:12] + "\n",
        "query-foreign": "c" * 64 + "\n",
        "query-duplicate": CONTAINER + "\n" + CONTAINER + "\n",
    }
    if fault in outputs:
        boundary.outputs[exact] = outputs[fault]
    elif fault == "query-unavailable":
        boundary.failures[exact] = PermissionError(13, "fixture Docker query refused")
    elif fault == "snapshot-unavailable":
        boundary.failures[("docker", "ps", "-aq", "--no-trunc")] = 125
    elif fault == "snapshot-malformed":
        ids = boundary.outputs[("docker", "ps", "-aq", "--no-trunc")].splitlines()
        boundary.outputs[("docker", "inspect", *ids)] = "not-json"
    elif fault == "lobbies-unavailable":
        boundary.http_results["lobbies"] = (7, 0, "", "fixture API unavailable")
    elif fault in ("pulse-empty", "pulse-unavailable"):
        keys = [
            key
            for key in boundary.outputs
            if key[:2] == ("docker", "exec") and key[-1] == "sinks"
        ]
        assert len(keys) == 1
        if fault == "pulse-empty":
            boundary.outputs[keys[0]] = ""
        else:
            boundary.failures[keys[0]] = 125


def lobby_completion_boundary(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    child: subprocess.Popen[str],
    wolf: dict[str, Json],
    *,
    fault: str,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Observe normal child exit at the POST; model only independent external data."""
    request, home, boundary = native_run
    lobby = sequence(record(boundary.api["lobbies"])["lobbies"])[0]
    foreign = Path(str(request["host_root"])).parent / "foreign-preserved.txt"

    def completed_request(
        args: list[str], **options: Unpack[RunOptions]
    ) -> subprocess.CompletedProcess[str]:
        if "http://localhost/api/v1/lobbies/stop" in args:
            child.communicate("complete\n", timeout=2)
            assert child.returncode == 0
            assert not Path(f"/proc/{child.pid}").exists()
            containers, lobbies, observed_wolf = lobby_completion_snapshot(
                fault=fault, home=home, lobby=lobby, wolf=wolf
            )
            allow_snapshot(
                boundary=boundary,
                containers=containers,
                lobbies=lobbies,
                wolf=observed_wolf,
            )
            boundary.docker(
                "ps", "-aq", "--no-trunc", "--filter", "id=" + CONTAINER, output=""
            )
            boundary.http_results["lobbies/stop"] = lobby_completion_http(fault)
            damage_lobby_completion_state(
                fault=fault, request=request, home=home, foreign=foreign
            )
            damage_lobby_completion_queries(fault=fault, boundary=boundary)
            if fault == "pulse-socket":
                source = Path(
                    str(record(sequence(observed_wolf["Mounts"])[0])["Source"])
                )
                (source / "session/pulse-socket").unlink()
        result = boundary(args, **options)
        if "http://localhost/api/v1/lobbies/stop" in args:
            if fault == "missing-status" and "--write-out" in args:
                suffix = args[args.index("--write-out") + 1].replace(
                    "%{http_code}", "500"
                )
                result.stdout = result.stdout[: -len(suffix)]
            elif fault == "ambiguous-status":
                result.stdout += "unexpected"
        return result

    return completed_request
