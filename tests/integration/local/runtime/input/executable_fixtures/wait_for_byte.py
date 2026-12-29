"""Wait for the owned parent's one-byte release or EOF."""

import sys


def main() -> None:
    """Borrow stdin until the parent releases this private child."""
    sys.stdin.buffer.read(1)


if __name__ == "__main__":
    main()
