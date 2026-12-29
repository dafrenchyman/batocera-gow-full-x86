"""Observe original resource process identity."""

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path, PosixPath
from typing import Self, override

import pytest

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.validation.container import ENTRYPOINT
from batocera_gow.host.remote_payload.native.observations import process_identity
from batocera_gow.host.remote_payload.native.observations.process import (
    docker_inspect_runtime,
)
from batocera_gow.host.remote_payload.native.target import Operations
from tests.integration.local.native.observations.process_fixtures import close_child


def native_init_fixture_command(fault: str) -> tuple[str | None, list[str]]:
    """Select the saved v44 command or an independently modeled command control."""
    identifier = {
        "receiver": "receivers/stock_context_pointer_button",
        "transport": "transport/lifecycle",
        "emulator": "duckstation/opengl",
        "unknown-case": "frontend/unknown",
        "wrong-adapter": "system/packaged-runtime",
    }.get(fault, "frontend/full")
    if fault in ("raw-frontend", "raw-for-canonical", "null-case"):
        return (
            identifier if fault == "raw-for-canonical" else None,
            ["/opt/gow-full-x86/frontend.sh"],
        )
    command = [
        "/usr/bin/python3",
        "/opt/gow-full-x86/integration.py",
        "run",
        "frontend/display" if fault == "wrong-case" else identifier,
        "--manifest-version",
        "2" if fault == "wrong-manifest" else "1",
    ]
    if fault == "extra-argument":
        command.append("--extra")
    return None if fault == "unbound-dispatcher" else identifier, command


def write_native_init_fixture_command(path: Path, command: list[str]) -> None:
    """Model the v44 init argv while keeping live kernel identity independent."""
    arguments = ["python3", "/opt/gow-full-x86/runtime.py", "entrypoint", *command]
    path.write_bytes(b"\0".join(os.fsencode(value) for value in arguments) + b"\0")


def damage_native_init_before_inspection(
    fault: str,
    container: dict[str, object],
    labels: dict[str, object],
    command_file: Path,
) -> None:
    """Change one independently observed Docker/source/argv prerequisite."""
    if fault == "entrypoint":
        effective = record(container["Config"])
        effective["Entrypoint"] = ["/foreign/entrypoint"]
        container["Config"] = effective
    elif fault == "pid-mode":
        container["HostConfig"] = {"Privileged": False, "PidMode": "host"}
    elif fault == "privileged":
        container["HostConfig"] = {"Privileged": True, "PidMode": "private"}
    elif fault == "build-id":
        labels["io.gow.full-x86.build-id"] = "f" * 32
    elif fault == "command":
        command_file.write_bytes(b"python3\0/foreign/runtime.py\0entrypoint\0")
    elif fault == "wrong-proc-case":
        command_file.write_bytes(
            command_file.read_bytes().replace(b"frontend/full", b"frontend/display")
        )


def damage_native_init_during_inspection(
    fault: str,
    container: dict[str, object],
    labels: dict[str, object],
    child: subprocess.Popen[bytes],
) -> None:
    """Change identity after the reader received a valid real-process binding."""
    if fault == "exit":
        child.terminate()
        child.wait(timeout=5)
    elif fault == "replacement":
        observed_state = record(container["State"])
        observed_state["Pid"] = child.pid + 1
        container["State"] = observed_state
    elif fault == "post-build-id":
        labels["io.gow.full-x86.build-id"] = "f" * 32


