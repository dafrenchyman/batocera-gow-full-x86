"""Own one credential-pinned Unix keyboard phase client."""

import json
import os
import socket
import struct
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend import keyboard_client
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.control import KEYBOARD_MAX_MESSAGE
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt


class KeyboardControl:
    """Own one credential-pinned Unix client and enforce the one-cycle grammar.

    The callbacks are the public lifetime seam. Any malformed request, callback
    failure, EOF, peer replacement, lease loss or close runs abort unconditionally.
    """

    def __init__(  # noqa: PLR0913 - exact peer identity and four lifecycle callbacks are deliberately explicit.
        self,
        *,
        path: Path,
        uid: int,
        gid: int,
        admit: Callable[[OwnedProcess], None],
        guard: Callable[[], None],
        perform: Callable[[str], dict[str, object]],
        abort: Callable[[], None],
    ) -> None:
        """Create a fresh endpoint; borrow callbacks and own every socket/pidfd."""
        self.path, self.uid, self.gid = path, uid, gid
        self.admit, self.guard, self.perform, self.abort = admit, guard, perform, abort
        self.connection: socket.socket | None = None
        self.peer: OwnedProcess | None = None
        self.peer_identity: dict[str, object] | None = None
        self.buffer = bytearray()
        self.index = 0
        self.closed = False
        self._aborted = False
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.identity: tuple[int, int] | None = None
        try:
            self.listener.bind(str(path))
            info = path.lstat()
            self.identity = info.st_dev, info.st_ino
            os.chown(path, os.geteuid(), gid, follow_symlinks=False)
            path.chmod(0o660, follow_symlinks=False)
            self.listener.listen(1)
            self.listener.settimeout(0)
        except BaseException:
            self.close()
            raise

    def tick(self) -> None:
        """Consume at most one bounded request without blocking ordinary startup."""
        if self.closed:
            return
        try:
            self._tick()
        except BaseException:
            self.close()
            raise

    def _accept(self) -> socket.socket | None:
        try:
            connection, _ = self.listener.accept()
        except BlockingIOError:
            return None
        self.connection = connection
        pid, uid, gid = struct.unpack(
            "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if (uid, gid) != (self.uid, self.gid):
            message = "Keyboard client credentials differ"
            raise DiagnosticError(message)
        self.peer = OwnedProcess(pid)
        self.admit(self.peer)
        self.peer_identity = process_receipt(self.peer)
        connection.settimeout(0)
        self.listener.close()
        return connection

    def _abort(self) -> None:
        if not self._aborted:
            self._aborted = True
            self.abort()

    def _perform_phase(self, phase: str) -> dict[str, object]:
        if phase == "abort":
            self._abort()
            return {"schema": 1, "phase": "withdrawn"}
        if (
            self.index >= len(keyboard_client.KEYBOARD_PHASES) - 1
            or phase != keyboard_client.KEYBOARD_PHASES[self.index]
        ):
            message = "Keyboard phase sequence differs"
            raise DiagnosticError(message)
        if phase != "withdraw":
            self.guard()
        result = self.perform(phase)
        self.index += 1
        return result

    def _tick(self) -> None:
        connection = self.connection or self._accept()
        if connection is None:
            return
        if self.peer is None or process_receipt(self.peer) != self.peer_identity:
            message = "Keyboard client identity changed"
            raise DiagnosticError(message)
        try:
            data = connection.recv(KEYBOARD_MAX_MESSAGE + 1)
        except BlockingIOError:
            self.guard()
            return
        if not data:
            self.close()
            return
        self.buffer.extend(data)
        if len(self.buffer) > KEYBOARD_MAX_MESSAGE:
            message = "Keyboard request exceeded bound"
            raise DiagnosticError(message)
        if b"\n" not in self.buffer:
            self.guard()
            return
        phase = keyboard_client.parse_phase(bytes(self.buffer))
        self.buffer.clear()
        result = self._perform_phase(phase)
        connection.settimeout(2)
        response = (json.dumps(result) + "\n").encode()
        if len(response) > keyboard_client.KEYBOARD_MAX_RESPONSE:
            message = "Keyboard root response exceeded bound"
            raise DiagnosticError(message)
        connection.sendall(response)
        connection.settimeout(0)
        if phase in ("withdraw", "abort"):
            self.close()

    def close(self) -> None:
        """Abort before closing pins and remove only this endpoint's inode."""
        if self.closed:
            return
        self.closed = True
        try:
            self._abort()
        finally:
            if self.connection is not None:
                self.connection.close()
            self.listener.close()
            if self.peer is not None:
                self.peer.close()
            with suppress(FileNotFoundError):
                info = self.path.lstat()
                if (info.st_dev, info.st_ino) == self.identity:
                    self.path.unlink()
