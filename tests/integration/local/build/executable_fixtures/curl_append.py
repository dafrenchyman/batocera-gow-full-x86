#!/usr/bin/env python3
"""Append the resumed download bytes to curl's selected output path."""

import sys
from pathlib import Path


def main() -> None:
    """Accept curl's real argv and append only to its output file."""
    destination = Path(sys.argv[sys.argv.index("--output") + 1])
    with destination.open("ab") as stream:
        stream.write(b"complete")


if __name__ == "__main__":
    main()
