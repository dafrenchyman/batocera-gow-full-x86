"""Drain a real image-loader stdin, retaining bytes or refusing the load."""

import sys
from pathlib import Path


def main() -> None:
    """Use the first argument as a capture destination or refusal selection."""
    content = sys.stdin.buffer.read()
    if sys.argv[1] == "refuse":
        raise SystemExit(3)
    Path(sys.argv[1]).write_bytes(content)


if __name__ == "__main__":
    main()
