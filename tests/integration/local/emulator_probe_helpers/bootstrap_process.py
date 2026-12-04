"""Keep an owned installer-shaped tree available until its test closes stdin."""

import ctypes
import os
import signal
import subprocess
import sys


def _replace_command(_signum: int, _frame: object) -> None:
    """Exec a different ordered argv while keeping PID/start/executable stable."""
    os.execv(  # noqa: S606 - Re-exec this maintained inert fixture with fixed argv.
        sys.executable,
        [
            sys.executable,
            "-S",
            __file__,
            "child",
            "vc_redist.x86.exe",
            "private-replaced-argv",
        ],
    )


def _child() -> None:
    """Keep stdin private and wait for the owning launcher's original control."""
    control = os.dup(sys.stdin.fileno())
    if sys.argv[1] == "child-exec":
        signal.signal(signal.SIGUSR1, _replace_command)
    if sys.argv[1] == "child-permission":
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(4, 0, 0, 0, 0):
            raise OSError(ctypes.get_errno(), "fixture dumpability change failed")
    if sys.argv[1] == "child-file":
        descriptor = os.open(sys.argv[3], os.O_RDONLY)
        os.dup2(descriptor, 0)
        os.close(descriptor)
    try:
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        os.read(control, 1)
    finally:
        os.close(control)


def _wait_for_owner(child: subprocess.Popen[bytes]) -> None:
    """Acknowledge a test-requested exec only after the replacement is ready."""
    if sys.stdin.buffer.read(1) == b"x":
        os.kill(child.pid, signal.SIGUSR1)
        if child.stdout is None or child.stdout.readline() != b"ready\n":
            msg = "Replacement child failed before readiness"
            raise RuntimeError(msg)
        sys.stdout.write("changed\n")
        sys.stdout.flush()
        sys.stdin.buffer.read(1)


def main() -> None:
    """Publish explicit readiness without giving diagnostics any pipe authority."""
    if sys.argv[1].startswith("child"):
        _child()
        return
    if sys.argv[1] == "permission":
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(4, 0, 0, 0, 0):
            raise OSError(ctypes.get_errno(), "fixture dumpability change failed")
    children: list[subprocess.Popen[bytes]] = []
    try:
        for _ in range(2 if sys.argv[1] == "multiple" else 1):
            command = [
                sys.executable,
                "-S",
                __file__,
                "child-permission"
                if sys.argv[1] == "leaf-permission"
                else "child-file"
                if sys.argv[1] == "cache-stdin"
                else "child-exec"
                if sys.argv[1] == "leaf-exec"
                else "child",
                "vc_redist.x86.exe",
                sys.argv[-1] if sys.argv[1] == "cache-stdin" else "private-child-title",
            ]
            if sys.argv[1] == "leaf-overflow":
                command.append("private-" + "x" * 5000)
            child = subprocess.Popen(  # noqa: S603 - Fixed inert maintained fixture.
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
            )
            children.append(child)
            if child.stdout is None or child.stdout.readline() != b"ready\n":
                msg = "Fixture child failed before readiness"
                raise RuntimeError(msg)
        sys.stdout.write(str(children[0].pid) + "\n")
        sys.stdout.flush()
        _wait_for_owner(children[0])
    finally:
        for child in children:
            if child.stdin is not None:
                child.stdin.close()
            child.wait(timeout=3)
            if child.stdout is not None:
                child.stdout.close()


if __name__ == "__main__":
    main()
