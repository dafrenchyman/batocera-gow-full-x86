"""Write the owned child's message to its borrowed standard output."""

import sys


def main() -> None:
    """Leave output-stream ownership with the process supervisor's caller."""
    sys.stdout.write("owned child\n")


if __name__ == "__main__":
    main()
