"""Finite real private provider protocol failure producers, without native effects."""

import json
import signal
import socket
import sys


def main() -> int:
    """Read the real request and preserve distinct payload, stderr and exit facts."""
    request = json.load(sys.stdin)
    if request.get("action") != "provider-observe":
        return 2
    sys.stderr.buffer.write(b"unclassified provider fixture bytes\x00\xff\n")
    sys.stderr.buffer.flush()
    if sys.argv[1:] in (["partial"], ["partial-held"]):
        if sys.argv[1:] == ["partial-held"]:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        sys.stdout.write("{private incomplete provider payload")
        sys.stdout.flush()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as ready:
            ready.connect(str(request["ready_socket"]))
            ready.sendall(b"ready\n")
            ready.recv(1)
        return 0
    if sys.argv[1:] == ["malformed"]:
        sys.stdout.write("{incomplete private provider record\n")
    else:
        json.dump(
            {
                "ok": True,
                "result": {
                    "schema": 1,
                    "status": "failed",
                    "coverage": "missed",
                    "failure": {
                        "operation": "observe-original-game",
                        "class": "ProcessLookupError",
                        "errno": 3,
                    },
                },
            },
            sys.stdout,
        )
    sys.stdout.flush()
    return 17 if sys.argv[1:] == ["failed-exit"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
