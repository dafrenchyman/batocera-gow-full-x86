"""Real bounded child output for installed-system evidence regression tests."""

import ctypes
import json
import os
import signal
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.input_transport import process_stat
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.selection import LEGACY_SELECTION
from batocera_gow.runtime.system_support import ProbeEvidence, SystemSetup, failure


def cancel_owner(directory: Path) -> int:
    """Observe real root cancellation without claiming installed-image acceptance."""
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(LEGACY_SELECTION, evidence)
    setup.environment = dict(os.environ)
    setup.supervisor.install_signals()
    report: dict[str, object] = {"fixture_only": True, "status": "failed"}
    try:
        evidence.run(
            "cancel-command",
            lambda: setup.command(
                [sys.executable, __file__, "signal-parent"], timeout=2
            ),
        )
        (directory / "post-action").write_bytes(b"must not run")
        report["status"] = "passed"
    except InterruptedError as error:
        report["original_failure"] = failure(error)
    finally:
        setup.supervisor.close()
        report["children"] = setup.children
        report["signal"] = setup.supervisor.signal_number
        evidence.close()
        publish_json(directory / "fixture-result.json", report)
    return 128 + (setup.supervisor.signal_number or 0)


def pipe_owner(directory: Path, mode: str, scope: str) -> int:
    """Keep a real inherited writer alive until the command's owned cleanup."""
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(LEGACY_SELECTION, evidence)
    setup.environment = dict(os.environ)
    proc_view = directory / "proc"
    proc_view.mkdir()
    (proc_view / str(os.getpid())).symlink_to(Path("/proc") / str(os.getpid()))
    # Substitute only the admission of the private proc view, not its kernel
    # descriptor data. The local test need not create a PID namespace.
    admission = (
        nullcontext()
        if scope == "outside"
        else patch(
            "batocera_gow.runtime.system_support._device_free_proc",
            return_value=proc_view if scope != "missing" else directory / "missing",
        )
    )
    with admission:
        try:
            evidence.run(
                "inherited-writer",
                lambda: setup.command(
                    [sys.executable, __file__, mode, str(directory), scope],
                    timeout=2,
                ),
            )
        except RuntimeError:
            return 1
        finally:
            setup.supervisor.close()
            evidence.close()
    return 0


def hold_pipe(directory: Path, channel: str, scope: str) -> int:
    """Keep one original writer and one unrelated writer in the same process."""
    held = 1 if channel == "hold-stdout" else 2
    reader, writer = os.pipe()
    if os.fork() == 0:
        os.close(reader)
        os.close(3 - held)
        other_reader, other_writer = os.pipe()
        if scope == "denied":
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE
                message = "Cannot make fixture nondumpable"
                raise OSError(ctypes.get_errno(), message)
        pid = os.getpid()
        _, start = process_stat(pid)
        (directory / "proc" / str(pid)).symlink_to(Path("/proc") / str(pid))
        receipt = {
            "pid": pid,
            "uid": os.geteuid(),
            "gid": os.getegid(),
            "start": start,
            "fd": held,
            "inode": os.fstat(held).st_ino,
            "unrelated_fd": other_writer,
        }
        (directory / "inherited-writer.json").write_text(
            json.dumps(receipt), encoding="ascii"
        )
        os.write(writer, b"ready")
        os.close(writer)
        signal.pause()
        os.close(other_writer)
        os.close(other_reader)
        os._exit(0)
    os.close(writer)
    os.read(reader, 5)
    os.close(reader)
    return 23


def natural_wait_owner(directory: Path, mode: str) -> int:
    """Drive the real command boundary with an independently executing waiter."""
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(LEGACY_SELECTION, evidence)
    setup.environment = dict(os.environ)
    try:
        result = evidence.run(
            "natural-writer",
            lambda: setup.command(
                argv=[
                    sys.executable,
                    __file__,
                    "natural-leader",
                    str(directory),
                    mode,
                ],
                timeout=2,
                natural_wait_argv=(
                    sys.executable,
                    __file__,
                    "natural-waiter",
                    str(directory),
                    mode,
                ),
            ),
        )
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return 1
    finally:
        setup.supervisor.close()
        evidence.close()
    return result.returncode


def natural_wait_fixture(directory: Path, action: str, mode: str) -> int:
    """Keep the actual inherited stderr open until the waiter lets it finish."""
    release = directory / "release-writer"
    closed = directory / "writer-closed"
    if action == "natural-leader":
        os.write(2, b"registry leader stderr\n")
        if mode == "already-closed" or os.fork() != 0:
            return 0
        os.close(1)
        deadline = time.monotonic() + 5
        while not release.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        if release.exists():
            os.write(2, b"late inherited stderr\x00\xfd\n")
            os.close(2)
            closed.touch()
        os._exit(0)

    os.write(1, b"independent waiter stdout\n")
    os.write(2, b"independent waiter stderr\n")
    if mode == "waiter-timeout":
        time.sleep(5)
        return 1
    if mode == "still-open":
        return 0
    release.touch()
    deadline = time.monotonic() + 5
    while not closed.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not closed.exists():
        return 1
    return 41 if mode == "waiter-refused" else 0


def _command_child() -> int:
    """Emit binary original output and run the requested child mode."""
    os.write(1, b"child stdout\x00\xff\n")
    os.write(2, b"original child stderr\x00\xfe\n")
    if sys.argv[1] in ("hold-stdout", "hold-stderr"):
        return hold_pipe(Path(sys.argv[2]), sys.argv[1], sys.argv[3])
    if sys.argv[1] == "signal-parent":
        os.kill(os.getppid(), signal.SIGTERM)
        time.sleep(10)
        return 0
    if sys.argv[1] == "hang":
        time.sleep(10)
        return 0
    return int(sys.argv[1])


def main() -> int:
    """Dispatch fixture modes that bypass the ordinary child output."""
    if sys.argv[1] == "cancel-owner":
        return cancel_owner(Path(sys.argv[2]))
    if sys.argv[1] == "pipe-owner":
        return pipe_owner(Path(sys.argv[2]), sys.argv[3], sys.argv[4])
    if sys.argv[1] == "natural-owner":
        return natural_wait_owner(Path(sys.argv[2]), sys.argv[3])
    if sys.argv[1] in ("natural-leader", "natural-waiter"):
        return natural_wait_fixture(Path(sys.argv[2]), sys.argv[1], sys.argv[3])
    return _command_child()


if __name__ == "__main__":
    raise SystemExit(main())
