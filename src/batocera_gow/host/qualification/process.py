"""Own qualification descendants in a dedicated Linux child subreaper.

Only this short-lived process enables subreaping. Its direct children, including
kernel-adopted orphans, cannot disappear or have their PIDs reused before waitpid.
No host-wide ancestry search or process-group membership establishes ownership.
"""

import base64
import ctypes
import errno
import json
import os
import select
import signal
import socket
import subprocess
import sys
import time
import zlib
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import IO

_PACKAGED_SOURCE: bytes | None = None


def process_start_ticks(pid: int) -> str | None:
    """Read a process incarnation without treating a reused numeric PID as its owner."""
    try:
        fields = (Path("/proc") / str(pid) / "stat").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return fields.rsplit(")", 1)[1].split()[19]


class ProcessBoundaryError(subprocess.SubprocessError):
    """An owned supervisor did not establish descendant settlement."""

    def __init__(self, facts: dict[str, object]) -> None:
        """Retain private recovery facts without granting numeric-PID authority."""
        super().__init__("Owned streaming process settlement is unresolved")
        self.facts: dict[str, object] = facts


class OwnedCommand:
    """Stream through the existing private subreaper without buffering payloads.

    Stdio belongs to the caller. Closing the private control write side requests
    descendant cleanup even after the target escaped its original process group.
    A successful target exit is separate from supervisor and descendant closure.
    """

    def __init__(  # noqa: PLR0913 - independent argv, stream, permission and deadline inputs.
        self,
        command: Sequence[str],
        *,
        input_pipe: bool,
        environment: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        sudo: str | None = None,
        capture_output: bool = True,
        stop_before: float | None = None,
    ) -> None:
        """Launch one trusted argv, optionally using an already authorized sudo.

        Sudo supervision uses fd 0 for private control, never target input.
        stop_before is the local monotonic deadline to begin owned cleanup.
        """
        if sudo is not None and input_pipe:
            message = "Sudo owned commands cannot consume a stream"
            raise ValueError(message)
        self.control: socket.socket
        self.process: subprocess.Popen[bytes]
        self.outcome: dict[str, object] | None = None
        control, inherited = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.control = control
        try:
            source = (
                _PACKAGED_SOURCE
                if _PACKAGED_SOURCE is not None
                else Path(__file__).read_bytes()
            )
            encoded = base64.b64encode(zlib.compress(source)).decode("ascii")
            loader = (
                "import base64,zlib;exec(compile(zlib.decompress(base64.b64decode("
                + repr(encoded)
                + ")), 'qualification/process.py', 'exec'))"
            )
            pass_fds: tuple[int, ...]
            if sudo is not None:
                # sudo closes extra descriptors. Its noninteractive stdin must
                # preserve this socket, or the supervisor refuses before exec.
                control.send(b"\x01")
                stdin = inherited.fileno()
                prefix = [sudo, "-n", str(Path(sys.executable).resolve()), "-S"]
                control_fd = 0
                pass_fds = ()
            else:
                stdin = subprocess.PIPE if input_pipe else subprocess.DEVNULL
                prefix = [sys.executable]
                control_fd = inherited.fileno()
                pass_fds = (control_fd,)
            self.process = subprocess.Popen(  # noqa: S603 - maintained supervisor wraps the caller's trusted argv without a shell.
                [
                    *prefix,
                    "-I",
                    "-B",
                    "-c",
                    loader,
                    str(control_fd),
                    "" if stop_before is None else str(stop_before),
                    *command,
                ],
                stdin=stdin,
                stdout=subprocess.PIPE if capture_output else subprocess.DEVNULL,
                stderr=subprocess.PIPE if capture_output else subprocess.DEVNULL,
                pass_fds=pass_fds,
                start_new_session=True,
                env=environment,
                cwd=cwd,
                umask=0o022,
            )
        except BaseException:
            control.close()
            raise
        finally:
            inherited.close()

    @property
    def stdin(self) -> IO[bytes] | None:
        """Borrow the sole input writer, if this command consumes a stream."""
        return self.process.stdin

    @property
    def stdout(self) -> IO[bytes] | None:
        """Borrow the sole output reader, retained through descendant cleanup."""
        return self.process.stdout

    @property
    def stderr(self) -> IO[bytes] | None:
        """Borrow the sole error reader, independent of target wait status."""
        return self.process.stderr

    def _outcome(self) -> dict[str, object]:
        if self.outcome is None:
            if not select.select([self.control], [], [], 0)[0]:
                raise ProcessBoundaryError({"supervisor_pid": self.process.pid})
            try:
                value = json.loads(self.control.recv(65536))
            except ValueError as error:
                raise ProcessBoundaryError(
                    {"supervisor_pid": self.process.pid}
                ) from error
            if not isinstance(value, dict) or set(value) != {
                "cleanup_complete",
                "returncode",
                "errno",
            }:
                raise ProcessBoundaryError({"supervisor_pid": self.process.pid})
            self.outcome = {str(key): item for key, item in value.items()}
        return self.outcome

    def poll(self) -> int | None:
        """Return actual target exit only after its supervisor exits and settles."""
        if self.process.poll() is None:
            return None
        outcome = self._outcome()
        if self.process.returncode != 0 or outcome.get("cleanup_complete") is not True:
            raise ProcessBoundaryError({"supervisor_pid": self.process.pid, **outcome})
        error = outcome.get("errno")
        if type(error) is int:
            raise OSError(error, "Owned streaming command could not start")
        result = outcome.get("returncode")
        if type(result) is not int:
            raise ProcessBoundaryError({"supervisor_pid": self.process.pid, **outcome})
        return result

    def wait(self, timeout: float) -> int:
        """Wait for supervisor closure and return its independently reported exit."""
        self.process.wait(timeout=timeout)
        result = self.poll()
        if result is None:
            raise ProcessBoundaryError({"supervisor_pid": self.process.pid})
        return result

    def request_cleanup(self) -> None:
        """Withdraw only this command's private control capability."""
        with suppress(OSError):
            self.control.shutdown(socket.SHUT_WR)

    def settle(self, timeout: float = 5) -> dict[str, object]:
        """Request bounded cleanup without killing or orphaning the supervisor."""
        self.request_cleanup()
        result: dict[str, object]
        try:
            self.process.wait(timeout=timeout)
            result = dict(self._outcome())
            result["supervisor_exit"] = self.process.returncode
            if self.process.returncode != 0:
                result["cleanup_complete"] = False
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            result = {"cleanup_complete": False, "failure": type(error).__name__}
        if result.get("cleanup_complete") is not True:
            result["supervisor_pid"] = self.process.pid
        for stream in (self.stdin, self.stdout, self.stderr):
            if stream is not None:
                stream.close()
        self.control.close()
        return result


