"""Overflow private-output retention before acknowledging drain on stderr."""

import os
import sys


def main() -> None:
    """Keep stdout open after the burst until the parent requests exit."""
    for _ in range(192):
        os.write(1, b"x" * 65536)
    sys.stderr.write("drained\n")
    sys.stderr.flush()
    sys.stdin.buffer.readline()


if __name__ == "__main__":
    main()
