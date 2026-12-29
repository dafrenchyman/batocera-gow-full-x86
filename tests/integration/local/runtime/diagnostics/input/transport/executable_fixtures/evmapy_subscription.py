"""Expose owned or foreign subscriptions from a real local evmapy child."""

import json
import signal
import socket
import sys
from pathlib import Path
from types import FrameType
from typing import NoReturn


def terminate(signum: int, frame: FrameType | None) -> NoReturn:
    """Exit successfully when the test owner requests graceful termination."""
    del signum, frame
    raise SystemExit(0)


def main() -> None:
    """Publish readiness and answer subscription requests on the owned socket."""
    directory = Path(sys.argv[1])
    mode = sys.argv[2]
    if mode == "early-exit":
        raise SystemExit(7)
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as connection:
        connection.bind(str(directory / "evmapy.socket"))
        (directory / "ready").write_bytes(b"ready")
        signal.signal(signal.SIGTERM, terminate)
        while True:
            _, address = connection.recvfrom(65536)
            paths = ["/fixture/event7"] if mode == "owned" else ["/foreign/event"]
            if mode == "multiple":
                paths.append("/fixture/event7")
            payload = json.dumps([{"path": path} for path in paths]).encode()
            connection.sendto(payload, address)


if __name__ == "__main__":
    main()
