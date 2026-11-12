"""Assemble readiness main with disposable paths, retaining real exec semantics."""

import sys
from pathlib import Path

from batocera_gow.runtime import xenia_wrapper


def main() -> int:
    """Select independently owned test dependencies, then run the real entrypoint."""
    xenia_wrapper.PREFIX = Path(sys.argv[1])
    xenia_wrapper.WINE64 = Path(sys.argv[2])
    xenia_wrapper.STOCK_LAUNCHER = sys.argv[3]
    sys.argv = [sys.argv[0], *sys.argv[4:]]
    return xenia_wrapper.main()


if __name__ == "__main__":
    raise SystemExit(main())
