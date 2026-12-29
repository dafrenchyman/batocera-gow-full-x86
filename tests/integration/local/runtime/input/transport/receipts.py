"""Seed fixture transport authority and read its persisted stock context."""

import json
import os
import time
from pathlib import Path

import batocera_gow.runtime.input.process_pins as input_process_pins
from batocera_gow.runtime.input.requests import filesystem_identity


def fixture_init_identity() -> dict[str, int]:
    """Observe the root fixture actor modeling installed PID1."""
    namespace = Path("/proc/self/ns/pid").stat()
    return {
        "start_time_ticks": input_process_pins.process_stat(os.getpid())[1],
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
    }


def binding_files(home: Path) -> dict[str, str]:
    """Seed the root-owned transport binding and finite renewable lease."""
    home.mkdir()
    control = home / ".native-control"
    control.mkdir(mode=0o700)
    (home / ".native-owner").write_text("root-transport-test", encoding="utf-8")
    value = {
        "schema": 1,
        "run_id": "finite-eight",
        "image": "sha256:" + "1" * 64,
        "build_id": "3" * 32,
        "container_id": "4" * 64,
        "token": "root-transport-test",
        "init": fixture_init_identity(),
        "home": filesystem_identity(home.stat()),
        "control": filesystem_identity(control.stat()),
    }
    path = control / "transport-request.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(0o600)
    (control / "lease").write_text(
        json.dumps({"expires": time.monotonic() + 90}), encoding="utf-8"
    )
    return {
        "GOW_NATIVE_TRANSPORT": "stock-eight",
        "GOW_NATIVE_TRANSPORT_RUN": str(value["run_id"]),
        "GOW_NATIVE_TRANSPORT_IMAGE": str(value["image"]),
        "GOW_NATIVE_TRANSPORT_BUILD_ID": str(value["build_id"]),
        "GOW_NATIVE_TRANSPORT_OWNER": str(value["token"]),
    }


def read_default_context(path: Path) -> str:
    """Read the fixture's persisted context name, rejecting malformed JSON types."""
    value: object = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError(value)
    name: object = value.get("name")
    if not isinstance(name, str):
        raise TypeError(value)
    return name
