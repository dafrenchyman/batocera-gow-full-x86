"""Create broker children and require capability-free application confinement."""

import ctypes
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from .process_pins import LIBC, OwnedProcess

UID_LIMIT = 4294967295


class ProcessFactory(Protocol):
    """Configured process creation used for broker-owned children."""

    def __call__(
        self,
        command: list[str],
        *,
        pass_fds: tuple[int, ...] = (),
        preexec_fn: Callable[[], None] | None = None,
    ) -> subprocess.Popen[bytes]:
        """Start a child whose process lifetime transfers to the broker."""
        ...


def start_process(
    command: list[str],
    *,
    pass_fds: tuple[int, ...] = (),
    preexec_fn: Callable[[], None] | None = None,
) -> subprocess.Popen[bytes]:
    """Start an argv-only broker child with configured descriptor/privilege policy."""
    # The broker constructs fixed executables and passes arguments without a shell.
    return subprocess.Popen(  # noqa: S603 - argv is validated at broker admission.
        command,
        pass_fds=pass_fds,
        preexec_fn=preexec_fn,  # noqa: PLW1509 - single-threaded PID-one broker must set PR_SET_NO_NEW_PRIVS before exec.
    )


def no_new_privileges() -> None:
    """Prevent a child from gaining privileges through a later executable."""
    if LIBC.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "cannot confine child privilege gains")


def verify_application(process: OwnedProcess, uid: int, gid: int) -> None:
    """Require a live capability-free creator using only the application identity."""
    status = dict(
        line.split(":", 1)
        for line in Path(f"/proc/{process.pid}/status")
        .read_text(encoding="utf-8")
        .splitlines()
        if ":" in line
    )
    if (
        any(int(value) != uid for value in status["Uid"].split())
        or any(int(value) != gid for value in status["Gid"].split())
        or any(
            int(status[name], 16) for name in ("CapEff", "CapPrm", "CapAmb", "CapInh")
        )
        or int(status["NoNewPrivs"]) != 1
        or not process.valid()
    ):
        error_message = "input creator is not the capability-free app identity"
        raise RuntimeError(error_message)
