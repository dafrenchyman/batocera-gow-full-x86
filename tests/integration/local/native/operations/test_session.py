"""Test session."""

import json
import subprocess
from pathlib import Path

import pytest

import batocera_gow.common.files as native_files
import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json
from batocera_gow.host.remote_payload.native import target
from tests.integration.local.native.observations.protocol_fixtures import (
    CASE,
    CONTAINER,
    OWNER_KEY,
    ProcessTranscript,
    allow_owned,
    allow_snapshot,
    native_container,
    native_request,
)


@pytest.mark.parametrize("damage", ["root", "uid", "parent"])
def test_native_allocation_refuses_unproven_root_or_identity(
    tmp_path: Path,
    damage: str,
) -> None:
    """A stale root pin, root app identity or unsafe parent cannot allocate."""
    request = native_request(tmp_path, "allocate")
    request["root_pin"] = native_files.identity(tmp_path.stat())
    if damage == "root":
        request["root_pin"] = [0, 0, 0, 0, 0]
    elif damage == "uid":
        request["uid"] = 0
    else:
        (tmp_path / "test-runs").mkdir(mode=0o777)
        (tmp_path / "test-runs").chmod(0o777)
    with pytest.raises(
        native_records.NativeError, match=r"identity changed|Non-root|Unsafe test-runs"
    ):
        target.Operations(request).dispatch()
    assert not (tmp_path / "test-runs" / CASE).exists()


@pytest.mark.parametrize(
    "blocker",
    [
        "startup",
        "container-owner",
        "container-home",
        "lobby-name",
        "lobby-runner",
        "none",
    ],
)
def test_native_state_removal_requires_independent_resource_absence(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    blocker: str,
    healthy_wolf: dict[str, Json],
) -> None:
    """Stopped containers and unconnected lobbies still retain their disposable home."""
    request, home, boundary = native_run
    foreign = home.parent / "foreign-run"
    foreign.mkdir()
    (foreign / "save").write_text("keep", encoding="utf-8")
    container = native_container(home if blocker == "container-home" else foreign)
    container["Config"] = {
        "Labels": {
            "io.gow.integration.owner": OWNER_KEY
            if blocker == "container-owner"
            else "foreign"
        }
    }
    lobbies: list[Json] = []
    if blocker.startswith("lobby"):
        lobbies.append(
            {
                "id": "lobby-1",
                "name": CASE if blocker == "lobby-name" else "other-run",
                "started_by_profile_id": "fixture-profile",
                "pin_required": True,
                "connected_sessions": [],
                "runner": {},
            }
        )
    allow_snapshot(
        boundary=boundary,
        containers=[container] if blocker.startswith("container") else [],
        lobbies=lobbies,
        wolf=healthy_wolf,
    )
    request.update(
        action="remove_state",
        startup_resolved=blocker != "startup",
        runner={},
    )
    if blocker == "none":
        assert target.Operations(request).dispatch() == {"removed": True}
        assert not home.exists()
    else:
        with pytest.raises(
            native_records.NativeError,
            match=r"forbids state removal|may still use disposable state",
        ):
            target.Operations(request).dispatch()
        assert (home / ".native-owner").read_text(encoding="utf-8") == OWNER_KEY
    assert (foreign / "save").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("running", [False, True, None])
def test_native_container_removal_requires_explicit_stopped_state(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    *,
    running: bool | None,
) -> None:
    """Unknown state is not absence and cannot justify Docker removal."""
    request, home, boundary = native_run
    container = allow_owned(boundary, home)
    container["State"] = {"Running": running, "Paused": False}
    boundary.docker("inspect", CONTAINER, output=[container])
    boundary.docker("rm", CONTAINER)
    request["action"] = "remove_container"
    if running is False:
        assert target.Operations(request).dispatch() == {"confirmed": True}
        assert boundary.calls[-1][0] == ("docker", "rm", CONTAINER)
    else:
        with pytest.raises(native_records.NativeError, match="running or unknown"):
            target.Operations(request).dispatch()
        assert not any(call[0][1] == "rm" for call in boundary.calls)
    assert home.exists()