@pytest.fixture
def owned_idle_child() -> Iterator[subprocess.Popen[bytes]]:
    """Own the idle child before any proc-observation setup can fail."""
    child = subprocess.Popen(  # noqa: S603 - exact owned idle fixture.
        [sys.executable, str(Path(__file__).parents[2] / "processes/sleep_child.py")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield child
    finally:
        close_child(child)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "raw-frontend",
        "receiver",
        "transport",
        "emulator",
        "raw-for-canonical",
        "null-case",
        "unbound-dispatcher",
        "unknown-case",
        "wrong-case",
        "wrong-proc-case",
        "wrong-manifest",
        "extra-argument",
        "wrong-adapter",
        "wrong-transport-role",
        "entrypoint",
        "pid-mode",
        "privileged",
        "build-id",
        "command",
        "exit",
        "replacement",
        "post-build-id",
        "reader-failure",
    ],
)
def test_native_host_inspection_binds_real_init_lifetime_and_namespace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    owned_idle_child: subprocess.Popen[bytes],
) -> None:
    """Synthetic Docker/source observations bind a real child pidfd/ns/executable."""
    child = owned_idle_child
    command_file = tmp_path / "init-command"
    canonical_id, command = native_init_fixture_command(fault)
    write_native_init_fixture_command(command_file, command)
    real_path = Path

    class InitPath(PosixPath):
        """Control only argv observation; all numeric kernel identities stay real."""

        @override
        def __truediv__(self, key: str | os.PathLike[str]) -> Self:
            path = super().__truediv__(key)
            if path == real_path(f"/proc/{child.pid}/cmdline"):
                return type(self)(command_file)
            return path

    image_id, container_id = "sha256:" + "a" * 64, "b" * 64
    labels: dict[str, object] = {
        "org.opencontainers.image.revision": "worktree",
        "io.gow.full-x86.input.sha256": "d" * 64,
        "org.opencontainers.image.version": "44",
        "io.gow.full-x86.cpu-variant": "v3",
        "io.gow.full-x86.display-backend": "stock-labwc",
        "io.gow.full-x86.experimental": "true",
        "io.gow.full-x86.source.kind": "worktree",
        "io.gow.full-x86.build-id": "c" * 32,
    }
    home = tmp_path / "test-runs" / ("e" * 32)
    container: dict[str, object] = {
        "Id": container_id,
        "Image": image_id,
        "Config": {
            "Entrypoint": ENTRYPOINT,
            "Cmd": command,
            "Labels": {"io.gow.integration.owner": "fixture-owner"},
        },
        "HostConfig": {"Privileged": False, "PidMode": "private"},
        "State": {"Pid": child.pid, "Running": True},
        "Mounts": [{"Destination": "/home/retro", "Source": str(home)}],
    }

    class InitOperations(Operations):
        """Replace only Docker transport with explicit independent observations."""

        @override
        def docker(self, *argv: str) -> str:
            if argv == ("inspect", container_id):
                return json.dumps([container])
            assert argv == ("image", "inspect", image_id)
            return json.dumps(
                [
                    {
                        "Id": image_id,
                        "Config": {
                            "Labels": labels,
                            "Entrypoint": ENTRYPOINT,
                            "Cmd": ["/opt/gow-full-x86/frontend.sh"],
                        },
                    }
                ]
            )

        @override
        def command(self, argv: list[str], data: str | None = None) -> str:
            assert argv[:4] == ["docker", "exec", "-i", container_id]
            assert data is not None
            binding = record(record(json.loads(data))["native_init"])
            proc = real_path(f"/proc/{child.pid}")
            namespace = (proc / "ns/pid").stat()
            executable = (proc / "exe").stat()
            stat_fields = (proc / "stat").read_text(encoding="ascii").rsplit(") ", 1)
            assert binding["start_time_ticks"] == int(stat_fields[1].split()[19])
            assert binding["pid_namespace_device"] == namespace.st_dev
            assert binding["pid_namespace_inode"] == namespace.st_ino
            assert binding["executable_device"] == executable.st_dev
            assert binding["executable_inode"] == executable.st_ino
            damage_native_init_during_inspection(fault, container, labels, child)
            if fault == "reader-failure":
                return json.dumps(
                    {"ok": False, "inspection_failure": {"code": "native-app-ancestry"}}
                )
            return json.dumps({"ok": True, "result": {"authenticated": True}})

    request: dict[str, object] = {
        "timeout": 5,
        "wolf_container": "fixture-only",
        "api_socket": "/fixture-only",
        "image": image_id,
        "container_id": container_id,
        "source": "worktree",
        "build_id": labels["io.gow.full-x86.build-id"],
        "stock_sha256": "d" * 64,
        "release": "44",
        "cpu_variant": "v3",
        "display_backend": "stock-labwc",
        "uid": 1000,
        "gid": 1000,
        "host_root": str(tmp_path),
        "case_id": "e" * 32,
        "transport_diagnostic": fault
        in (
            "receiver",
            "transport",
            "wrong-transport-role",
        ),
        "token": "fixture-owner",
    }
    if canonical_id is not None or fault == "null-case":
        request["canonical_id"] = canonical_id
    damage_native_init_before_inspection(fault, container, labels, command_file)
    monkeypatch.setattr(process_identity, "Path", InitPath)
    operation = InitOperations(request)
    if fault in {"none", "raw-frontend", "receiver", "transport", "emulator"}:
        assert docker_inspect_runtime(operation) == {"authenticated": True}
    else:
        with pytest.raises(NativeError):
            docker_inspect_runtime(operation)
