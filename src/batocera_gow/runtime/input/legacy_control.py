"""Admit the optional legacy receiver without owning the application session."""

import os
import socket
import stat
import subprocess
from contextlib import ExitStack, suppress
from typing import TYPE_CHECKING, Protocol

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.input.process_pins import (
    OwnedProcess,
    process_command_matches,
)
from batocera_gow.runtime.input.requests import TRANSPORT_MODE, transport_binding
from batocera_gow.runtime.input.shortcut.peers import admit_application_peer
from batocera_gow.runtime.input.shortcut.protocol import packet, send_packet
from batocera_gow.runtime.input.sources import node_identity
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .legacy_recipe import configured_recipe

if TYPE_CHECKING:
    from pathlib import Path

    from batocera_gow.runtime.diagnostics.input.transport.diagnostic import (
        TransportDiagnostic,
    )
    from batocera_gow.runtime.diagnostics.input.transport.legacy import (
        LegacyDiagnosticOwner,
    )

    from .process_pins import ProcessTree
    from .sources import Source

NONBLOCKING = False


class LegacySupervisor(Protocol):
    """Borrow the one broker's live input and process authority."""

    uid: int
    gid: int
    command: list[str]
    tree: "ProcessTree | None"
    sources: "dict[str, Source]"
    acknowledged: set[str]
    worker_identity: OwnedProcess | None
    worker_ready: bool

    def discover_process(self, process: OwnedProcess, uinput: int) -> None:
        """Inspect this already admitted creator."""
        ...

    def reload(self) -> None:
        """Notify only the original stock daemon."""
        ...

    def revoke(self, name: str) -> None:
        """Release the original source through the broker protocol."""
        ...


