"""Replace an app-owned directory with a symlink after displacing it."""

import sys
from pathlib import Path


def main() -> None:
    """Use the invoking app identity to substitute the supplied directory."""
    directory = Path(sys.argv[1])
    directory.rename(sys.argv[2])
    directory.symlink_to(sys.argv[3])


if __name__ == "__main__":
    main()
