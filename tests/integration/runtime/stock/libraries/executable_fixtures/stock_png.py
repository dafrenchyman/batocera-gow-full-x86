"""Load the copied ELF consumer through the real stock dynamic loader."""

import ctypes
import sys


def main() -> None:
    """Print libpng's version after resolving its transitive dependency."""
    library = ctypes.CDLL(sys.argv[1])
    sys.stdout.write(f"{library.png_access_version_number()}\n")


if __name__ == "__main__":
    main()
