"""Hash the supplied input in a bounded, independently owned reader process."""

import sys
from pathlib import Path

from batocera_gow.runtime.native_checks import digest


def main() -> None:
    """Read only the input path supplied as a separate argument."""
    digest(Path(sys.argv[1]))


if __name__ == "__main__":
    main()
