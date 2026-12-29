#!/usr/bin/python3
"""Return the original admitted stdout with a deliberate stderr refusal."""

import sys


def main() -> None:
    """Expose the strict hook-output boundary without invoking a callback."""
    sys.stdout.write("gow-stock-game-hook-admitted\n")
    sys.stderr.write("unexpected admission warning\n")


if __name__ == "__main__":
    main()
