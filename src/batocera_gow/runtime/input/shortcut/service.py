"""Serialize admitted stock operations and retain one generation commit lifetime."""

import json
import os
import socket
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.input.transport.diagnostic import (
        TransportDiagnostic,
    )
from batocera_gow.runtime.input.context import context_file
from batocera_gow.runtime.input.inspection import stock_shortcut_inspection
from batocera_gow.runtime.input.lifecycle import StockGameLifecycle
from batocera_gow.runtime.input.ordinary import COMPLETION_TIMEOUT, load_route
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import Source, node_identity
from batocera_gow.runtime.resources import RUNTIME_ROOT

from .controls import SessionControls
from .generation import StockShortcutGeneration
from .peers import admit_client
from .protocol import COMMANDS, packet, send_packet

STOP_TIMEOUT = COMPLETION_TIMEOUT


class StockShortcutService:
    """Serialize the stock CLI's three operations within the existing root owner."""

    def __init__(  # noqa: PLR0913 - session lifetime and pinned app/final authority are explicit.
        self,
        *,
        root: Path,
        uid: int,
        gid: int,
        groups: Sequence[int],
        env: Mapping[str, str],
        final: Source,
        compositor: OwnedProcess,
        check: Callable[[], None],
        diagnostic_env: Mapping[str, str] | None = None,
        terminal_check: Callable[[], None] | None = None,
        removal_log: Callable[[str, str], list[str]] | None = None,
        final_child: subprocess.Popen[bytes] | None = None,
    ) -> None:
        """Create the control endpoint before application launch, not a target."""
        self.root, self.uid, self.gid = root, uid, gid
        self.groups, self.env = list(groups), dict(env)
        self.final, self.compositor, self.check = final, compositor, check
        self.generation = 0
        self.active: StockShortcutGeneration | None = None
        self.configuration: list[object] = []
        self.closed = False
        self.diagnostic_env = dict(diagnostic_env or {})
        self.terminal_check = terminal_check or check
        self.removal_log = removal_log or (lambda _node, _name: [])
        self.final_child = final_child
        self.transport: TransportDiagnostic | None = None
        self.last_stop: dict[str, object] = {}
        self.stock = StockGameLifecycle(
            root=root,
            uid=uid,
            gid=gid,
            env=env,
            final=final,
            compositor=compositor,
            check=check,
            receipt_directory=(
                Path("/home/retro/.native-control")
                if self.diagnostic_env.get("GOW_NATIVE_LEASE")
                == "/home/retro/.native-control/lease"
                else None
            ),
        )
        self.controls = SessionControls(self)
        self.path = root / "shortcut-control"
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        lock = os.open(
            root / "shortcut-inspection.lock",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
            0o600,
        )
        os.fchmod(lock, 0o600)
        os.close(lock)
        try:
            self.listener.bind(str(self.path))
            self.socket_identity = node_identity(self.path.lstat())
            os.chown(self.path, 0, gid, follow_symlinks=False)
            self.path.chmod(0o660, follow_symlinks=False)
            self.listener.listen(4)
            self.listener.settimeout(0.0)
            self._publish("inactive")
        except BaseException:
            self.listener.close()
            raise

    def _publish(self, phase: str) -> None:
        value: dict[str, object] = {
            "schema": 1,
            "generation": self.generation,
            "phase": phase,
            "uid": self.uid,
            "gid": self.gid,
        }
        if phase == "running" and self.active is not None:
            value = self.active.state()
        temporary = self.root / "shortcut-state.tmp"
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, separators=(",", ":"))
            stream.write("\n")
        temporary.chmod(0o644)
        temporary.replace(self.root / "shortcut-state.json")

    def _stop(self) -> None:
        if self.active is not None:
            active, self.active = self.active, None
            self.configuration = active.configuration
            try:
                active.close()
            finally:
                self.last_stop = active.cleanup_receipt
        self._publish("stopped")

    def stop_generation(self, *, fatal: bool = False) -> None:
        """Stop only the current generation and retain real cleanup facts."""
        if fatal and self.active is not None:
            active, self.active = self.active, None
            self.configuration = active.configuration
            try:
                active.close(fatal=True)
            finally:
                self.last_stop = active.cleanup_receipt
                self._publish("stopped")
        else:
            self._stop()

    def close_diagnostic_pad(self) -> None:
        """Let the finite transaction release the existing owned pad."""
        self.controls.close_pad()

    def _clear(self) -> None:
        if self.active is not None:
            message = "Cannot clear an active shortcut generation"
            raise RuntimeError(message)
        if not self.configuration:
            return
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        try:
            process = subprocess.Popen(  # noqa: S603 - fixed confined clear helper and numeric channel only.
                [
                    sys.executable,
                    "-E",
                    "-s",
                    "-B",
                    str(RUNTIME_ROOT / "stock_shortcut_worker.py"),
                    "clear",
                    str(child.fileno()),
                    str(self.uid),
                    str(self.gid),
                    ",".join(map(str, self.groups)),
                ],
                env=self.env,
                pass_fds=(child.fileno(),),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
            )
            child.close()
            try:
                parent.settimeout(STOP_TIMEOUT)
                send_packet(
                    parent, {"command": "clear", "configuration": self.configuration}
                )
                if packet(parent) != {"phase": "cleared"} or process.wait(
                    timeout=STOP_TIMEOUT
                ):
                    message = "Owned shortcut configuration clear failed"
                    raise RuntimeError(message)
                self.configuration = []
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=STOP_TIMEOUT)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=STOP_TIMEOUT)
        finally:
            parent.close()
            child.close()

    def _transport_request(
        self, peer: OwnedProcess, phase: object
    ) -> dict[str, object]:
        self.controls.receiver_peer(peer)
        if not isinstance(phase, str):
            message = "Transport operation must be a literal phase"
            raise ValueError(message)  # noqa: TRY004 - malformed wire values use the existing ValueError refusal boundary; unexpected TypeError remains fatal.
        if phase == "prepare":
            if self.transport is not None:
                error = ValueError("Transport diagnostic cannot be prepared twice")
                self.transport.fail(error)
                raise error
            # The closed prepare request is the diagnostic assembly boundary.
            from batocera_gow.runtime.diagnostics.input.transport.diagnostic import (  # noqa: PLC0415 - admitted optional diagnostic assembly.
                TransportDiagnostic,
            )

            self.transport = TransportDiagnostic(self, peer)
            return self.transport.prepared()
        if self.transport is None:
            message = "Transport diagnostic was not prepared"
            raise ValueError(message)
        try:
            return self.transport.perform(peer, phase)
        except ExceptionGroup as error:
            self.transport.fail(error)
            message = "Transport diagnostic teardown failed: " + str(error)
            raise RuntimeError(message) from error
        except Exception as error:
            self.transport.fail(error)
            raise

    def _stock_state(self, peer: OwnedProcess) -> dict[str, object]:
        shortcut = self.active.state() if self.active is not None else None
        if shortcut is not None and self.active is not None:
            shortcut["source"] = {
                "name": "evmapy",
                "node": str(self.active.node.path)
                if self.active.node is not None
                else None,
                "sysname": self.active.kernel_name,
                "source_pid": self.active.pin.pid
                if self.active.pin is not None
                else None,
                "role": "shortcut",
                "udev_properties": self.active.publisher.properties
                if self.active.publisher is not None
                else None,
            }
            shortcut["ordinary_route"] = (
                load_route(str(self.active.node.path), root=self.root)
                if self.active.node is not None and self.active.publisher is not None
                else None
            )
        if shortcut is not None and self.controls.receiver_owner is not None:
            self.controls.receiver_peer(peer)
        return {
            **self.stock.state(),
            "shortcut": shortcut,
            "context_file": context_file(self.uid),
            "last_stop": self.last_stop,
        }

    def _extension(
        self, peer: OwnedProcess, request: Mapping[str, object]
    ) -> dict[str, object]:
        operation = request.get("command")
        if self.transport is not None and operation != "transport-diagnostic":
            message = "Prepared transport accepts only its finite phase sequence"
            raise PermissionError(message)
        if operation == "transport-diagnostic" and set(request) == {
            "command",
            "operation",
        }:
            return self._transport_request(peer, request["operation"])
        if operation == "suite-pad":
            return self.controls.suite(peer, request)
        if operation == "stock-state" and set(request) == {"command"}:
            return self._stock_state(peer)
        if operation == "stock-chord" and set(request) == {"command", "action"}:
            return self.controls.chord(peer, request["action"])
        if operation == "stock-event" and set(request) == {"command", "arguments"}:
            arguments = request["arguments"]
            if not isinstance(arguments, list) or any(
                not isinstance(item, str) for item in arguments
            ):
                msg = "Stock hook arguments must be strings"
                raise ValueError(msg)
            return self.stock.event(peer, arguments)
        msg = "Unknown native input-service request"
        raise ValueError(msg)

    def tick(self) -> None:  # noqa: C901, PLR0911, PLR0912, PLR0915 - closed operations each require exact peer, request and protocol admission.
        """Dispatch admitted requests with session-owned, not CLI-owned lifetime.

        A live authenticated peer and a complete valid request commit an operation
        under the inspection lock. After that point CLI exit or a missing reply
        cannot roll it back. Generation, integrity and cleanup errors remain fatal.
        """
        if self.closed:
            return
        # A completed receipt records phase-time live admission/removal proof.
        # Natural app/compositor exit afterward is not a renewed observer lease.
        if self.transport is not None:
            with stock_shortcut_inspection(root=self.root):
                try:
                    if self.transport.status == "running":
                        self.transport.guard()
                except Exception as error:
                    self.transport.fail(error)
                    raise
        self.stock.tick()
        if self.controls.pad_owner is not None and not self.controls.pad_owner.valid():
            with stock_shortcut_inspection(root=self.root):
                self.controls.close_pad()
        if (
            self.active is not None
            and self.active.child is not None
            and self.active.child.poll() is not None
        ):
            with stock_shortcut_inspection(root=self.root):
                self._stop()
            message = "Stock shortcut generation exited unexpectedly"
            raise RuntimeError(message)
        try:
            connection, _address = self.listener.accept()
        except (BlockingIOError, ConnectionAbortedError, ConnectionResetError):
            return
        with connection:
            connection.settimeout(1)
            try:
                peer = admit_client(connection, self.uid, self.gid)
            except (PermissionError, ProcessLookupError, FileNotFoundError):
                return
            try:
                try:
                    request = packet(connection)
                except (
                    ValueError,
                    RuntimeError,
                    TimeoutError,
                    BrokenPipeError,
                    ConnectionResetError,
                ):
                    return
                operation = request.get("command")
                if operation not in COMMANDS:
                    try:
                        with stock_shortcut_inspection(root=self.root):
                            response = self._extension(peer, request)
                    except (
                        OSError,
                        ValueError,
                        RuntimeError,
                        subprocess.SubprocessError,
                    ) as error:
                        response = {
                            "ok": False,
                            "command": operation,
                            "error": str(error),
                        }
                    else:
                        response = {**response, "ok": True, "command": operation}
                    with suppress(BrokenPipeError, ConnectionResetError, TimeoutError):
                        send_packet(connection, response)
                    return
                if set(request) != {"command"}:
                    return
                if self.transport is not None:
                    message = "Prepared transport forbids ordinary lifecycle requests"
                    raise PermissionError(message)
                with stock_shortcut_inspection(root=self.root):
                    if not peer.valid():
                        return
                    if operation == "start":
                        self._stop()
                        self.generation += 1
                        self._publish("constructing")
                        self.active = StockShortcutGeneration(
                            root=self.root,
                            uid=self.uid,
                            gid=self.gid,
                            groups=self.groups,
                            env=self.env,
                            final=self.final,
                            compositor=self.compositor,
                            check=self.check,
                            generation=self.generation,
                        )
                        try:
                            self.active.start()
                            self._publish("running")
                        except BaseException:
                            self._stop()
                            raise
                    elif operation == "stop":
                        self._stop()
                    else:
                        self._clear()
                    # The committed result is already published. A missing reply
                    # is not a failure of the session or its SAME final.
                    with suppress(BrokenPipeError, ConnectionResetError, TimeoutError):
                        send_packet(
                            connection,
                            {
                                "ok": True,
                                "operation": operation,
                                "generation": self.generation,
                                "last_stop": self.last_stop,
                                "output": self.active.receipt.get("output")
                                if self.active is not None
                                else "inactive",
                            },
                        )
            finally:
                peer.close()

    def close(self) -> None:
        """Stop the exact generation before the caller stops stock daemon/final."""
        if self.closed:
            return
        self.closed = True
        try:
            with stock_shortcut_inspection(root=self.root):
                errors: list[Exception] = []
                for action in (
                    *((self.transport.close,) if self.transport is not None else ()),
                    self.controls.close_pad,
                    self.stock.close,
                    self._stop,
                    self._clear,
                ):
                    try:
                        action()
                    except Exception as error:  # noqa: BLE001 - attempt every independently owned cleanup.
                        errors.append(error)
                pins = (
                    self.controls.receiver_owner,
                    self.transport.peer if self.transport is not None else None,
                )
                self.controls.receiver_owner = None
                for pin in pins:
                    if pin is not None:
                        try:
                            pin.close()
                        except OSError as error:
                            errors.append(error)
                if errors:
                    msg = "Native input-service cleanup failed"
                    raise ExceptionGroup(msg, errors)
        finally:
            self.listener.close()
            if node_identity(self.path.lstat()) == self.socket_identity:
                self.path.unlink()
