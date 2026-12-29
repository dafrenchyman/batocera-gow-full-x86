"""Create real owned foreground evidence and optionally die without finalization."""

import os
import sys
import uuid
from pathlib import Path

from batocera_gow.host.native.artifacts.creator import register_owner
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext


def docker_gate() -> int:
    """Pause the real reference subprocess before returning an empty inventory."""
    if sys.argv[2:] != ["container", "ls", "--all", "--quiet", "--no-trunc"]:
        return 9
    root = Path(os.environ["RETENTION_GATE_ROOT"])
    try:
        descriptor = os.open(
            path=root / "entered",
            flags=os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            mode=0o600,
        )
    except FileExistsError:
        return 0
    else:
        os.close(descriptor)
    with (root / "ready").open("wb") as ready:
        ready.write(b"r")
    with (root / "continue").open("rb") as gate:
        if gate.read(1) != b"c":
            return 8
    return 0


def main() -> int:
    """Expose the allocated path before hard death or a held foreground owner."""
    if sys.argv[1] == "docker-gate":
        return docker_gate()
    with Artifacts(Path(sys.argv[1]), uuid.uuid4().hex) as artifacts:
        register_owner(artifacts)
        context = RunContext(artifacts, {"mode": "packaged", "stage": "preparation"})
        artifacts.put("private.log", b"original child failure observation")
        context.failed(
            "original-child-operation", OSError(5, "private original crash cause")
        )
        sys.stdout.write(f"{artifacts.path}\n")
        sys.stdout.flush()
        if sys.argv[2] == "crash":
            os._exit(17)
        sys.stdin.readline()
        context.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