@pytest.mark.parametrize("action", ["stop_container", "remove_container"])
@pytest.mark.parametrize("race", ["absent", "lost-response", "still-present"])
def test_native_container_cleanup_resolves_only_proven_absence(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    action: str,
    race: str,
) -> None:
    """A failed cleanup command is tolerated only when exact-ID absence is observed."""
    request, home, boundary = native_run
    allow_owned(boundary, home)
    presence = ("docker", "ps", "-aq", "--no-trunc", "--filter", "id=" + CONTAINER)
    effect = (
        ("docker", "rm", CONTAINER)
        if action == "remove_container"
        else ("docker", "stop", "--time", "3", CONTAINER)
    )
    request["action"] = action
    if race == "absent":
        boundary.outputs[presence] = ""
    else:
        boundary.failures[effect] = 1
        if race == "lost-response":
            # The second exact-ID observation occurs after the external command.
            original = boundary.__call__

            def execute(
                args: list[str], **kwargs: object
            ) -> subprocess.CompletedProcess[str]:
                del kwargs
                result = original(args)
                if tuple(args) == effect:
                    boundary.outputs[presence] = ""
                return result

            # Patch the process seam, not owned-container validation.
            with pytest.MonkeyPatch.context() as patch:
                patch.setattr(subprocess, "run", execute)
                assert target.Operations(request).dispatch() == {"already_absent": True}
            return
    if race == "still-present":
        with pytest.raises(
            native_records.NativeError, match="External operation failed"
        ):
            target.Operations(request).dispatch()
    else:
        assert target.Operations(request).dispatch() == {"already_absent": True}
        assert not any(call[0] == effect for call in boundary.calls)
    assert home.exists()


def test_native_create_keeps_private_payload_off_argv_and_checks_state_identity(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
) -> None:
    """A lobby for another state is refused before the API sees private data."""
    request, home, boundary = native_run
    payload = {
        "runner_state_folder": "test-runs/" + CASE,
        "name": CASE,
        "profile_id": "fixture-profile",
        "pin": "private-lobby-pin",
        "runner": {"mounts": []},
    }
    boundary.api["lobbies/create"] = {"success": True, "lobby_id": "allocated-7"}
    request.update(action="create", payload=payload)
    assert target.Operations(request).dispatch() == {
        "success": True,
        "lobby_id": "allocated-7",
    }
    argv, stdin = boundary.calls[-1]
    assert stdin is not None
    assert json.loads(stdin) == payload
    assert "private-lobby-pin" not in " ".join(argv)
    assert argv[-4:] == (
        "--header",
        "Content-Type: application/json",
        "--data-binary",
        "@-",
    )
    payload["runner_state_folder"] = "test-runs/foreign"
    before = len(boundary.calls)
    with pytest.raises(native_records.NativeError, match="does not match owned state"):
        target.Operations(request).dispatch()
    assert len(boundary.calls) == before
    assert sorted(path.name for path in home.iterdir()) == [
        ".native-control",
        ".native-evidence",
        ".native-owner",
    ]


def test_native_inspection_canonicalizes_binds_without_touching_content(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    tmp_path: Path,
) -> None:
    """Host aliases resolve to the actual mounted directories before comparison."""
    request, home, boundary = native_run
    roms = tmp_path / "roms"
    bios = tmp_path / "bios"
    roms.mkdir()
    bios.mkdir()
    alias = tmp_path / "rom-alias"
    alias.symlink_to(roms, target_is_directory=True)
    container = native_container(home)
    container["Mounts"] = [
        {"Destination": "/home/retro", "Source": str(home), "Type": "bind"},
        {"Destination": "/roms", "Source": str(alias), "Type": "bind"},
    ]
    boundary.docker("inspect", CONTAINER, output=[container])
    request.update(
        action="inspect", content_roots={"roms": str(alias), "bios": str(bios)}
    )
    result = target.Operations(request).dispatch()
    assert result["content_roots"] == {"roms": str(roms), "bios": str(bios)}
    observed = native_records.record(result["container"])
    assert native_records.sequence(observed["Mounts"])[1] == {
        "Destination": "/roms",
        "Source": str(roms),
        "Type": "bind",
    }
    assert alias.is_symlink()
    assert list(roms.iterdir()) == list(bios.iterdir()) == []
