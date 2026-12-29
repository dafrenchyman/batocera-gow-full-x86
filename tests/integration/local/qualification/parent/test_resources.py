"""Release parent work only after exact effective resource admission."""

import base64
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.qualification.commands import SystemProcesses
from batocera_gow.host.qualification.parent.files import install_files
from batocera_gow.host.qualification.parent.native import driver_docker
from batocera_gow.host.qualification.parent.resources import (
    RESOURCE_GATE,
    admit_resources,
    await_resource_gate,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    config as native_config,
)
from tests.integration.local.qualification.parent_fixtures import (
    IMAGE,
    ParentProcessTransport,
    parent_gate_checks,
)

from .resources import FIXTURES


def test_parent_driver_pins_actual_docker_cli_closure_without_daemon_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The driver CLI works by absolute Nix closure with no PATH or host helpers."""
    for key in (
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
        "DOCKER",
    ):
        monkeypatch.delenv(key, raising=False)
    executable = driver_docker()
    assert Path(executable).is_relative_to("/nix/store")
    process = SystemProcesses().run(
        [executable, "--version"],
        cwd=Path.cwd(),
        environment={"PATH": "/unavailable"},
        timeout=10,
    )
    assert process.returncode == 0
    assert process.stdout.startswith("Docker version ")


@pytest.mark.parametrize(
    "override",
    ["DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"],
)
def test_parent_driver_refuses_explicit_other_daemon(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    override: str,
) -> None:
    """Endpoint settings cannot silently reach the default daemon on the target."""
    monkeypatch.setenv(override, "other-daemon")
    with pytest.raises(ValueError, match="endpoint override"):
        driver_docker()
    checks = parent_gate_checks(tmp_path)
    checks.remote = ParentProcessTransport(tmp_path, "none")
    checks.native = native_config()
    artifacts = Artifacts(tmp_path / "endpoint-refusal", uuid.uuid4().hex)
    try:
        result = checks.run(artifacts)
        assert result["status"] == "failed"
        assert not (artifacts.path / "remote-runner.json").exists()
    finally:
        artifacts.close()


def test_parent_driver_fixture_subtree_remains_readable_under_private_umask(
    tmp_path: Path,
) -> None:
    """Only the mounted driver-source subtree admits the dropped app UID."""
    root = tmp_path / "private-driver"
    root.mkdir(mode=0o700)
    original = os.umask(0o077)
    try:
        install_files(
            root,
            {
                (
                    "tests/integration/runtime/parent_input/executable_fixtures/parent_input.py"
                ): base64.b64encode(b'"""Finite diagnostic driver."""\n').decode(),
            },
        )
    finally:
        os.umask(original)
    fixture = root / "tests/integration/runtime/parent_input/executable_fixtures"
    assert root.stat().st_mode & 0o777 == 0o700
    assert fixture.stat().st_mode & 0o777 == 0o755
    assert (fixture / "parent_input.py").stat().st_mode & 0o777 == 0o644


@pytest.mark.parametrize("role", ["driver", "producer", "consumer"])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "docker-memory",
        "kernel-memory",
        "kernel-swap",
        "kernel-cpu",
        "kernel-pids",
    ],
)
def test_parent_resources_gate_real_child_before_any_fixture_work(
    tmp_path: Path, role: str, damage: str
) -> None:
    """A modeled resource mismatch cannot release a real owned input-work gate."""
    cpus = 2 if role == "driver" else 4
    prefix = {"driver": "pytest", "producer": "source", "consumer": "consumer"}[role]
    name = "gow-parent-" + prefix + "-" + "d" * 32
    owner = "d" * 32 if role == "driver" else name
    limits = {
        "Memory": 4294967296,
        "MemorySwap": 4294967296,
        "NanoCpus": cpus * 1000000000,
        "PidsLimit": 512,
    }
    container: dict[str, object] = {
        "Id": "c" * 64,
        "Name": "/" + name,
        "Image": IMAGE,
        "Config": {"Labels": {"io.gow.parent-input.owner": owner}},
        "State": {"Running": True, "Pid": os.getpid()},
        "HostConfig": limits,
    }
    if damage == "docker-memory":
        limits["Memory"] = 0
    kernel = ["0::/", "4294967296", "0", f"{cpus * 100000} 100000", "512"]
    faults = {
        "kernel-memory": (1, "max"),
        "kernel-swap": (2, "max"),
        "kernel-cpu": (3, "max 100000"),
        "kernel-pids": (4, "max"),
    }
    if damage in faults:
        index, value = faults[damage]
        kernel[index] = value
    inspection = tmp_path / "inspection.json"
    inspection.write_text(json.dumps([container]), encoding="utf-8")
    observed_kernel = tmp_path / "kernel.txt"
    observed_kernel.write_text("\n".join(kernel) + "\n", encoding="utf-8")
    work = tmp_path / "input-work-started"
    with subprocess.Popen(  # noqa: S603 - fixed owned gate fixture and project marker; no untrusted argv.
        [
            "/bin/sh",
            "-c",
            RESOURCE_GATE,
            "parent-resource-gate",
            sys.executable,
            str(FIXTURES / "parent_gate_child.py"),
            "work",
            str(work),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        grant = tmp_path / "resource-admitted"
        gate = grant if role == "consumer" else child.stdin
        arguments = (
            [
                sys.executable,
                str(FIXTURES / "parent_resources.py"),
                str(inspection),
                str(observed_kernel),
            ],
            name,
            IMAGE,
        )
        if damage == "none":
            proof = admit_resources(
                *arguments, gate=gate, deadline=time.monotonic() + 5
            )
            assert proof["gate_released"] is True
            assert proof["container"] == "c" * 64
            if role == "consumer":
                child.stdin.write(grant.read_text(encoding="utf-8"))
                child.stdin.flush()
        else:
            with pytest.raises(RuntimeError, match="resource"):
                admit_resources(
                    *arguments,
                    gate=gate,
                    deadline=time.monotonic() + 5,
                )
            assert not work.exists()
            assert not grant.exists()
        child.communicate(timeout=5)
        assert (child.returncode == 0) is (damage == "none")
    assert work.exists() is (damage == "none")


def test_parent_resource_gate_announces_before_admission() -> None:
    """A real child must be waiting before Docker inspection may begin."""
    with subprocess.Popen(  # noqa: S603 - fixed shell gate plus owned sibling fixture; no external input.
        [
            "/bin/sh",
            "-c",
            RESOURCE_GATE,
            "gate",
            sys.executable,
            str(FIXTURES / "parent_gate_child.py"),
            "released",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdout is not None
        assert child.stdin is not None
        await_resource_gate(child.stdout, deadline=time.monotonic() + 2)
        assert child.poll() is None
        child.stdin.write("gow-parent-resources\n")
        child.stdin.flush()
        assert child.stdout.readline() == "released\n"
        assert child.wait(timeout=2) == 0


@pytest.mark.parametrize("marker", ["wrong", ""])
def test_parent_resource_gate_refuses_unannounced_child(marker: str) -> None:
    """EOF or a foreign line cannot authorize a child resource inspection."""
    with subprocess.Popen(  # noqa: S603 - selected Python and fixed sibling marker fixture; no shell.
        [
            sys.executable,
            str(FIXTURES / "parent_gate_child.py"),
            "marker",
            marker,
        ],
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdout is not None
        with pytest.raises(RuntimeError, match="readiness differs"):
            await_resource_gate(child.stdout, deadline=time.monotonic() + 2)
        assert child.wait(timeout=2) == 0
