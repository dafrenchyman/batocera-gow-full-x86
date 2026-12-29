"""Produce exactly eight MiB between caller-supplied diagnostic boundaries."""

import sys


def main() -> None:
    """Write both stock-log records with a newline-terminated filler region."""
    start, end = map(bytes.fromhex, sys.argv[1:])
    fill = 8 * 1024 * 1024 - len(start) - len(end)
    sys.stdout.buffer.write(start + b"x" * (fill - 1) + b"\n" + end)


if __name__ == "__main__":
    main()
