"""Test image admission."""

import subprocess
import time
from pathlib import Path

import pytest

import batocera_gow.common.files as native_files
import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json, decode, record, sequence
from batocera_gow.host.remote_payload.native import target
from tests.integration.local.native.observations.protocol_fixtures import (
    IMAGE,
    WOLF_ID,
    WOLF_STARTED,
    ProcessTranscript,
    allow_snapshot,
    native_request,
)
from tests.integration.local.native.operations.image_fixtures import image_observation
from tests.integration.local.native.validation.audio.fixtures import audio_health


@pytest.mark.parametrize("damage", ["absent", "identity", "entrypoint", "kind", "none"])
def test_native_image_status_never_loads_or_pulls_unqualified_image(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    """Presence requires exact provenance and supervisor ancestry, not only a tag."""
    request = native_request(tmp_path, "image_status")
    request.update(source="d" * 40, build_id="6" * 32)
    boundary = ProcessTranscript()
    image = image_observation()
    if damage == "identity":
        image["Id"] = "sha256:" + "f" * 64
    elif damage == "entrypoint":
        image["Config"] = {**record(image["Config"]), "Entrypoint": ["/bin/sh"]}
    elif damage == "kind":
        config = record(image["Config"])
        labels = record(config["Labels"])
        labels["io.gow.full-x86.source.kind"] = "worktree"
        config["Labels"] = labels
        image["Config"] = config
    boundary.docker(
        "image",
        "ls",
        "--quiet",
        "--no-trunc",
        output="" if damage == "absent" else IMAGE + "\n",
    )
    boundary.docker("image", "inspect", IMAGE, output=[image])
    monkeypatch.setattr(subprocess, "run", boundary)
    if damage in {"identity", "entrypoint", "kind"}:
        with pytest.raises(native_records.NativeError):
            target.Operations(request).dispatch()
    else:
        assert target.Operations(request).dispatch() == (
            {"present": False}
            if damage == "absent"
            else {"present": True, "image": IMAGE, "identity": None}
        )
    assert all(
        call[0][1:3] in (("image", "ls"), ("image", "inspect"))
        for call in boundary.calls
    )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("action", ["image_chunk", "image_load"])
def test_removed_chunk_launch_forms_refuse_without_creating_an_archive(
    native_run: tuple[dict[str, object], Path, ProcessTranscript],
    action: str,
) -> None:
    """Only the maintained bounded continuous stream may deliver a new image."""
    request, home, boundary = native_run
    request.update(action=action, offset=0, data="YQ==")
    before = sorted(path.name for path in home.iterdir())
    with pytest.raises(native_records.NativeError, match="Unknown native operation"):
        target.Operations(request).dispatch()
    assert sorted(path.name for path in home.iterdir()) == before
    assert not (home / ".native-image.tar").exists()
    assert boundary.calls == []


@pytest.mark.parametrize(
    "damage", ["none", "root", "render", "wolf", "profile", "runtime"]
)
def test_native_preflight_derives_pinned_roots_and_effective_runtime_capabilities(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
    healthy_wolf: dict[str, Json],
) -> None:
    """Raw installed observations must agree before a disposable run can be prepared."""
    shared = tmp_path / "shared"
    shared.mkdir(mode=0o700)
    runtime = Path(str(record(sequence(healthy_wolf["Mounts"])[0])["Source"]))
    roms = tmp_path / "roms"
    bios = tmp_path / "bios"
    roms.mkdir()
    bios.mkdir()
    request = native_request(shared, "preflight")
    request.update(
        local_root="/wolf-state",
        content_roots={"roms": str(roms), "bios": str(bios)},
        protected=[str(tmp_path / "production")],
        render_node=str(roms) if damage == "render" else "/dev/null",
        source="d" * 40,
        build_id="6" * 32,
    )
    # /dev/null supplies only a harmless character-device type observation,
    # never evidence of a GPU, device access or an actual native capability.
    boundary = ProcessTranscript()
    boundary.api["profiles"] = {
        "success": True,
        "profiles": [] if damage == "profile" else [{"id": "fixture-profile"}],
    }
    boundary.docker(
        "inspect",
        "fixture-wolf",
        output=[
            {
                "Id": "f" * 64,
                "Name": "/fixture-wolf",
                "Image": "installed-wolf-image",
                "Config": {
                    "Env": [
                        "HOST_APPS_STATE_FOLDER=/wolf-state",
                        "XDG_RUNTIME_DIR="
                        + (
                            "relative/session"
                            if damage == "runtime"
                            else "/socket-root/session"
                        ),
                        "NVIDIA_DRIVER_VOLUME_NAME=fixture-driver",
                        "WOLF_STOP_CONTAINER_ON_EXIT=TRUE",
                    ]
                },
                "Mounts": [
                    {
                        "Type": "bind",
                        "Destination": "/wolf-state",
                        "Source": str(shared),
                        "RW": True,
                    },
                    {
                        "Type": "bind",
                        "Destination": "/socket-root",
                        "Source": str(runtime),
                        "RW": True,
                    },
                ],
                "State": {
                    "Running": damage != "wolf",
                    "Paused": False,
                    "Restarting": False,
                    "Status": "running",
                    "StartedAt": WOLF_STARTED,
                },
            }
        ],
    )
    wolf = record(
        sequence(decode(boundary.outputs[("docker", "inspect", "fixture-wolf")]))[0]
    )
    allow_snapshot(boundary=boundary, containers=[], lobbies=[], wolf=wolf)
    info = shared.stat()
    boundary.docker(
        "exec",
        "f" * 64,
        "stat",
        "-Lc",
        "%d %i",
        "/wolf-state",
        output=f"{info.st_dev} {info.st_ino + (1 if damage == 'root' else 0)}",
    )
    boundary.docker(
        "image",
        "inspect",
        "installed-wolf-image",
        output=[
            {
                "Config": {
                    "Labels": {
                        "org.opencontainers.image.revision": (
                            # pragma: allowlist nextline secret
                            "2438f657400a304fd4d3ac485399d568a99d9975"
                        )
                    }
                }
            }
        ],
    )
    boundary.docker("image", "inspect", IMAGE, output=[image_observation()])
    boundary.docker(
        "volume",
        "inspect",
        "fixture-driver",
        output=[{"Mountpoint": str(tmp_path / "driver-volume")}],
    )
    original_read = Path.read_text

    def filesystem_text(
        path: Path,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        """Provide a synthetic kernel device table, leaving owned files real."""
        if path == Path("/proc/devices"):
            return "Character devices:\n 13 input\n241 hidraw\n"
        return original_read(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(subprocess, "run", boundary)
    monkeypatch.setattr(Path, "read_text", filesystem_text)
    if damage != "none":
        with pytest.raises(
            native_records.NativeError,
            match=(
                r"backing is not proven|render node|not qualified|"
                r"profile is unavailable|absolute/literal"
            ),
        ):
            target.Operations(request).dispatch()
    else:
        result = target.Operations(request).dispatch()
        assert result["root_pin"] == native_files.identity(shared.stat())
        assert result["runtime_local"] == "/socket-root/session"
        assert result["runtime_host"] == str(runtime / "session")
        assert result["driver_mount"] == {
            "name": "fixture-driver",
            "source": str(tmp_path / "driver-volume"),
        }
        assert result["device_rules"] == ["c 13:* rwm", "c 241:* rwm"]
        assert result["stop_container_on_exit"] is True
        assert result["image"] == IMAGE
        assert result["snapshot"] == {
            "health": {
                "wolf_id": WOLF_ID,
                "wolf_started": WOLF_STARTED,
                "wolf_running": True,
                "pulse_socket": True,
                "pulse_audio": audio_health("unix:/socket-root/session/pulse-socket"),
            },
            "session_count": 0,
            "lobbies": [],
            "containers": [
                {
                    "id": WOLF_ID,
                    "name": "/fixture-wolf",
                    "image": "installed-wolf-image",
                    "running": True,
                    "paused": False,
                    "status": "running",
                    "owner": None,
                    "home": [],
                    "native": False,
                }
            ],
        }
    assert list(shared.iterdir()) == []
    assert not any(
        call[0][1] in {"run", "pull", "load", "restart"}
        for call in boundary.calls
        if call[0][0] == "docker"
    )


def test_native_expired_deadline_refuses_before_starting_an_external_process(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A finite request lifetime is enforced even before the first subprocess starts."""
    ticks = iter([100.0, 121.0])
    monkeypatch.setattr(time, "monotonic", lambda: next(ticks))
    boundary = ProcessTranscript()
    monkeypatch.setattr(subprocess, "run", boundary)
    service = target.Operations(native_request(tmp_path, "image_status"))
    with pytest.raises(native_records.NativeError, match="deadline expired"):
        service.dispatch()
    assert boundary.calls == []
