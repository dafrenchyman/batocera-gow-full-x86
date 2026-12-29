"""Write supplied bytes in seven-byte chunks alternating stdout and stderr."""

import os
import sys


def main() -> None:
    """Keep write order observable when both output descriptors share a pipe."""
    data = bytes.fromhex(sys.argv[1])
    for offset in range(0, len(data), 7):
        os.write(1 if offset % 2 else 2, data[offset : offset + 7])


if __name__ == "__main__":
    main()
