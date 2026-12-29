"""Observe original resource protocol fixtures."""

import json
import os
import socket
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import TypedDict, Unpack

import pytest

import batocera_gow.common.files as native_files
import batocera_gow.common.records as native_records
from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from batocera_gow.host.remote_payload.native import target
from tests.integration.local.native.validation.audio.fixtures import (
    pulse_idle_fallback,
    pulse_response,
)

IMAGE = "sha256:" + "a" * 64


CONTAINER = "b" * 64


CASE = "local-contract-nes-libretro"


OWNER_KEY = "synthetic-run-owner"


EMPTY_RUNNER: dict[str, Json] = {}


WOLF_ID = "f" * 64


WOLF_STARTED = "2026-11-22T00:00:00Z"


@pytest.fixture
def healthy_wolf(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Json]]:
    """Observe a real owned socket backing and model independent service responses."""
    runtime = tmp_path_factory.mktemp("pulse")
    (runtime / "session").mkdir()
    with socket.socket(socket.AF_UNIX) as pulse:
        pulse.bind(str(runtime / "session" / "pulse-socket"))
        yield {
            "Id": WOLF_ID,
            "Name": "/fixture-wolf",
            "Image": "installed-wolf-image",
            "Config": {"Env": ["XDG_RUNTIME_DIR=/socket-root/session"]},
            "Mounts": [
                {
                    "Type": "bind",
                    "Destination": "/socket-root",
                    "Source": str(runtime),
                }
            ],
            "State": {
                "Running": True,
                "Paused": False,
                "Restarting": False,
                "Status": "running",
                "StartedAt": WOLF_STARTED,
            },
        }


class RunOptions(TypedDict, total=False):
    """Describe the text subprocess options exercised by these transcripts."""

    input: str | None
    text: bool
    capture_output: bool
    timeout: float | None
    check: bool


class ProcessTranscript:
    """Supply raw executable responses and record argv separately from stdin."""

    def __init__(self) -> None:
        """Start with no permitted commands, so unexpected effects fail the test."""
        self.outputs: dict[tuple[str, ...], str] = {}
        self.failures: dict[
            tuple[str, ...], int | OSError | subprocess.TimeoutExpired
        ] = {}
        self.calls: list[tuple[tuple[str, ...], str | None]] = []
        self.api: dict[str, Json] = {}
        self.http_results: dict[str, tuple[int, int, str, str]] = {}

    def __call__(
        self,
        args: list[str],
        **options: Unpack[RunOptions],
    ) -> subprocess.CompletedProcess[str]:
        """Model only subprocess output, never application validation or dispatch."""
        assert options.get("text", True)
        assert options.get("capture_output", True)
        assert not options.get("check", False)
        timeout = options.get("timeout")
        assert timeout is None or 0 < timeout <= 30
        argv = tuple(args)
        self.calls.append((argv, options.get("input")))
        failure = self.failures.get(argv)
        if isinstance(failure, (OSError, subprocess.TimeoutExpired)):
            raise failure
        if isinstance(failure, int):
            return subprocess.CompletedProcess(
                args, failure, "private-output", "private-error"
            )
        if args[0] == "curl":
            endpoint = next(v for v in args if v.startswith("http://"))
            key = endpoint.removeprefix("http://localhost/api/v1/")
            response = self.http_results.get(key)
            if response is None:
                response = (0, 200, json.dumps(self.api[key]), "")
            code, status, output, stderr = response
            if "--write-out" in args:
                template = args[args.index("--write-out") + 1]
                output += template.replace("%{http_code}", str(status))
            return subprocess.CompletedProcess(args, code, output, stderr)
        assert argv in self.outputs, argv
        return subprocess.CompletedProcess(args, 0, self.outputs[argv], "")

    def docker(self, *args: str, output: Json = "", privileged: bool = False) -> None:
        """Register one explicit Docker transcript, without invoking a daemon."""
        prefix = ("sudo", "-n", "docker") if privileged else ("docker",)
        self.outputs[(*prefix, *args)] = (
            output if isinstance(output, str) else json.dumps(output)
        )


