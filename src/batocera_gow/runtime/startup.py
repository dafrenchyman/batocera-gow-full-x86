"""Select one complete runtime integration from immutable image configuration."""

import os
import re
import subprocess
import sys

from .input_transport import UID_LIMIT
from .resources import RUNTIME_ROOT
from .selection import ImageSelection


def launch(
    command: list[str], identity: tuple[int, int], selection: ImageSelection
) -> int:
    """Give legacy input its supervisor; native owns its complete root session."""
    if selection.display_backend == "xwayland-openbox":
        # Import only for this integration: native must not start its XTEST worker.
        from .legacy_input import run  # noqa: PLC0415

        return run(command, identity)
    # NativeSession owns udev, stock services, parent input and final-seat routing.
    return os.execve(command[0], command, dict(os.environ))  # noqa: S606


def main() -> int:
    """Retain packaged isolation/identity guards before either integration starts."""
    if os.geteuid() != 0 or os.getpid() != 1:
        message = "runtime startup must be root PID 1 in a private container"
        raise RuntimeError(message)
    if os.uname().machine != "x86_64":
        message = "runtime input integration requires x86_64"
        raise RuntimeError(message)
    values = [os.environ.get("PUID", "1000"), os.environ.get("PGID", "1000")]
    if any(
        not re.fullmatch(r"[1-9][0-9]*", value) or int(value) >= UID_LIMIT
        for value in values
    ):
        message = "runtime startup requires nonzero numeric app UID/GID"
        raise RuntimeError(message)
    command = sys.argv[1:]
    if not command or command.pop(0) != "--" or not command:
        message = "usage: startup.py -- unchanged-entrypoint [command ...]"
        raise RuntimeError(message)
    uid, gid = map(int, values)
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    return launch(command, (uid, gid), selection)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        sys.stderr.write("gow-runtime-startup: " + str(error) + "\n")
        sys.stderr.flush()
        sys.exit(1)
