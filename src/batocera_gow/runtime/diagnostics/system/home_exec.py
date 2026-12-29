#!/usr/bin/python3
"""Observe direct execution from the owned home without package import support."""

import json
import os
import sys
from pathlib import Path


def main() -> int:
    """Report actual interpreter and identity after direct kernel execution."""
    sys.stdout.write(
        json.dumps(
            {
                "uid": os.getuid(),
                "gid": os.getgid(),
                "groups": os.getgroups(),
                "cwd": str(Path.cwd()),
                "home": os.environ.get("HOME"),
                "executable": sys.executable,
                "python": sys.version,
                "python_minor": list(sys.version_info[:2]),
            }
        )
        + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
