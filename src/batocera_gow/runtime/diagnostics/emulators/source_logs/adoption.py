"""Own the sole waitid loop, subtree adoption and teardown distinction."""

import ctypes
import os
import select
import signal
import socket
import time
from contextlib import suppress
from pathlib import Path

from batocera_gow.runtime.input.process_pins import LIBC, process_stat

from .protocol import (
    CLEANUP_TIMEOUT,
    MAX_EXIT_CHILDREN,
    report,
    report_exit_diagnostics,
)

_WAIT_ALL = 0x40000000  # Linux __WALL also covers clone children.
_WAIT_NONBLOCKING = os.WEXITED | os.WNOHANG | _WAIT_ALL
_MAX_PROC_STAT = 4096
_TERM_GRACE = 2
_MAX_CHILD_LOCATORS = 64


def _exit_children() -> tuple[str, list[list[int]]]:
    """Sample bounded direct-child locators, never a complete live inventory."""
    owner = os.getpid()
    try:
        with Path(f"/proc/self/task/{owner}/children").open("rb", buffering=0) as fd:
            data = fd.read(_MAX_CHILD_LOCATORS + 1)
        locators = data.split()
        if len(data) > _MAX_CHILD_LOCATORS or len(locators) > MAX_EXIT_CHILDREN:
            return "limited", []
        pids = [int(locator) for locator in locators]
    except (OSError, ValueError):
        return "unavailable", []
    observed = []
    unavailable = False
    for pid in pids:
        try:
            before = process_stat(pid)
            if before[0] != owner:
                continue
            executable = Path(f"/proc/{pid}/exe").stat()
            seen_ns = time.monotonic_ns()
            if process_stat(pid) == before:
                observed.append(
                    [pid, before[1], executable.st_dev, executable.st_ino, seen_ns]
                )
        except (FileNotFoundError, ProcessLookupError):
            continue
        except (OSError, ValueError, IndexError):
            unavailable = True
    if not observed:
        return ("unavailable" if unavailable else "raced"), []
    return ("sampled" if len(observed) == len(pids) else "partial"), observed


def _waitable_identity(pid: int) -> tuple[int | None, list[int] | None]:
    # The sole waiter still owns this zombie. Its PID cannot be recycled
    # before the consuming wait, but Linux normally no longer exposes its exe.
    process = Path(f"/proc/{pid}")
    try:
        with (process / "stat").open("rb", buffering=0) as stat:
            fields = stat.read(_MAX_PROC_STAT).rsplit(b")", 1)[1].split()
        if int(fields[1]) != os.getpid():
            return None, None
        start = int(fields[19])
    except (OSError, ValueError, IndexError):
        return None, None
    executable = None
    with suppress(OSError):
        info = (process / "exe").stat()
        if info.st_ino > 0:
            executable = [info.st_dev, info.st_ino]
    return start, executable


def _signal_owned_children(number: int) -> None:
    # Teardown only. This thread is the only waiter; even if a sampled direct
    # child dies before kill, its unreaped PID cannot be recycled. Any child
    # missed during adoption is handled in the next pass, or cleanup fails.
    try:
        children = Path(f"/proc/self/task/{os.getpid()}/children").read_text(
            encoding="ascii"
        )
    except OSError:
        return  # Retain ownership; failed acquisition cannot establish cleanup.
    for child in children.split():
        with suppress(OSError):
            os.kill(int(child), number)


