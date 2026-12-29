#!/usr/bin/env python3
"""Execute the shipped SSH payload with its real isolation and stdin boundary."""

import os
import shlex
import sys


def main() -> None:
    """Replace this adapter with the isolated, unchanged transport payload."""
    command = shlex.split(sys.argv[-1])
    payload = command[command.index("-c") :]
    # SSH source delivery is the production boundary under test, not fixture code.
    # Exec the exact test interpreter with the shipped isolated SSH payload.
    os.execv(  # noqa: S606
        sys.executable, [sys.executable, "-I", "-B", *payload]
    )


if __name__ == "__main__":
    main()
