"""Parse a large real stdin request only after an independent reader barrier."""

import fcntl
import json
import os
import select
import socket
import stat
import sys
from pathlib import Path


def main() -> None:
    """Publish input readiness without consuming it, then await the owned gate."""
    descriptor = sys.stdin.fileno()
    assert select.select([descriptor], [], [], 5)[0]
    capacity = (
        fcntl.fcntl(descriptor, fcntl.F_GETPIPE_SZ)
        if stat.S_ISFIFO(os.fstat(descriptor).st_mode)
        else None
    )
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as gate:
        gate.settimeout(5)
        gate.connect(str(Path(sys.argv[1])))
        gate.sendall(
            json.dumps({"pid": os.getpid(), "pipe_capacity": capacity}).encode()
        )
        assert gate.recv(64) == b"read-input"
    request = json.load(sys.stdin)
    payload = request["payload"]
    print(  # noqa: T201 - independently parsed command result.
        json.dumps(
            {
                "characters": len(payload),
                "prefix": payload[:6],
                "suffix": payload[-4:],
                "sequence": request["sequence"],
            }
        )
    )


if __name__ == "__main__":
    main()
