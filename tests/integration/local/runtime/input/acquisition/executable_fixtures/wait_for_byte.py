"""Keep an owned process live until one input byte or EOF arrives."""

import sys


def main() -> None:
    """Borrow stdin until the parent releases the process."""
    sys.stdin.buffer.read(1)


if __name__ == "__main__":
    main()