def native_request(root: Path, action: str) -> dict[str, object]:
    """Select an isolated native run and a finite subprocess budget."""
    return {
        "timeout": 20,
        "wolf_container": "fixture-wolf",
        "api_socket": str(root / "not-a-real-socket"),
        "action": action,
        "host_root": str(root),
        "case_id": CASE,
        "token": OWNER_KEY,
        "uid": os.getuid() or 1000,
        "gid": os.getgid() or 1000,
        "container_id": CONTAINER,
        "image": IMAGE,
        "build_id": "6" * 32,
        "release": "43.1",
        "cpu_variant": "generic",
        "display_backend": "xwayland-openbox",
        "profile": "fixture-profile",
    }


@pytest.fixture
def native_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[dict[str, object], Path, ProcessTranscript]:
    """Allocate real pinned state through dispatch, replacing only subprocesses."""
    root = tmp_path / "shared"
    root.mkdir(mode=0o700)
    request = native_request(root, "allocate")
    request["root_pin"] = native_files.identity(root.stat())
    result = target.Operations(request).dispatch()
    request["pin"] = result["pin"]
    boundary = ProcessTranscript()
    monkeypatch.setattr(subprocess, "run", boundary)
    return request, root / "test-runs" / CASE, boundary


def native_container(home: Path) -> dict[str, Json]:
    """Provide raw Docker ownership observations for one isolated run."""
    return {
        "Id": CONTAINER,
        "Name": "/fixture-owned",
        "Image": IMAGE,
        "Config": {
            "Labels": {"io.gow.integration.owner": OWNER_KEY},
            "Env": ["GOW_EMULATOR_CASE=nes-libretro"],  # pragma: allowlist secret
        },
        "Mounts": [{"Destination": "/home/retro", "Source": str(home), "Type": "bind"}],
        "State": {"Running": False, "Paused": False, "Status": "exited"},
    }


def allow_owned(boundary: ProcessTranscript, home: Path) -> dict[str, Json]:
    """Supply exact presence and inspection observations at the Docker boundary."""
    container = native_container(home)
    boundary.docker(
        "ps",
        "-aq",
        "--no-trunc",
        "--filter",
        "id=" + CONTAINER,
        output=CONTAINER + "\n",
    )
    boundary.docker("inspect", CONTAINER, output=[container])
    return container


def allow_snapshot(
    boundary: ProcessTranscript,
    containers: list[Json],
    lobbies: list[Json],
    wolf: dict[str, Json],
    *,
    idle_pulse: bool = False,
) -> None:
    """Supply raw discovery observations, including stopped containers."""
    boundary.api.update(
        sessions={"success": True, "sessions": []},
        lobbies={"success": True, "lobbies": lobbies},
    )
    observed: list[Json] = [*containers, wolf]
    ids = [str(native_records.record(value)["Id"]) for value in observed]
    boundary.docker("ps", "-aq", "--no-trunc", output="\n".join(ids))
    boundary.docker("inspect", *ids, output=observed)
    environment = sequence(record(wolf["Config"])["Env"])
    runtime = next(
        str(v).split("=", 1)[1]
        for v in environment
        if str(v).startswith("XDG_RUNTIME_DIR=")
    )
    server = "unix:" + runtime + "/pulse-socket"
    response = (
        pulse_idle_fallback(server=server, owner=26)
        if idle_pulse
        else pulse_response(server)
    )
    for kind in ("info", "sinks", "sources", "modules"):
        boundary.docker(
            "exec",
            str(wolf["Id"]),
            "timeout",
            "5",
            "pactl",
            "--server=" + server,
            "--format=json",
            *(["info"] if kind == "info" else ["list", kind]),
            output=json.dumps(response[kind]),
        )
