"""Exercise bounded pidfile rejection in a separate installed-package process."""

import os
import sys
from pathlib import Path

from batocera_gow.runtime import input_transport as broker


def main() -> int:
    """Return the refusal status when the supplied path is not a valid pidfile."""
    try:
        broker.read_pidfile(Path(sys.argv[1]), os.getuid())
    except RuntimeError:
        return 42
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
