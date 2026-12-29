"""Operation fixtures."""

import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.remote_payload.contracts import UI_REVISION
from batocera_gow.host.remote_payload.deployment import operation, process
from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from tests.integration.local.native.observations.protocol_fixtures import (
    CONTAINER,
    IMAGE,
    ProcessTranscript,
)
from tests.integration.local.native.operations.image_fixtures import image_observation


@pytest.fixture
def deployment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[operation.Deployment, dict[str, Json], ProcessTranscript]:
    """Keep every remote write under temporary explicitly injected paths."""
    root = tmp_path / "deployment"
    home = tmp_path / "native-home"
    config = tmp_path / "config.toml"
    config.write_text("unrelated = 'keep'\n", encoding="utf-8")
    config.chmod(0o640)
    service = operation.Deployment(root, home=home, config=config)
    boundary = ProcessTranscript()
    boundary.docker(
        "image",
        "ls",
        "--format",
        "{{.ID}}",
        output="ui-image\nui-image\n",
        privileged=True,
    )
    boundary.docker(
        "image",
        "inspect",
        "ui-image",
        output=[
            {
                "RepoTags": ["fixture/wolf-ui:local"],
                "Config": {
                    "Labels": {"org.opencontainers.image.revision": UI_REVISION}
                },
            }
        ],
        privileged=True,
    )
    boundary.docker(
        "image", "inspect", IMAGE, output=[image_observation()], privileged=True
    )
    boundary.docker(
        "run",
        "--rm",
        "--network",
        "none",
        "--entrypoint",
        "/opt/gow-full-x86/check-runtime.sh",
        IMAGE,
        privileged=True,
    )
    boundary.docker("ps", "-aq", output="", privileged=True)
    boundary.outputs[("systemctl", "restart", "wolf.service")] = ""
    boundary.api.update(
        sessions={"success": True, "sessions": []},
        lobbies={"success": True, "lobbies": []},
        profiles={"success": True, "profiles": []},
    )
    monkeypatch.setattr(subprocess, "run", boundary)

    def managed_snapshot(*, root: Path) -> dict[str, Json]:
        assert root == service.config.parent.parent
        return {"fixture": "managed-service-caller"}

    def managed_restart(
        expected: dict[str, Json],
        *,
        root: Path,
    ) -> dict[str, Json]:
        assert expected == managed_snapshot(root=root)
        process.command(["systemctl", "restart", "wolf.service"])
        return expected

    # Actual service identity/process checks have their own real process fixture.
    monkeypatch.setattr(operation, "managed_wolf_snapshot", managed_snapshot)
    monkeypatch.setattr(operation, "restart_managed_wolf", managed_restart)
    request: dict[str, Json] = {
        "action": "prepare",
        "image": IMAGE,
        "image_id": IMAGE,
        "local": True,
        "adapter_revision": "d" * 40,
        "build_id": "6" * 32,
        "release": "43.1",
        "cpu_variant": "generic",
        "display_backend": "xwayland-openbox",
        "required_bytes": 0,
        "service": {"fixture": "managed-service-caller"},
    }
    return service, request, boundary


def deployment_container(service: operation.Deployment) -> dict[str, Json]:
    """Describe automatic mounts and capabilities independently of validation."""
    return {
        "Id": CONTAINER,
        "Name": "/WolfExperimental_11111111-2222-3333-4444-555555555555",
        "Image": IMAGE,
        "Config": {
            "Image": IMAGE,
            "Env": [
                "PUID=1000",
                "PGID=1000",
                "PASSWORD=private-env",
                "PULSE_SERVER=unix:/run/pulse",
            ],
        },
        "State": {"Running": True, "Status": "running"},
        "Mounts": [
            {"Destination": "/home/retro", "Source": str(service.home), "RW": True},
            {
                "Destination": "/home/retro/userdata/roms",
                "Source": str(service.root.parent / "roms"),
                "RW": False,
            },
            {
                "Destination": "/home/retro/userdata/bios",
                "Source": str(service.root.parent / "bios"),
                "RW": False,
            },
            {
                "Destination": "/usr/nvidia",
                "Source": str(service.root.parent / "drivers"),
                "RW": True,
            },
            {
                "Destination": "/usr/bin/fake-udev",
                "Source": str(service.root.parent / "fake-udev"),
                "RW": False,
            },
            {
                "Destination": "/run/udev",
                "Source": str(service.root.parent / "udev"),
                "RW": True,
            },
        ],
        "HostConfig": {
            "IpcMode": "private",
            "Privileged": False,
            "PidMode": "",
            "CapAdd": ["CAP_NET_ADMIN", "SYS_NICE"],
            "Devices": [{"PathInContainer": "/dev/uinput"}],
        },
    }


