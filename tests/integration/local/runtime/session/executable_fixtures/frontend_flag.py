"""Publish a stock frontend stop flag before returning a controlled exit code."""

import sys
from pathlib import Path


def main() -> int:
    """Touch the optional argv flag within the supplied owned directory."""
    flag = sys.argv[1]
    if flag:
        (Path(sys.argv[2]) / flag).touch()
    return 7


if __name__ == "__main__":
    raise SystemExit(main())
