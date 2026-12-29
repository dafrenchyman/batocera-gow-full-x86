"""Drive the public Unix phase API without creating or claiming a kernel device."""

import json
import socket
import sys
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend.keyboard_client import KeyboardClient


def raw_client(path: Path) -> None:
    """Send caller-supplied data to exercise framing refusals over a real socket."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(5)
        connection.connect(str(path))
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        for line in sys.stdin:
            command: object = json.loads(line)
            if not isinstance(command, dict) or not isinstance(
                command.get("wire"), str
            ):
                message = "Fixture wire command required"
                raise TypeError(message)
            connection.sendall(command["wire"].encode())
            sys.stdout.write("sent\n")
            sys.stdout.flush()


def main() -> None:
    """Stay live for real SO_PEERCRED, proc and EOF lifetime observations."""
    path = Path(sys.argv[1])
    if sys.argv[2] == "raw":
        raw_client(path)
        return
    with KeyboardClient(path) as client:
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        for line in sys.stdin:
            phase: object = json.loads(line)
            if not isinstance(phase, str):
                message = "Fixture phase string required"
                raise TypeError(message)
            response = client.request(phase)
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
