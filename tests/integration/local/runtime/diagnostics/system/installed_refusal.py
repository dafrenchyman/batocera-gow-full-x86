"""Publish a genuine installed system admission refusal in a fresh child."""

import sys
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.probe import run_case
from batocera_gow.runtime.selection import LEGACY_SELECTION


def main() -> int:
    """Refuse non-PID1 before home, account, loader or stock operations."""
    return run_case("system/packaged-runtime", LEGACY_SELECTION, Path(sys.argv[1]))


if __name__ == "__main__":
    raise SystemExit(main())
