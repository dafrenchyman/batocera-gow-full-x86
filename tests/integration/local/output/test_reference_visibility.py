"""Refuse incomplete reference visibility without disclosing private operands."""

import errno
import json
import os
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import pytest

from batocera_gow.host.output.references import ReferenceScanner
from tests.integration.local.output.reference_fixtures import (
    deny_parent_maps,
    install_sudo,
    scanner,
    synthetic_proc,
)


@pytest.mark.parametrize(
    "failure", ["missing-proc", "missing-sys", "invalid-mount", "invalid-maps"]
)
def test_unknown_local_visibility_protects_all_without_private_details(
    tmp_path: Path, failure: str
) -> None:
    """Unreadable or malformed kernel inventories cannot mean unused."""
    candidates = [tmp_path / "output/a", tmp_path / "output/b"]
    proc, system = synthetic_proc(tmp_path)
    if failure == "missing-proc":
        proc = tmp_path / "missing-proc"
    elif failure == "missing-sys":
        system = tmp_path / "missing-sys"
    elif failure == "invalid-mount":
        (proc / "123/mountinfo").write_text("private raw data\n", encoding="utf-8")
    else:
        (proc / "123/maps").write_text("private raw data\n", encoding="utf-8")
    protected = scanner(tmp_path, proc, system, []).protected(candidates)
    assert set(protected) == set(candidates)
    assert all(reason.startswith("unknown use:") for reason in protected.values())
    assert all("private raw data" not in reason for reason in protected.values())


@pytest.mark.parametrize("failure", ["failed", "invalid", "hang"])
def test_docker_errors_and_timeout_defer_without_mutating_commands(
    tmp_path: Path, failure: str
) -> None:
    """Read-only Docker failure is bounded and never falls back to image actions."""
    candidate = tmp_path / "output/a"
    proc, system = synthetic_proc(tmp_path)
    log = tmp_path / "commands.jsonl"
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        timeout=0.5,
        REFERENCE_DOCKER_MODE=failure,
        REFERENCE_COMMAND_LOG=str(log),
    ).protected([candidate])
    assert set(protected) == {candidate}
    assert protected[candidate].startswith("unknown use:")
    assert "private diagnostic" not in protected[candidate]
    commands = [
        json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
    ]
    assert commands == [["container", "ls", "--all", "--quiet", "--no-trunc"]]


def test_permission_failure_uses_precise_same_interpreter_read_only_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only insufficient local visibility needs the noninteractive helper."""
    candidate = tmp_path / "output/held"
    candidate.mkdir(parents=True)
    proc, system = synthetic_proc(tmp_path, cwd=candidate)
    install_sudo(tmp_path)
    deny_parent_maps(monkeypatch, proc / "123/maps")
    log = tmp_path / "commands.jsonl"
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
        REFERENCE_COMMAND_LOG=str(log),
    ).protected([candidate])
    assert protected == {candidate: "process 123 cwd"}
    commands = [
        json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
    ]
    assert len(commands) == 2
    assert commands[1][:4] == ["sudo", "-n", sys.executable, "-I"]
    assert Path(commands[1][4]).name == "output_references.py"
    assert commands[1][5:] == ["--scan"]
    assert str(candidate) not in commands[1]


@pytest.mark.parametrize("mode", ["unavailable", "malformed", "incomplete", "hang"])
def test_failed_privileged_visibility_defers_every_candidate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Sudo refusal, invalid protocol and timeout all preserve uncertain output."""
    candidates = [tmp_path / "output/a", tmp_path / "output/b"]
    proc, system = synthetic_proc(tmp_path)
    install_sudo(tmp_path)
    deny_parent_maps(monkeypatch, proc / "123/maps")
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        timeout=0.5,
        PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
        REFERENCE_SUDO_MODE=mode,
    ).protected(candidates)
    assert set(protected) == set(candidates)
    assert all(reason.startswith("unknown use:") for reason in protected.values())
    assert all("fixture private denial" not in reason for reason in protected.values())


def test_complete_local_visibility_does_not_request_sudo(tmp_path: Path) -> None:
    """Ordinary unprivileged readable scans need no root grant."""
    proc, system = synthetic_proc(tmp_path)
    install_sudo(tmp_path)
    log = tmp_path / "commands.jsonl"
    candidate = tmp_path / "output/unused"
    assert (
        scanner(
            tmp_path,
            proc,
            system,
            [],
            PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
            REFERENCE_SUDO_MODE="unavailable",
            REFERENCE_COMMAND_LOG=str(log),
        ).protected([candidate])
        == {}
    )
    commands = [
        json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
    ]
    assert commands == [["container", "ls", "--all", "--quiet", "--no-trunc"]]


