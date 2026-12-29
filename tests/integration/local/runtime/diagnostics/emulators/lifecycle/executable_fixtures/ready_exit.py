"""Publish filesystem and stdout readiness, then wait for an owned exit request."""

import sys
from pathlib import Path


def main() -> None:
    """Create the supplied readiness file before acknowledging on stdout."""
    Path(sys.argv[1]).touch()
    sys.stdout.write("ready\n")
    sys.stdout.flush()
    sys.stdin.buffer.readline()


if __name__ == "__main__":
    main()