@dataclass
class _Child:
    """Retain the target's wait status while reaping adopted descendants."""

    pid: int
    returncode: int | None = None
    observation_failed: bool = False


def _adopt_descendants() -> None:
    """Enable Linux orphan adoption before any target can fork or exit."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), "Owned descendant boundary unavailable")


def _reap(child: _Child) -> bool:
    """Reap only this isolated supervisor's children; ECHILD proves absence."""
    while True:
        try:
            pid, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return True
        except OSError:
            child.observation_failed = True
            return False
        if pid == 0:
            return False
        if pid == child.pid:
            child.returncode = os.waitstatus_to_exitcode(status)


def _signal_children(number: int) -> bool:
    """Signal unreaped direct children; adoption closes fast intermediate exits.

    No wait occurs between reading and signaling. A dead child remains a zombie,
    so a numeric PID here cannot be recycled into an unrelated process.
    """
    complete = True
    try:
        children = Path(f"/proc/self/task/{os.getpid()}/children").read_text(
            encoding="ascii"
        )
        for text in children.split():
            try:
                os.kill(int(text), number)
            except ProcessLookupError:
                pass
            except OSError:
                complete = False
    except (OSError, ValueError):
        return False
    return complete


def _cleanup(child: _Child) -> bool:
    """Escalate only owned children and require the kernel's no-child result."""
    complete = True
    for number in (signal.SIGTERM, signal.SIGKILL):
        deadline = time.monotonic() + 2
        while True:
            if _reap(child):
                return complete and not child.observation_failed
            complete = _signal_children(number) and complete
            if time.monotonic() >= deadline:
                break
            time.sleep(0.02)
    return _reap(child) and complete and not child.observation_failed


def _await_target(
    control: socket.socket, child: _Child, stop_before: float | None
) -> None:
    """Stop waiting on exit, caller withdrawal, or the local cutoff."""
    while child.returncode is None and not _reap(child):
        interval = 0.02
        if stop_before is not None:
            interval = min(interval, stop_before - time.monotonic())
            if interval <= 0:
                return
        if select.select([control], [], [], interval)[0] and not control.recv(1):
            return


def _supervise(
    control: socket.socket, command: list[str], stop_before: float | None
) -> None:
    """Execute trusted argv, preserving stdio while retaining orphan ownership."""
    child: _Child | None = None
    error: int | None = None
    complete = True
    try:
        # SIG_IGN survives exec and auto-reaps children, invalidating PID ownership.
        # Reset it only in this dedicated supervisor before it creates children.
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
        _adopt_descendants()
        control.set_inheritable(False)
        if stop_before is not None and time.monotonic() >= stop_before:
            error = errno.ETIMEDOUT
            return
        if select.select([control], [], [], 0)[0]:
            error = errno.ECANCELED
            return
        child = _Child(
            os.posix_spawnp(
                command[0],
                command,
                os.environ,
                setsid=True,
                setsigdef=(signal.SIGPIPE, signal.SIGXFSZ),
            )
        )
        # Only the target and its descendants own the transferred stream ends.
        # Retaining a supervisor duplicate would hide target EOF until exit.
        for descriptor in (0, 1, 2):
            os.close(descriptor)
        _await_target(control=control, child=child, stop_before=stop_before)
    except OSError as failure:
        error = failure.errno
    finally:
        if child is not None:
            complete = _cleanup(child)
        outcome = {
            "cleanup_complete": complete,
            "returncode": child.returncode if child is not None else None,
            "errno": error,
        }
        with suppress(OSError):
            control.send(json.dumps(outcome).encode())
        # If signaling or observation failed, do not orphan known descendants by
        # exiting. The caller reports this supervisor's PID for deliberate recovery.
        if child is not None:
            while not _reap(child):
                time.sleep(0.1)


def main() -> None:
    """Use a private inherited status/control socket, never target stdout/stderr."""
    descriptor = int(sys.argv[1])
    stop_before = float(sys.argv[2]) if sys.argv[2] else None
    with socket.socket(fileno=os.dup(0) if descriptor == 0 else descriptor) as control:
        if descriptor == 0:
            if not select.select([control], [], [], 0)[0] or control.recv(1) != b"\x01":
                return
            with Path(os.devnull).open("rb") as empty:
                os.dup2(empty.fileno(), 0)
        _supervise(control=control, command=sys.argv[3:], stop_before=stop_before)


if __name__ == "__main__":
    main()
