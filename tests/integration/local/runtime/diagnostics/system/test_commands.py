"""Preserve commands contracts through actual owned boundaries."""

import base64
import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

import pytest

from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.input.process_pins import process_stat
from batocera_gow.runtime.session.process import (
    ProcessSupervisor,
    launch_process,
    unreaped_child_identity,
)

from .fixtures import FIXTURE, V43


def launch_exited(
    command: Sequence[str],
    *,
    env: Mapping[str, str] | None,
    stdout: TextIO | int | None,
    stderr: int | None,
    pass_fds: Sequence[int],
) -> subprocess.Popen[bytes]:
    """Return the real exited child while deliberately retaining kernel ownership."""
    child = launch_process(
        command=command, env=env, stdout=stdout, stderr=stderr, pass_fds=pass_fds
    )
    os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
    return child


def test_exited_unreaped_system_child_retains_identity_status_and_binary_streams(
    tmp_path: Path,
) -> None:
    """Kernel-owned zombies are receipts, never admitted as live actors."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.environment = dict(os.environ)
    setup.supervisor = ProcessSupervisor(
        process_factory=launch_exited, monotonic=time.monotonic, sleep=time.sleep
    )
    try:
        child = evidence.run(
            "fast-exit",
            lambda: setup.command([sys.executable, str(FIXTURE), "23"]),
        )
        assert child.returncode == 23
        assert child.stdout == b"child stdout\x00\xff\n"
        assert child.stderr == b"original child stderr\x00\xfe\n"
        start = setup.children[0]["start"]
        assert isinstance(start, int)
        assert start > 0
    finally:
        setup.supervisor.close()
        evidence.close()


def test_unreaped_identity_does_not_weaken_live_actor_admission() -> None:
    """The shared owned-child helper accepts a zombie which process_stat rejects."""
    child = launch_exited(
        command=[sys.executable, str(FIXTURE), "23"],
        env=None,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        pass_fds=(),
    )
    try:
        parent, start = unreaped_child_identity(child)
        assert parent == os.getpid()
        assert start > 0
        with pytest.raises(ProcessLookupError):
            process_stat(child.pid)
        assert child.wait(timeout=1) == 23
    finally:
        child.wait(timeout=1)


def test_owned_wait_does_not_reset_original_timeout_between_polls() -> None:
    """A controlled clock exhausts one budget while the actual owned child lives."""
    now = 0.0

    def advance(seconds: float) -> None:
        nonlocal now
        now += seconds

    owner = ProcessSupervisor(
        process_factory=launch_process, monotonic=lambda: now, sleep=advance
    )
    child = owner.spawn(
        [sys.executable, str(FIXTURE), "hang"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with pytest.raises(subprocess.TimeoutExpired) as caught:
            owner.wait_child(child, timeout=0.12)
        assert caught.value.timeout == 0.12
        assert now == pytest.approx(0.12)
        assert child.poll() is None
    finally:
        owner.close(grace=0)


def test_original_binary_child_output_and_exit_survive_operation_retention(
    tmp_path: Path,
) -> None:
    """The real child, sole drains and durable publisher retain unclassified bytes."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.environment = dict(os.environ)
    try:
        child = evidence.run(
            "actual-child",
            lambda: setup.command(
                [
                    sys.executable,
                    str(FIXTURE),
                    "23",
                ]
            ),
        )
        assert child.returncode == 23
        assert child.stdout == b"child stdout\x00\xff\n"
        assert child.stderr == b"original child stderr\x00\xfe\n"
    finally:
        setup.supervisor.close()
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    assert (
        base64.b64decode(operation["stdout"]["bytes_base64"])
        == b"child stdout\x00\xff\n"
    )
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert operation["stdout"]["eof"] is True
    assert operation["stderr"]["eof"] is True
    assert setup.children[0]["exit"] == 23
    assert setup.children[0]["stdout_eof"] is True
    assert "pipe_writers" not in operation["children"][0]
    assert (directory / "system-operations.json").stat().st_mode & 0o777 == 0o600
    progress = [
        json.loads(line)
        for line in (directory / "system-progress.jsonl").read_bytes().splitlines()
    ]
    assert [(row["operation"], row["status"]) for row in progress] == [
        ("actual-child", "entered"),
        ("actual-child", "passed"),
    ]


def test_timed_out_child_retains_original_bytes_and_real_settlement(
    tmp_path: Path,
) -> None:
    """A timeout remains a failure with its emitted bytes and observed child exit."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.environment = dict(os.environ)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            evidence.run(
                "timed-child",
                lambda: setup.command(
                    [
                        sys.executable,
                        str(FIXTURE),
                        "hang",
                    ],
                    timeout=0.2,
                ),
            )
    finally:
        setup.supervisor.close()
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    assert operation["status"] == "failed"
    assert operation["original_failure"]["class"] == "TimeoutExpired"
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert setup.children[0]["exit"] is None
    assert "pipe_writers" not in setup.children[0]
    settled = setup.children[0]["settled"]
    assert isinstance(settled, dict)
    assert settled["exit"] == -15
