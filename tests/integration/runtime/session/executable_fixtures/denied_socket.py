"""Check that a dropped-privilege child cannot open a root-owned Unix socket."""

import socket
import sys


def main() -> int:
    """Return zero only when connecting to the supplied socket is denied."""
    with socket.socket(socket.AF_UNIX) as connection:
        try:
            connection.connect(sys.argv[1])
        except PermissionError:
            return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
