"""Exercise real metadata races under stock Python without pytest or native input."""

import base64
import json
import os
import select
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.emulators.legacy import reader as legacy_reader
from batocera_gow.runtime.diagnostics.emulators.xenia import (
    bootstrap as xenia_bootstrap,
)
from batocera_gow.runtime.input.process_pins import process_stat


def reader_edges(directory: Path) -> None:
    """Refuse path-only and reused descriptors using actual proc descriptor flags."""
    helper = directory / "helper"
    helper.write_bytes(b"private helper")
    other = directory / "other"
    other.write_bytes(b"private unrelated")
    pidfd = os.pidfd_open(os.getpid())
    descriptor = os.open(helper, os.O_PATH)
    unrelated = os.open(other, os.O_RDONLY)
    try:
        start = process_stat(os.getpid())[1]
        observed = legacy_reader.observe_legacy_daemon_reader(
            os.getpid(), start, pidfd, helper
        )
        assert observed["status"] == "complete"
        assert observed["matching_access_modes"] == ["path-only"]
        assert observed["readable_helper_descriptor"] is False
        os.close(descriptor)
        descriptor = os.open(helper, os.O_RDONLY)
        changed = False

        def reuse(path: str) -> Path:
            nonlocal changed
            if path == f"/proc/{os.getpid()}/fdinfo/{descriptor}":
                os.dup2(unrelated, descriptor)
                changed = True
            return Path(path)

        with patch.object(legacy_reader, "Path", reuse):
            observed = legacy_reader.observe_legacy_daemon_reader(
                os.getpid(), start, pidfd, helper
            )
        assert changed
        assert os.fstat(descriptor).st_ino == other.stat().st_ino
        assert observed["status"] == "partial"
        assert observed["readable_helper_descriptor"] is None
    finally:
        for value in (descriptor, unrelated, pidfd):
            os.close(value)


def log_edges(directory: Path, *, churn: bool) -> None:
    """Keep bounded private bytes after unlink or admitted descendant exit."""
    log = directory / "system/wine-bottles/xbox360/xenia-canary/xenia.log"
    log.parent.mkdir(mode=0o700, parents=True)
    payload = b"private actual failure bytes\n"
    log.write_bytes(payload)
    launcher = subprocess.Popen(  # noqa: S603 - Fixed owned process fixture.
        [
            sys.executable,
            "-S",
            str(Path(__file__).with_name("bootstrap_process.py")),
            "normal",
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        assert launcher.stdout is not None
        child = int(launcher.stdout.readline())
        start = process_stat(launcher.pid)[1]
        original_read = os.pread
        original_readlink = Path.readlink
        child_stdin = Path(f"/proc/{child}/fd/0")
        child_pidfd = os.pidfd_open(child)

        def unlink(descriptor: int, count: int, offset: int) -> bytes:
            value = original_read(descriptor, count, offset)
            log.unlink()
            return value

        def disappear(path: Path) -> Path:
            if path == child_stdin:
                os.kill(child, signal.SIGTERM)
                assert select.select([child_pidfd], [], [], 2)[0]
            return original_readlink(path)

        try:
            with (
                patch.object(
                    Path, "readlink", disappear if churn else original_readlink
                ),
                patch.object(os, "pread", original_read if churn else unlink),
            ):
                result = xenia_bootstrap.snapshot(
                    launcher=(launcher.pid, start),
                    owner_pid=os.getpid(),
                    directory=directory,
                    userdata=directory,
                )
            summary = result["xenia_log"]
            assert isinstance(summary, dict)
            assert summary["status"] == ("observed" if churn else "changed")
            if churn:
                assert result["tree_status"] == "partial"
            else:
                assert summary["named_status"] == "missing"
            artifact = directory / "xenia-failure-log-private.json"
            retained = json.loads(artifact.read_bytes())
            assert (
                base64.b64decode(retained["segments"][0]["content_base64"]) == payload
            )
            assert artifact.stat().st_mode & 0o777 == 0o600
            assert "private actual" not in json.dumps(result)
            assert "content_base64" not in json.dumps(result)
            assert launcher.poll() is None
        finally:
            os.close(child_pidfd)
    finally:
        if launcher.stdin is not None:
            launcher.stdin.close()
        assert launcher.wait(timeout=5) == 0
        if launcher.stdout is not None:
            launcher.stdout.close()


def main() -> None:
    """Run only real descriptor/process/file controls in the bounded container."""
    cgroup = Path("/sys/fs/cgroup")
    assert (cgroup / "memory.max").read_text().strip() == "4294967296"
    assert (cgroup / "memory.swap.max").read_text().strip() == "0"
    quota, period = (cgroup / "cpu.max").read_text().split()
    assert int(quota) == int(period) * 2
    assert (cgroup / "pids.max").read_text().strip() == "512"
    os.setgroups([])
    os.setgid(1000)
    os.setuid(1000)
    with tempfile.TemporaryDirectory() as name:
        directory = Path(name)
        reader_edges(directory)
        for churn in (False, True):
            case = directory / str(churn)
            case.mkdir(mode=0o700)
            log_edges(case, churn=churn)
    sys.stdout.write(
        json.dumps(
            {
                "python": sys.version,
                "uid": os.getuid(),
                "controls": ["path-only", "fd-reuse", "unlink", "descendant-churn"],
                "kernel_caps_verified": True,
                "native_acceptance": False,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
