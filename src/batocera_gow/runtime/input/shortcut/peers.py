"""Authenticate live confined application peers before input authority."""

import os
import socket
import struct
from pathlib import Path

from batocera_gow.runtime.input.child_process import verify_application
from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat


def admit_application_peer(
    connection: socket.socket, uid: int, gid: int
) -> OwnedProcess:
    """Pin a capability-free descendant in this owner's SAME PID namespace."""
    pid, actual_uid, actual_gid = struct.unpack(
        "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    )
    if (actual_uid, actual_gid) != (uid, gid) or uid <= 0 or gid <= 0:
        message = "Shortcut command peer has the wrong application identity"
        raise PermissionError(message)
    peer = OwnedProcess(pid)
    try:
        try:
            verify_application(process=peer, uid=uid, gid=gid)
        except RuntimeError as error:
            message = "Shortcut command peer is not confined"
            raise PermissionError(message) from error
        if not Path(f"/proc/{pid}/ns/pid").samefile("/proc/self/ns/pid"):
            message = "Shortcut command peer is outside the confined session"
            raise PermissionError(message)  # noqa: TRY301 - close the pinned peer on refusal.
        current, visited = pid, set()
        while current != os.getpid():
            if current <= 1 or current in visited:
                message = "Shortcut command peer lacks owned session ancestry"
                raise PermissionError(message)  # noqa: TRY301 - close the pinned peer on refusal.
            visited.add(current)
            current, _start = process_stat(current)
        if not peer.valid():
            raise ProcessLookupError(pid)  # noqa: TRY301 - close the pinned peer on exit.
    except BaseException:
        peer.close()
        raise
    else:
        return peer


def admit_client(connection: socket.socket, uid: int, gid: int) -> OwnedProcess:
    """Require the native service's zero ceiling and non-root groups as well."""
    peer = admit_application_peer(connection, uid, gid)
    try:
        fields = dict(
            line.split(":", 1)
            for line in Path(f"/proc/{peer.pid}/status").read_text().splitlines()
            if ":" in line
        )
        if int(fields["CapBnd"], 16) or "0" in fields["Groups"].split():
            message = "Shortcut command peer is outside the confined session"
            raise PermissionError(message)  # noqa: TRY301 - close the pinned peer on refusal.
        if not peer.valid():
            raise ProcessLookupError(peer.pid)  # noqa: TRY301 - close the pinned peer on exit.
    except BaseException:
        peer.close()
        raise
    else:
        return peer
