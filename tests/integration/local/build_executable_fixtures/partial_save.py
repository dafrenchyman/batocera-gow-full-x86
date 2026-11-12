"""Write incomplete image-save evidence before refusing the process."""

import sys


def main() -> None:
    """Leave the partial output on stdout and return the expected failure."""
    sys.stdout.buffer.write(b"partial save")
    raise SystemExit(9)


if __name__ == "__main__":
    main()
