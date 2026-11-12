#!/proc/self/exe
"""Report argv and inherited identities after the wrapper's real stock exec."""

# Linux resolves this interpreter from the Python caller without consulting PATH.
# ruff: noqa: EXE003 - Linux Python callers select their own interpreter via procfs.

import json
import os
import sys


def main() -> None:
    """Publish only the environment and process fields asserted by the caller."""
    sys.stdout.write(
        json.dumps(
            {
                "argv": sys.argv[1:],
                "parent": os.getppid(),
                "path": os.environ["PATH"],
                "loader": os.environ.get("LD_LIBRARY_PATH"),
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