class LegacyControl:
    """Own optional legacy diagnostic socket and finite diagnostic lifetime."""

    def __init__(self, broker: "LegacySupervisor") -> None:
        """Borrow the original broker without allocating diagnostics or input."""
        self.owner = broker
        self.transport: TransportDiagnostic | None = None
        self.diagnostic_owner: LegacyDiagnosticOwner | None = None
        self.diagnostic_listener: socket.socket | None = None
        self.diagnostic_path: Path | None = None
        self.diagnostic_socket_identity: tuple[int, int, int] | None = None

    def open(self) -> None:
        """Open legacy control before readiness, deferring grants to each command."""
        if os.environ.get("GOW_NATIVE_TRANSPORT") is None:
            return
        definition = configured_recipe(self.owner.command, root=RUNTIME_ROOT)
        if (
            definition is None
            or definition.adapter != "session"
            or definition.probe not in ("receivers", "transport")
        ):
            return
        selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
        if selection.display_backend != "xwayland-openbox":
            message = "Legacy diagnostic requires the selected43 backend"
            raise PermissionError(message)
        if os.environ["GOW_NATIVE_TRANSPORT"] != TRANSPORT_MODE:
            message = "Installed transport probe has no bound diagnostic grant"
            raise PermissionError(message)
        # The host can seed the exact container/init only after app readiness.
        # tick_diagnostic validates that live binding before every command.
        try:
            input_shortcut_protocol.ROOT.mkdir(mode=0o755)
        except FileExistsError:
            info = input_shortcut_protocol.ROOT.lstat()
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid != 0
                or info.st_mode & 0o022
            ):
                message = "Legacy diagnostic root is unsafe"
                raise PermissionError(message) from None
        self.diagnostic_path = input_shortcut_protocol.ROOT / "shortcut-control"
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.diagnostic_listener = listener
        try:
            listener.bind(str(self.diagnostic_path))
            self.diagnostic_socket_identity = node_identity(
                self.diagnostic_path.lstat()
            )
            os.chown(self.diagnostic_path, 0, self.owner.gid, follow_symlinks=False)
            self.diagnostic_path.chmod(0o660, follow_symlinks=False)
            listener.listen(4)
            listener.setblocking(NONBLOCKING)
        except BaseException:
            self.close()
            raise

    def tick(self) -> None:
        """Authenticate an actual Unix peer before any diagnostic authority."""
        listener = self.diagnostic_listener
        if listener is None:
            return
        if (
            self.diagnostic_path is None
            or node_identity(self.diagnostic_path.lstat())
            != self.diagnostic_socket_identity
        ):
            message = "Legacy diagnostic control socket was replaced"
            raise PermissionError(message)

        if self.transport is not None and self.transport.status == "running":
            try:
                self.transport.guard()
            except Exception as error:
                self.transport.fail(error)
                raise
        try:
            connection, _address = listener.accept()
        except (BlockingIOError, ConnectionAbortedError, ConnectionResetError):
            return
        with connection:
            connection.settimeout(1)
            try:
                peer = admit_application_peer(
                    connection, self.owner.uid, self.owner.gid
                )
            except (PermissionError, ProcessLookupError, FileNotFoundError):
                return
            try:
                request = packet(connection)
                try:
                    response = self.request(peer, request)
                except (
                    OSError,
                    ValueError,
                    RuntimeError,
                    subprocess.SubprocessError,
                    ExceptionGroup,
                ) as error:
                    if self.transport is not None:
                        self.transport.fail(error)
                    response = {"ok": False, "error": str(error)}
                else:
                    response = {**response, "ok": True, "command": request["command"]}
                with suppress(BrokenPipeError, ConnectionResetError, TimeoutError):
                    send_packet(connection, response)
            finally:
                peer.close()

    def request(
        self, peer: OwnedProcess, request: dict[str, object]
    ) -> dict[str, object]:
        """Revalidate the live grant and exact receiver before dispatching authority."""
        transport_binding(os.environ)
        admitted = (
            None if self.owner.tree is None else self.owner.tree.records.get(peer.pid)
        )
        # The dispatcher execs the receiver in place before it sends any requests.
        if (
            admitted is None
            or admitted.start != peer.start
            or not admitted.valid()
            or not process_command_matches(
                peer, ["/usr/bin/python3", str(RUNTIME_ROOT / "transport_probe.py")]
            )
        ):
            message = "Legacy diagnostic requires the owned installed receiver"
            raise PermissionError(message)
        if request == {"command": "prepare-transport-diagnostic"}:
            if self.transport is not None or self.diagnostic_path is None:
                message = "Transport diagnostic cannot be prepared twice"
                raise ValueError(message)
            # Optional observers load only after the exact receiver request is admitted.
            from batocera_gow.runtime.diagnostics.input.transport.diagnostic import (  # noqa: PLC0415 - admitted optional diagnostic assembly.
                TransportDiagnostic,
            )
            from batocera_gow.runtime.diagnostics.input.transport.legacy import (  # noqa: PLC0415 - admitted optional diagnostic assembly.
                LegacyDiagnosticOwner,
            )

            self.diagnostic_owner = LegacyDiagnosticOwner(
                broker=self.owner, peer=peer, root=self.diagnostic_path.parent
            )
            self.transport = TransportDiagnostic(self.diagnostic_owner, peer)
            return self.transport.prepared()
        if (
            set(request) == {"command", "operation"}
            and request["command"] == "transport-diagnostic"
            and isinstance(request["operation"], str)
            and self.transport is not None
        ):
            return self.transport.perform(peer, request["operation"])
        message = "Unknown legacy diagnostic request"
        raise ValueError(message)

    def close(self) -> None:
        """Close only diagnostic-owned pins/socket, preserving durable receipts."""
        with ExitStack() as cleanup:
            if self.diagnostic_listener is not None:
                cleanup.callback(self.diagnostic_listener.close)
                self.diagnostic_listener = None
            if self.transport is not None:
                transport, self.transport = self.transport, None
                cleanup.callback(transport.peer.close)
                cleanup.callback(transport.close)
            path, self.diagnostic_path = self.diagnostic_path, None
            if path is not None and self.diagnostic_socket_identity is not None:
                if node_identity(path.lstat()) != self.diagnostic_socket_identity:
                    message = "Legacy diagnostic socket was replaced"
                    raise PermissionError(message)
                path.unlink()
                self.diagnostic_socket_identity = None