@pytest.mark.parametrize("timeout", [0.0, -1.0, float("inf"), float("nan"), 61.0])
def test_scan_timeout_cannot_disable_subprocess_bound(
    tmp_path: Path, timeout: float
) -> None:
    """A caller cannot accidentally turn visibility into an unbounded child."""
    with pytest.raises(ValueError, match="timeout"):
        ReferenceScanner(tmp_path, [], {}, timeout=timeout)


def test_foreign_hidepid_mount_does_not_restrict_host_inventory(
    tmp_path: Path,
) -> None:
    """Another proc mount's hidepid does not hide entries from selected proc."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    (proc / "123/mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        "2 1 0:9 / /foreign/proc rw - proc proc rw,hidepid=2\n",
        encoding="utf-8",
    )
    assert scanner(tmp_path, proc, system, []).protected([candidate]) == {}


def test_selected_proc_hidepid_still_defers_after_helper(
    tmp_path: Path,
) -> None:
    """An actually hidden inventory remains unknown even after UID escalation."""
    candidate = tmp_path / "output/unknown"
    proc, system = synthetic_proc(tmp_path)
    (proc / "scanner/mountinfo").write_text(
        "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        f"2 1 0:9 / {proc} rw - proc proc rw,hidepid=2\n",
        encoding="utf-8",
    )
    install_sudo(tmp_path)
    protected = scanner(
        tmp_path,
        proc,
        system,
        [],
        PATH=str(tmp_path) + os.pathsep + os.environ.get("PATH", ""),
    ).protected([candidate])
    assert protected == {
        candidate: "unknown use: privileged restricted process inventory"
    }


@pytest.mark.parametrize("state", ["Z", "X", "S"])
def test_released_mount_namespace_is_ignored_only_for_proven_dead_task(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    """EINVAL from dead nsproxy is harmless, but the same active-task error is not."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    process = proc / "124"
    shutil.copytree(proc / "123", process, symlinks=True)
    (process / "stat").write_text(
        f"124 (fixture with ) parentheses) {state} " + "0 " * 18 + "1\n",
        encoding="utf-8",
    )
    original = Path.read_text

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == process / "mountinfo":
            raise OSError(errno.EINVAL, "fixture private kernel failure")
        return original(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", read_text)
    protected = scanner(tmp_path, proc, system, []).protected([candidate])
    if state == "S":
        assert protected == {candidate: "unknown use: mount visibility (errno 22)"}
    else:
        assert protected == {}


def _fail_proc_io(
    *, process: Path, probe: Path, lifetime: str, faults: list[str]
) -> NoReturn:
    faults.append(str(probe))
    if lifetime == "gone":
        shutil.rmtree(process)
    elif lifetime == "replacement":
        # Keep the directory inode but change the kernel start epoch.
        (process / "stat").write_text(
            "123 (replacement) S " + "0 " * 18 + "2\n", encoding="ascii"
        )
    raise ProcessLookupError(errno.ESRCH, "private proc I/O failure", str(probe))


@pytest.mark.parametrize(
    "boundary", ["link", "maps", "cmdline", "fd", "task", "mountinfo"]
)
@pytest.mark.parametrize("lifetime", ["gone", "live", "replacement"])
def test_proc_io_esrch_requires_disappearance_not_a_reused_or_live_pid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
    lifetime: str,
) -> None:
    """Public scans use fresh proc identity rather than blanket ESRCH success."""
    candidate = tmp_path / "output/unused"
    proc, system = synthetic_proc(tmp_path)
    process = proc / "123"
    probe = (
        process
        / {
            "link": "cwd",
            "maps": "maps",
            "cmdline": "cmdline",
            "fd": "fd",
            "task": "task",
            "mountinfo": "mountinfo",
        }[boundary]
    )
    faults: list[str] = []

    original_link = Path.readlink
    original_text = Path.read_text
    original_bytes = Path.read_bytes
    original_iterdir = Path.iterdir

    def readlink(path: Path) -> Path:
        if boundary == "link" and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_link(path)

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if boundary in {"maps", "mountinfo"} and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_text(path, encoding=encoding, errors=errors)

    def read_bytes(path: Path) -> bytes:
        if boundary == "cmdline" and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_bytes(path)

    def iterdir(path: Path) -> Iterator[Path]:
        if boundary in {"fd", "task"} and path == probe and not faults:
            _fail_proc_io(
                process=process, probe=probe, lifetime=lifetime, faults=faults
            )
        return original_iterdir(path)

    monkeypatch.setattr(Path, "readlink", readlink)
    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    monkeypatch.setattr(Path, "iterdir", iterdir)
    protected = scanner(tmp_path, proc, system, []).protected([candidate])
    assert faults == [str(probe)]
    if lifetime == "gone":
        assert protected == {}
    else:
        assert set(protected) == {candidate}
        assert protected[candidate].startswith("unknown use:")
        assert "(errno 3)" in protected[candidate]
        assert str(probe) not in protected[candidate]
