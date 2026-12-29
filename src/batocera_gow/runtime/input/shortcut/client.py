"""Literal stock shortcut CLI and root-authenticated session requests."""

import argparse
import socket
import struct
from collections.abc import Mapping
from pathlib import Path

from .protocol import CHORD_REQUEST_SECONDS, COMMANDS, ROOT, packet, send_packet


def request(
    value: Mapping[str, object],
    path: Path = ROOT / "shortcut-control",
    *,
    timeout: float = CHORD_REQUEST_SECONDS,
) -> dict[str, object]:
    """Call the fixed session-owned pad/lifecycle protocol with root authentication.

    Requests contain no descriptors. Replies are bounded JSON and a refused or
    missing reply raises; stock ignoring script exit never implies acceptance.
    """
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as connection:
        connection.settimeout(timeout)
        connection.connect(str(path))
        pid, uid, _gid = struct.unpack(
            "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if (pid, uid) != (1, 0):
            msg = "Native input endpoint is not the owned root session"
            raise PermissionError(msg)
        send_packet(connection, value)
        response = packet(connection)
        if response.get("ok") is not True or response.get("command") != value.get(
            "command"
        ):
            raise RuntimeError(
                "Native input-service request refused: "
                + str(response.get("error", "missing result"))
            )
        return response


def client(operation: str, path: Path = ROOT / "shortcut-control") -> dict[str, object]:
    """Run a literal native stock operation and retain honest service failure."""
    if operation not in COMMANDS:
        message = "Native batocera-evmapy accepts only start, stop or clear"
        raise ValueError(message)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as connection:
        connection.settimeout(20)
        connection.connect(str(path))
        pid, uid, _gid = struct.unpack(
            "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if uid != 0 or pid != 1:
            message = "Native shortcut endpoint is not the owned root session"
            raise PermissionError(message)
        send_packet(connection, {"command": operation})
        response = packet(connection)
        if response.get("ok") is not True or response.get("operation") != operation:
            message = "Native stock shortcut operation failed"
            raise RuntimeError(message)
        return response


class Arguments(argparse.Namespace):
    """Literal stock CLI argument populated by argparse."""

    operation: str = ""


def main() -> None:
    """Expose only the native PATH-selected stock service operations."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=COMMANDS)
    args = parser.parse_args(namespace=Arguments())
    client(args.operation)


if __name__ == "__main__":
    main()
