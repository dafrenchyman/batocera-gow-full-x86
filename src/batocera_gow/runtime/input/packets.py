"""Transfer broker packets and atomically publish transport status."""

import array
import json
import os
import socket
from pathlib import Path

STATUS = Path("/run/gow-full-x86-input-transport.json")


def send_message(
    connection: socket.socket, value: dict[str, object], fd: int | None = None
) -> None:
    """Send one broker message and optionally transfer a duplicate descriptor."""
    ancillary = (
        []
        if fd is None
        else [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))]
    )
    connection.sendmsg([json.dumps(value).encode()], ancillary)


def write_status(value: dict[str, object]) -> None:
    """Atomically replace the adapter's public status record."""
    temporary = STATUS.with_suffix(".partial")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write("\n")
        temporary.replace(STATUS)
    finally:
        temporary.unlink(missing_ok=True)
