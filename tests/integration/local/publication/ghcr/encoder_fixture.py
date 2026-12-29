"""Offline synthetic gzip encoder for tiny retained layer fixtures."""

import gzip
import sys


def main() -> None:
    """Read only inherited stdin and emit deterministic gzip to inherited stdout."""
    sys.stdout.buffer.write(gzip.compress(sys.stdin.buffer.read(), mtime=0))


if __name__ == "__main__":
    main()