def allow_deployment_inspect(
    service: operation.Deployment,
    request: dict[str, Json],
    boundary: ProcessTranscript,
    container: dict[str, Json],
) -> None:
    """Supply synthetic identity and graphics transcripts without launching an app."""
    boundary.docker("ps", "-aq", output=CONTAINER, privileged=True)
    boundary.docker("inspect", CONTAINER, output=[container], privileged=True)
    boundary.docker(
        "exec",
        CONTAINER,
        "/bin/cat",
        "/run/gow-full-x86-session.json",
        output={
            "puid": 1000,
            "pgid": 1000,
            "display": ":0",
            # Inspected guest metadata only; this path is never opened locally.
            "xauthority": "/tmp/gow-full-x86-fixture/Xauthority",  # noqa: S108
        },
        privileged=True,
    )
    boundary.docker(
        "exec",
        CONTAINER,
        "/usr/bin/readlink",
        "/userdata",
        output="/home/retro/userdata\n",
        privileged=True,
    )
    boundary.docker(
        "exec",
        CONTAINER,
        "/bin/cat",
        "/home/retro/.gow-full-x86-state.json",
        output={"release": "43.1", "puid": 1000, "pgid": 1000},
        privileged=True,
    )
    boundary.docker(
        "exec",
        CONTAINER,
        "/bin/ps",
        "-eo",
        "pid,ppid,comm",
        output="PID PPID COMMAND\n1 0 supervisor\n",
        privileged=True,
    )
    boundary.docker(
        "exec",
        "--user",
        "1000:1000",
        "--env",
        "DISPLAY=:0",
        "--env",
        # pragma: allowlist nextline secret
        "XAUTHORITY=/tmp/gow-full-x86-fixture/Xauthority",
        "--env",
        "LD_LIBRARY_PATH=/usr/nvidia/lib:/usr/nvidia/lib32",
        CONTAINER,
        "glxinfo",
        "-B",
        output="OpenGL renderer: NVIDIA fixture",
        privileged=True,
    )
    boundary.docker(
        "logs",
        "--tail",
        "2000",
        CONTAINER,
        output="ready\nAuthorization: Bearer private-log\nfinished",
        privileged=True,
    )
    request.update(
        action="logs",
        roms_root=str(service.root.parent / "roms"),
        bios_root=str(service.root.parent / "bios"),
    )


def damage_container_observation(
    service: operation.Deployment, container: dict[str, Json], damage: str
) -> None:
    """Alter one raw Docker isolation observation, not the validator's result."""
    mounts = [record(item) for item in sequence(container["Mounts"])]
    host = record(container["HostConfig"])
    if damage == "image":
        container["Image"] = "sha256:" + "f" * 64
    elif damage == "home":
        mounts[0]["Source"] = str(service.root.parent / "foreign-home")
    elif damage == "duplicate":
        mounts.append(dict(mounts[0]))
    elif damage == "writable-roms":
        mounts[1]["RW"] = True
    elif damage == "automatic":
        mounts.pop()
    elif damage == "nvidia":
        mounts[3]["RW"] = False
    host_changes: dict[str, tuple[str, Json]] = {
        "ipc": ("IpcMode", "host"),
        "caps": ("CapAdd", ["SYS_ADMIN", "SYS_NICE", "NET_ADMIN"]),
        "uinput": ("Devices", []),
    }
    if damage in host_changes:
        key, value = host_changes[damage]
        host[key] = value
    container["Mounts"] = list(mounts)
    container["HostConfig"] = host


def local_size(
    args: Sequence[str], *, stdin: str | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    """Model only the producer's exact local image-size inspection."""
    assert list(args) == [
        "docker",
        "image",
        "inspect",
        "--format",
        "{{.Size}}",
        IMAGE,
    ]
    assert stdin is None
    assert check
    return subprocess.CompletedProcess(args, 0, "123", "")
