"""Hold an owned Unix socket for the session's real bus readiness check."""

import socket
import sys
import time


def main() -> None:
    """Bind the argv pathname and retain the socket until process cleanup."""
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(sys.argv[1])
        time.sleep(60)


if __name__ == "__main__":
    main()
