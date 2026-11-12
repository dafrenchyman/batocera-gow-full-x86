"""Write caller-supplied diagnostic bytes to an inherited stdout descriptor."""

import os
import sys


def main() -> None:
    """Leave stream EOF dependent on every inherited writer being closed."""
    os.write(1, bytes.fromhex(sys.argv[1]))


if __name__ == "__main__":
    main()