class _AdoptedExitEvidence:
    """Track bounded live samples and nonzero descendant reaps independently."""

    def __init__(self, channel: socket.socket) -> None:
        self.channel = channel
        self.sampled: dict[int, int] | None = None
        self.reaped: list[list[object]] = []
        self.abnormal_reaps: list[list[object]] = []
        self.abnormal_reaps_limited = False
        self._peek = True

    def wait(
        self, launcher: int | None
    ) -> tuple[os.waitid_result, tuple[int | None, list[int] | None]] | None:
        if self._peek and len(self.abnormal_reaps) < MAX_EXIT_CHILDREN:
            ended = os.waitid(os.P_ALL, 0, _WAIT_NONBLOCKING | os.WNOWAIT)
            if ended is None:
                return None
            identity = (
                _waitable_identity(ended.si_pid)
                if ended.si_pid != launcher and ended.si_status != 0
                else (None, None)
            )
            # Consume the exact child left ready for this sole waiter. If the
            # targeted wait fails, abandon sampling, not ownership or the deadline.
            with suppress(OSError):
                consumed = os.waitid(os.P_PID, ended.si_pid, _WAIT_NONBLOCKING)
                if consumed is not None:
                    return consumed, identity if consumed == ended else (None, None)
            self._peek = False
        # Only P_ALL can raise the ECHILD that proves the launch tree is empty.
        ended = os.waitid(os.P_ALL, 0, _WAIT_NONBLOCKING)
        return None if ended is None else (ended, (None, None))

    def sample(self, wait_ns: int, *, cleanup: bool) -> None:
        if not cleanup:
            coverage, children = _exit_children()
            self.sampled = {row[0]: row[1] for row in children}
            report_exit_diagnostics(
                self.channel, ["adopted-at-exit", wait_ns, coverage, children]
            )

    def reap(self, pid: int, code: int, *, cleanup: bool) -> None:
        # This thread is the sole waiter. A sampled, unreaped direct child
        # cannot have its PID recycled before the matching wait result.
        start = None if self.sampled is None else self.sampled.pop(pid, None)
        if start is not None:
            self.reaped.append([pid, start, time.monotonic_ns(), code, cleanup])

    def abnormal(
        self,
        *,
        pid: int,
        code: int,
        identity: tuple[int | None, list[int] | None],
        phase: str,
    ) -> None:
        if len(self.abnormal_reaps) == MAX_EXIT_CHILDREN:
            self.abnormal_reaps_limited = True
        else:
            self.abnormal_reaps.append(
                [pid, *identity, code, phase, time.monotonic_ns()]
            )

    def report_abnormal(self) -> None:
        if self.abnormal_reaps:
            report_exit_diagnostics(
                self.channel,
                ["abnormal-reaps", self.abnormal_reaps_limited, self.abnormal_reaps],
            )

    def complete(self) -> None:
        if self.sampled is not None:
            report_exit_diagnostics(self.channel, ["adopted-reaped", self.reaped])


def wait_owned(channel: socket.socket, pid: int, *, force: bool = False) -> int:
    """Only waitid's ECHILD proves absence; None can conceal a live orphan."""
    launcher_status: int | None = None
    reported = False
    natural = not force
    forced_at = time.monotonic() if force else None
    evidence = _AdoptedExitEvidence(channel)
    while True:
        if forced_at is None and select.select([channel], [], [], 0)[0]:
            with suppress(ConnectionResetError):
                channel.recv(1)
            forced_at = time.monotonic()
            natural = False
        try:
            result = evidence.wait(pid if launcher_status is None else None)
        except ChildProcessError:
            if launcher_status is None:
                raise
            # Queue the bounded supplement before the terminal packet, so the
            # probe can collect both at first completion without waiting again.
            evidence.report_abnormal()
            report(channel, ["complete", launcher_status, natural])
            evidence.complete()
            return launcher_status
        if result is not None:
            ended, identity = result
            code = (
                ended.si_status if ended.si_code == os.CLD_EXITED else -ended.si_status
            )
            if ended.si_pid == pid and launcher_status is None:
                launcher_status = code
            elif code != 0:
                natural = False
                evidence.abnormal(
                    pid=ended.si_pid,
                    code=code,
                    identity=identity,
                    phase=(
                        "cleanup"
                        if forced_at is not None
                        else "after-exit-report"
                        if reported
                        else "before-exit-report"
                    ),
                )
            evidence.reap(pid=ended.si_pid, code=code, cleanup=forced_at is not None)
            continue
        if launcher_status is not None and not reported:
            wait_ns = time.monotonic_ns()
            report(channel, ["exit", launcher_status])
            reported = True
            evidence.sample(wait_ns, cleanup=forced_at is not None)
        if forced_at is None:
            select.select([channel], [], [], 0.01)
        else:
            _force_owned_since(forced_at)


def _force_owned_since(started: float) -> None:
    elapsed = time.monotonic() - started
    _signal_owned_children(signal.SIGKILL if elapsed >= _TERM_GRACE else signal.SIGTERM)
    # After the observer's deadline, keep adoption ownership without busy looping.
    time.sleep(0.02 if elapsed < CLEANUP_TIMEOUT else 0.1)


def become_subreaper() -> None:
    """Adopt launcher descendants before creating stock, or raise OSError."""
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    if LIBC.prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), "Owned stock adoption unavailable")
