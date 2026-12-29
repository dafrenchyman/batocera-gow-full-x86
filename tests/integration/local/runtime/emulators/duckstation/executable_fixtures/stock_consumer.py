#!/proc/self/exe
"""Report argv and inherited identities after the wrapper's real stock exec."""

# Linux resolves this interpreter from the Python caller without consulting PATH.
# ruff: noqa: EXE003 - Linux Python callers select their own interpreter via procfs.

import fcntl
import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Publish only the environment and process fields asserted by the caller."""
    sys.stdout.write(
        json.dumps(
            {
                "argv": sys.argv[1:],
                "parent": os.getppid(),
                "path": os.environ["PATH"],
                "loader": os.environ.get("LD_LIBRARY_PATH"),
                "debug": os.environ.get("GOW_DEBUG"),
                "stderr_flags": fcntl.fcntl(2, fcntl.F_GETFL),
                "uid": os.geteuid(),
                "gid": os.getegid(),
                "groups": os.getgroups(),
                "descriptors": sorted(
                    path.name for path in Path("/proc/self/fd").iterdir()
                ),
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
