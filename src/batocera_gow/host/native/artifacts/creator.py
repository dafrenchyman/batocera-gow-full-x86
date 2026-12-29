"""Register an actual publisher against its original creator lifetime."""

import os
from pathlib import Path

from batocera_gow.host.native.artifacts.publisher import Artifacts


def process_identity(pid: int) -> dict[str, object]:
    """Read actual Linux start/boot/PID namespace identity, never process names."""
    raw = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    fields = raw[raw.rfind(")") + 2 :].split()
    namespace = Path(f"/proc/{pid}/ns/pid").stat()
    return {
        "pid": pid,
        "start_ticks": int(fields[19]),
        "boot_id": Path("/proc/sys/kernel/random/boot_id")
        .read_text(encoding="ascii")
        .strip(),
        "pid_namespace": [namespace.st_dev, namespace.st_ino],
    }


def register_owner(artifacts: Artifacts) -> None:
    """Register a newly created workflow publisher before resource effects.

    Historical directories are never adopted. The immutable registration pins
    both directories and the actual creator lifetime. It grants no target action.
    """
    artifacts.register_retention_owner(process_identity(os.getpid()))
