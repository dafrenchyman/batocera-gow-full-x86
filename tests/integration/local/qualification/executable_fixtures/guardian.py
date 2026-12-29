"""Run the public process owner under an independent subreaper with rescue."""

import ctypes
import json
import os
import signal
import subprocess
import sys
import threading
import time
from contextlib import suppress
from pathlib import Path
from types import FrameType

from batocera_gow.host.qualification.commands import SystemProcesses


def children() -> list[int]:
    """Read the guardian's direct children, including reparented descendants."""
    path = Path(f"/proc/self/task/{os.getpid()}/children")
    return [int(pid) for pid in path.read_text(encoding="utf-8").split()]


def interrupt(_number: int, _frame: FrameType | None) -> None:
    """Interrupt the owner without exposing its private exception detail."""
    message = "private interruption detail"
    raise KeyboardInterrupt(message)


def deadline(_number: int, _frame: FrameType | None) -> None:
    """Bound the guardian even if a regressed owner hangs."""
    message = "guardian deadline"
    raise TimeoutError(message)


def send_interruption(marker: Path) -> None:
    """Wait for the detached descendant before interrupting its owner."""
    limit = time.monotonic() + 5
    while not marker.exists() and time.monotonic() < limit:
        time.sleep(0.01)
    if marker.exists():
        os.kill(os.getpid(), signal.SIGUSR1)


def absent(pid: int) -> bool:
    """Distinguish an absent process from a live or unreaped process."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def rescue(trigger: threading.Thread) -> list[int]:
    """Kill and reap only the guardian's children, regardless of owner outcome."""
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    if trigger.is_alive():
        trigger.join(timeout=5)
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    limit = time.monotonic() + 3
    while time.monotonic() < limit:
        for child in children():
            with suppress(ProcessLookupError):
                os.kill(child, signal.SIGKILL)
        try:
            pid, _status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            break
        if not pid:
            time.sleep(0.01)
    remaining = children()
    signal.alarm(0)
    return remaining


def main() -> None:
    """Observe cleanup under normal exit, timeout and asynchronous interruption."""
    target, marker_name, completion, child_signal, idle = sys.argv[1:]
    marker = Path(marker_name)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        message = "guardian subreaper unavailable"
        raise OSError(ctypes.get_errno(), message)
    signal.signal(signal.SIGALRM, deadline)
    signal.signal(signal.SIGUSR1, interrupt)
    signal.alarm(12)
    guard = os.fork()
    if guard == 0:
        os.setsid()
        os.execl(sys.executable, sys.executable, idle)  # noqa: S606 - maintained fixture.
    trigger = threading.Thread(target=send_interruption, args=(marker,))
    observed: dict[str, object] = {}
    try:
        if child_signal == "ignored":
            signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        if completion == "interruption":
            trigger.start()
        try:
            result = SystemProcesses().run(
                [sys.executable, target, marker_name, completion],
                cwd=Path(target).parent,
                environment=os.environ,
                timeout=0.5 if completion == "timeout" else 8,
                data="go\n",
            )
            observed["outcome"] = "returned-" + str(result.returncode)
        except subprocess.TimeoutExpired:
            observed["outcome"] = "timeout"
        except KeyboardInterrupt:
            observed["outcome"] = "interruption"
        pids = json.loads(marker.read_text(encoding="utf-8"))
        observed["owned_processes_absent"] = all(absent(pid) for pid in pids)
        observed["unrelated_guard_survived"] = not absent(guard)
    finally:
        observed["guardian_children_remaining"] = rescue(trigger)
    print(json.dumps(observed))  # noqa: T201 - machine-readable parent protocol.


if __name__ == "__main__":
    main()
