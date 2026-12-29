"""Own exact ordinary publication, consumer completion and socket withdrawal."""

import ctypes
import json
import os
import secrets
import select
import socket
import struct
import time
from contextlib import suppress
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.ordinary import ROUTE_NAME
from batocera_gow.runtime.input.process_pins import LIBC, process_stat
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import node_identity

from .protocol import packet, send_packet

if TYPE_CHECKING:
    from .contracts import GenerationAuthority


class GenerationRoute:
    """Own one generation's ordinary publication and authenticated drain sockets."""

    def __init__(self, owner: "GenerationAuthority") -> None:
        """Borrow the original generation while owning its publication and sockets."""
        self.owner = owner
        self.ordinary_identity: tuple[int, int, int] | None = None
        self.ordinary_payload: bytes | None = None
        self.completion_token = secrets.randbelow(2**31 - 1) + 1
        self.completion_path = (
            owner.root / f"shortcut-drain-{self.completion_token}.socket"
        )
        self.completion_identity: tuple[int, int, int] | None = None
        self.completion_listener: socket.socket | None = None
        self.completion_peer: socket.socket | None = None

    def publish_ordinary(self) -> None:
        """Authorize exactly this validated source before stock sees its ADD."""
        if (
            self.owner.pin is None
            or self.owner.node is None
            or self.owner.events is None
            or self.owner.final.node is None
            or self.owner.final.reader is None
        ):
            msg = "Ordinary route is missing its actual source or final"
            raise RuntimeError(msg)
        final_events = {
            "1": read_ioctl_bits(
                descriptor=self.owner.final.reader, request=0x80804521, size=128
            ),
            "2": read_ioctl_bits(
                descriptor=self.owner.final.reader, request=0x80804522, size=128
            ),
        }
        if final_events["2"] != [0, 1, 8] or any(
            not set(codes) <= set(final_events[kind])
            for kind, codes in self.owner.events.items()
        ):
            msg = "Configured ordinary output is unsupported by the actual SAME final"
            raise RuntimeError(msg)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.completion_listener = listener
        listener.bind(str(self.completion_path))
        self.completion_identity = node_identity(self.completion_path.lstat())
        self.completion_path.chmod(0o660)
        os.chown(self.completion_path, 0, self.owner.gid)
        listener.listen(1)
        value = {
            "schema": 1,
            "phase": "running",
            "generation": self.owner.generation,
            "node": str(self.owner.node.path),
            "node_identity": list(self.owner.node.identity or ()),
            "sysname": self.owner.kernel_name,
            "name": "evmapy",
            "events": self.owner.events,
            "child": process_receipt(self.owner.pin),
            "uid": self.owner.uid,
            "bus_address": self.owner.env["DBUS_SYSTEM_BUS_ADDRESS"],
            "completion": {
                "token": self.completion_token,
                "pid": os.getpid(),
                "start": process_stat(os.getpid())[1],
            },
            "final": {
                "node": str(self.owner.final.node.path),
                "node_identity": list(self.owner.final.node.identity or ()),
                "process": process_receipt(self.owner.final.process),
                "creator_fd": self.owner.final.number,
                "sysname": self.owner.final.sysname,
                "events": final_events,
            },
        }
        payload = json.dumps(value, sort_keys=True).encode("ascii")
        staged = self.owner.root / (".shortcut-ordinary-" + secrets.token_hex(16))
        descriptor = os.open(
            staged,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW,
            0o600,
        )
        try:
            if os.write(descriptor, payload) != len(payload):
                msg = "Ordinary route publication was truncated"
                raise OSError(msg)
            os.fchmod(descriptor, 0o644)
            if LIBC.renameat2(
                -100,
                os.fsencode(staged),
                -100,
                os.fsencode(self.owner.root / ROUTE_NAME),
                1,
            ):
                raise OSError(
                    ctypes.get_errno(),
                    "Cannot publish an already-owned ordinary route",
                    str(self.owner.root / ROUTE_NAME),
                )
            self.ordinary_identity = node_identity(os.fstat(descriptor))
            self.ordinary_payload = payload
        finally:
            os.close(descriptor)
            with suppress(FileNotFoundError):
                staged.unlink()

    def remove_ordinary(self) -> None:
        """Never replace or delete a previous/concurrently modified publication."""
        if self.ordinary_identity is None:
            return
        path = self.owner.root / ROUTE_NAME
        if (
            node_identity(path.stat(follow_symlinks=False)) != self.ordinary_identity
            or path.read_bytes() != self.ordinary_payload
        ):
            msg = "Owned ordinary route publication was replaced"
            raise RuntimeError(msg)
        path.unlink()
        self.ordinary_identity = None
        self.ordinary_payload = None

    def accept_completion(self, deadline: float) -> None:
        """Authenticate the actual final daemon, not another app-account client."""
        listener = self.completion_listener
        if (
            listener is None
            or not select.select(
                [listener], [], [], max(0.0, deadline - time.monotonic())
            )[0]
        ):
            message = "Stock completion consumer did not connect"
            raise TimeoutError(message)
        peer, _address = listener.accept()
        self.completion_peer = peer
        pid, uid, gid = struct.unpack(
            "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if (pid, uid, gid) != (
            self.owner.final.process.pid,
            self.owner.uid,
            self.owner.gid,
        ) or not self.owner.final.process.valid():
            message = "Stock completion peer is not the pinned final daemon"
            raise PermissionError(message)

    def completion_packet(
        self, channel: socket.socket, deadline: float
    ) -> dict[str, object]:
        """Read one completion while the original source and final remain live."""
        if (
            not self.owner.target_live()
            or not self.owner.final.valid()
            or self.owner.final.summary() != self.owner.final_identity
        ):
            message = "Stock completion lost its owned source or final"
            raise RuntimeError(message)
        if not select.select([channel], [], [], max(0.0, deadline - time.monotonic()))[
            0
        ]:
            message = "Stock consumer completion exceeded its deadline"
            raise TimeoutError(message)
        value = packet(channel)
        if (
            not self.owner.target_live()
            or not self.owner.final.valid()
            or self.owner.final.summary() != self.owner.final_identity
        ):
            message = "Stock completion source or consumer lifetime changed"
            raise RuntimeError(message)
        return value

    def drain_before_retire(self, deadline: float) -> None:
        """Keep the producer alive through original stock event-handler return."""
        channel, peer = self.owner.channel, self.completion_peer
        if channel is None or peer is None:
            message = "Stock completion channel is absent"
            raise RuntimeError(message)
        if self.completion_packet(channel, deadline) != {
            "phase": "draining",
            "token": self.completion_token,
        }:
            message = "Stock producer did not complete neutralization"
            raise RuntimeError(message)
        expected = {
            "phase": "drained",
            "generation": self.owner.generation,
            "token": self.completion_token,
        }
        if self.completion_packet(peer, deadline) != expected:
            message = "Stock consumer completion belongs to another generation"
            raise RuntimeError(message)
        self.owner.cleanup_receipt["completion"] = expected
        send_packet(channel, {"command": "retire", "token": self.completion_token})

    def close_completion(self) -> None:
        """Close every endpoint but unlink only our still-pinned socket."""
        for channel in (self.completion_peer, self.completion_listener):
            if channel is not None:
                channel.close()
        self.completion_peer = self.completion_listener = None
        if self.completion_identity is not None:
            if node_identity(self.completion_path.lstat()) != self.completion_identity:
                message = "Stock completion socket was replaced"
                raise RuntimeError(message)
            self.completion_path.unlink()
            self.completion_identity = None
