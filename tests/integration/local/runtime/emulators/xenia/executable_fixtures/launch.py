"""Assemble readiness main with disposable paths, retaining real exec shortcuts."""

import sys
from pathlib import Path

from batocera_gow.runtime.emulators.xenia import launcher as xenia_launcher
from batocera_gow.runtime.selection import LEGACY_SELECTION


def main() -> int:
    """Select independently owned test dependencies, then run the real entrypoint."""
    prefix = Path(sys.argv[1])
    wine = Path(sys.argv[2])
    launcher = sys.argv[3]
    sys.argv = [sys.argv[0], *sys.argv[4:]]
    return xenia_launcher.main(
        selection=LEGACY_SELECTION, prefix=prefix, wine=wine, launcher=launcher
    )


if __name__ == "__main__":
    raise SystemExit(main())
