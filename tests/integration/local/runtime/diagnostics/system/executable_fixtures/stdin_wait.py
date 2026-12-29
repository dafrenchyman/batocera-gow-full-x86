"""Hold only inherited descriptors until the owner closes its private stdin."""

import sys


def main() -> int:
    """Read one private readiness byte or EOF, then release inherited writers."""
    sys.stdin.buffer.read(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
