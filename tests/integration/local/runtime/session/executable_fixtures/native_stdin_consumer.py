"""Observe application stdin before any receipt or proc descriptor is opened."""

import fcntl
import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Capture exec-time stdin, then exercise an ordinary inherited descendant."""
    observed: dict[str, object] = {"pid": os.getpid()}
    for name, operation in (
        ("stat", lambda: [*os.fstat(0), os.fstat(0).st_rdev]),
        ("flags", lambda: fcntl.fcntl(0, fcntl.F_GETFD)),
        ("read", lambda: os.read(0, 64).hex()),
    ):
        try:
            observed[name] = operation()
        except OSError as error:
            observed[name + "_errno"] = error.errno
    # Nothing above opens a receipt or /proc path that could occupy closed fd0.
    null = Path(os.devnull).stat()
    observed["null_rdev"] = null.st_rdev
    observed["debug"] = os.environ.get("GOW_DEBUG")
    role, destination, status = sys.argv[1:]
    if role == "application":
        descendant = subprocess.run(  # noqa: S603 - fixed maintained observer, no shell.
            [sys.executable, __file__, "descendant", destination, "0"],
            check=False,
            timeout=5,
        )
        observed["descendant_status"] = descendant.returncode
    Path(destination, role + ".json").write_text(json.dumps(observed), encoding="utf-8")
    return int(status)


if __name__ == "__main__":
    raise SystemExit(main())
