"""Own one fresh stock worker generation through ordered release and cleanup."""

import errno
import json
import os
import select
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.devices import (
    UdevMonitor,
    open_udev_monitor,
    read_ioctl_bits,
)
from batocera_gow.runtime.input.ordinary import COMPLETION_TIMEOUT
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import (
    EventNode,
    Source,
    device_identity,
    final_input_descriptors,
    node_identity,
    sysname,
)
from batocera_gow.runtime.resources import RUNTIME_ROOT

from .completion import GenerationRoute
from .grant import PrivateGrant
from .protocol import MAX_PACKET, packet, send_packet, target_events
from .target import admit_target

if TYPE_CHECKING:
    from batocera_gow.runtime.input.udev import UdevPublisher

START_TIMEOUT = 8.0
STOP_TIMEOUT = COMPLETION_TIMEOUT


class StockShortcutGeneration:
    """Own one actual fresh stock Multiplexer, target and private publication."""

    def __init__(  # noqa: PLR0913 - owned lifetime, app identity and immutable dependencies stay explicit.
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
        generation: int,
    ) -> None:
        """Start nothing until the root owner requests this generation explicitly."""
        self.root, self.uid, self.gid = root, uid, gid
        self.groups, self.env = list(groups), dict(env)
        self.final, self.compositor, self.check = final, compositor, check
        self.generation = generation
        self.child: subprocess.Popen[bytes] | None = None
        self.pin: OwnedProcess | None = None
        self.channel: socket.socket | None = None
        self.grant: PrivateGrant | None = None
        self.node: EventNode | None = None
        self.reader: int | None = None
        self.publisher: UdevPublisher | None = None
        self.monitor: UdevMonitor | None = None
        self.kernel_name: str | None = None
        self.creator: int | None = None
        self.events: dict[str, list[int]] | None = None
        self.configuration: list[object] = []
        self.receipt: dict[str, object] = {}
        self.final_identity = final.summary()
        self.closed = False
        self.cleanup_receipt: dict[str, object] = {}
        self.runtime_socket: tuple[int, int, int] | None = None
        self.running = False

        self.route = GenerationRoute(self)

    def guard(self) -> None:
        """Keep all original final and sole-compositor-input guards active."""
        self.check()
        if (
            not self.final.valid()
            or self.final.summary() != self.final_identity
            or not self.compositor.valid()
            or self.final.node is None
            or not final_input_descriptors(
                self.compositor.pid, self.final.node.path.stat()
            )
        ):
            message = "Shortcut generation lost the SAME final input route"
            raise RuntimeError(message)

    def target_live(self) -> bool:
        """Require the original child and kernel event identity to remain live."""
        return (
            self.pin is not None
            and self.pin.valid()
            and self.node is not None
            and self.kernel_name is not None
            and device_identity(self.kernel_name)
            == (self.node.path.name, self.node.path.stat().st_rdev)
        )

    def discover(self) -> None:
        """Pin only the target created through this generation's exact grant."""
        if self.pin is None or self.grant is None or self.node is not None:
            return
        for entry in Path(f"/proc/{self.pin.pid}/fd").iterdir():
            try:
                info = entry.stat()
            except FileNotFoundError:
                continue
            if node_identity(info) != self.grant.identity:
                continue
            descriptor = self.pin.duplicate(int(entry.name))
            try:
                try:
                    kernel_name = sysname(descriptor)
                except OSError as error:
                    if error.errno == errno.ENOENT:
                        # Only genuine pending UI_DEV_CREATE can defer discovery.
                        continue
                    raise
            finally:
                os.close(descriptor)
            event, devt = device_identity(kernel_name)
            self.creator, self.kernel_name = int(entry.name), kernel_name
            self.node = EventNode(Path("/dev/input") / event, devt, self.gid)
            if not self.node.created:
                message = "Shortcut target event node was not independently owned"
                raise RuntimeError(message)
            self.reader = self.node.open()
            return

    def _receive(
        self, deadline: float, *, constructing: bool = False
    ) -> dict[str, object]:
        if self.channel is None or self.child is None:
            message = "Shortcut child channel is absent"
            raise RuntimeError(message)
        while time.monotonic() < deadline:
            self.guard()
            if constructing:
                self.discover()
            if select.select([self.channel], [], [], 0.01)[0]:
                return packet(self.channel)
            if self.child.poll() is not None:
                message = "Stock shortcut constructor exited before completion"
                raise RuntimeError(message)
        message = "Stock shortcut constructor exceeded its deadline"
        raise TimeoutError(message)

    def start(self) -> dict[str, object]:
        """Confine first; publish during the real constructor, then authorize run."""
        self.guard()
        self.monitor = open_udev_monitor()
        self.grant = PrivateGrant(self.root, self.uid, self.gid)
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.channel = parent
        try:
            directory = self.grant.directory
            if directory is None:
                message = "Shortcut constructor grant is absent"
                raise RuntimeError(message)
            self.child = subprocess.Popen(  # noqa: S603 - fixed installed helper and numeric inherited descriptors only.
                [
                    sys.executable,
                    "-E",
                    "-s",
                    "-B",
                    str(RUNTIME_ROOT / "stock_shortcut_worker.py"),
                    str(child.fileno()),
                    str(directory),
                    str(self.uid),
                    str(self.gid),
                    ",".join(map(str, self.groups)),
                ],
                env=self.env,
                pass_fds=(child.fileno(), directory),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                start_new_session=True,
            )
            self.pin = OwnedProcess(self.child.pid)
        finally:
            child.close()
        deadline = time.monotonic() + START_TIMEOUT
        if self._receive(deadline) != {"phase": "constructing"}:
            message = "Stock shortcut child did not confine before construction"
            raise RuntimeError(message)
        creating = self._receive(deadline)
        if creating.get("phase") != "creating" or creating.get("name") != "evmapy":
            message = "Stock shortcut factory invocation differs"
            raise RuntimeError(message)
        self.events = target_events(creating.get("events"))
        constructed = self._receive(deadline, constructing=True)
        if constructed.get("phase") != "constructed":
            message = "Stock shortcut constructor did not complete"
            raise RuntimeError(message)
        self.receipt = constructed
        config = constructed.get("configuration")
        if not isinstance(config, list):
            message = "Prepared shortcut configuration identity is absent"
            raise TypeError(message)
        self.configuration = config
        if (
            constructed.get("events") != self.events
            or constructed.get("grant_absent") is not True
            or constructed.get("all_cloexec") is not True
        ):
            message = "Shortcut target or post-constructor grant closure differs"
            raise RuntimeError(message)
        self.grant.revoke()
        admit_target(self)
        self.grant.close()
        self.guard()
        send_packet(self.channel, {"command": "run"})
        if self._receive(deadline) != {"phase": "running"}:
            message = "Stock shortcut event loop did not start"
            raise RuntimeError(message)
        self.running = True
        socket_path = Path("/var/run/evmapy/evmapy.socket")
        if socket_path.exists():
            self.runtime_socket = node_identity(socket_path.lstat())
        return self.state()

    def state(self) -> dict[str, object]:
        """Publish dynamic shortcut ownership separately from stable final status."""
        if self.pin is None or self.grant is None:
            message = "Shortcut generation ownership is absent"
            raise RuntimeError(message)
        return {
            "schema": 1,
            "generation": self.generation,
            "phase": "running",
            "uid": self.uid,
            "gid": self.gid,
            "child": process_receipt(self.pin),
            "creator": self.creator,
            "grant_identity": list(self.grant.identity or ()),
            "grant_path": str(self.grant.inner / "uinput"),
            "sysname": self.kernel_name,
            "event": str(self.node.path) if self.node is not None else None,
            "devt": self.node.path.stat().st_rdev if self.node is not None else None,
            "node_identity": list(self.node.identity or ())
            if self.node is not None
            else None,
            "events": self.events,
            "output": self.receipt.get("output"),
            "configuration": self.configuration,
        }

    def wait_udev(self, action: str) -> None:
        """Wait within the original bound for this target's private notification."""
        deadline = time.monotonic() + STOP_TIMEOUT
        while self.monitor is not None and time.monotonic() < deadline:
            event = self.monitor.poll(timeout=0.05)
            if (
                self.node is not None
                and getattr(event, "action", None) == action
                and getattr(event, "device_node", None) == str(self.node.path)
            ):
                return
        message = "Shortcut target private udev notification is absent"
        raise RuntimeError(message)

    def stock_details(self) -> dict[str, object]:
        """Read bounded live mapping details from the original final daemon."""
        result = subprocess.run(
            [
                sys.executable,
                "-E",
                "-s",
                "-B",
                "-m",
                "batocera_gow.runtime.input.bus",
                "details",
            ],
            env=self.env,
            cwd=RUNTIME_ROOT,
            capture_output=True,
            timeout=3,
            check=True,
        )
        if len(result.stdout) > MAX_PACKET:
            message = "Shortcut cleanup mapping observation exceeded its bound"
            raise RuntimeError(message)
        details: object = json.loads(result.stdout)
        if (
            not isinstance(details, dict)
            or details.get("pid") != self.final.process.pid
            or details.get("uid") != self.uid
        ):
            message = "Shortcut cleanup stock service owner changed"
            raise RuntimeError(message)
        return {str(key): value for key, value in details.items()}

    def _mapping_absent(self) -> bool:
        if self.node is None:
            return True
        mappings: object = self.stock_details().get("mappings")
        if not isinstance(mappings, list):
            message = "Shortcut cleanup stock mappings are absent"
            raise TypeError(message)
        return not any(
            isinstance(item, list)
            and item
            and isinstance(item[0], list)
            and item[0]
            and item[0][0] == str(self.node.path)
            for item in mappings
        )

    def close(self, *, fatal: bool = False) -> None:  # noqa: C901, PLR0915 - attempt every independently owned teardown, retaining all failures.
        """Revoke/reap/remove regardless of any input lease or valid frontend."""
        if self.closed:
            return
        self.closed = True
        errors: list[Exception] = []
        self.cleanup_receipt = {
            "pid": self.child.pid if self.child is not None else None,
            "start": self.pin.start if self.pin is not None else None,
            "returncode": None,
            "forced_kill": False,
            "cleanup": {},
        }

        def attempt(action: Callable[[], object]) -> None:
            try:
                action()
            except Exception as error:  # noqa: BLE001 - aggregate after attempting every owned resource.
                errors.append(error)

        def reap() -> None:
            if self.child is None:
                return
            # The fixed helper is a fresh session/group leader; commands belong
            # to that same owned group, never a name/UID-wide kill operation.
            deadline = time.monotonic() + STOP_TIMEOUT
            if not fatal:
                if self.running and self.channel is not None:
                    try:
                        request: dict[str, object] = {"command": "stop"}
                        if self.route.completion_peer is not None:
                            request["token"] = self.route.completion_token
                        send_packet(self.channel, request)
                        if self.route.completion_peer is not None:
                            self.route.drain_before_retire(deadline)
                    except Exception as error:  # noqa: BLE001 - still reap and close all owned resources on drain failure.
                        errors.append(error)
                        with suppress(OSError):
                            send_packet(
                                self.channel,
                                {
                                    "command": "abort",
                                    "token": self.route.completion_token,
                                },
                            )
                else:
                    with suppress(ProcessLookupError):
                        os.killpg(self.child.pid, signal.SIGTERM)
            try:
                status = self.child.wait(timeout=max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                self.cleanup_receipt["forced_kill"] = True
                if self.pin is not None:
                    self.pin.send(signal.SIGKILL)
                self.cleanup_receipt["returncode"] = self.child.wait(
                    timeout=STOP_TIMEOUT
                )
                message = "Stock shortcut child required forced teardown"
                raise RuntimeError(message) from None
            self.cleanup_receipt["returncode"] = status
            if status != (-signal.SIGKILL if fatal else 0):
                message = "Stock shortcut child did not complete ordered cleanup"
                raise RuntimeError(message)

        def commands() -> None:
            if self.child is None:
                return
            with suppress(ProcessLookupError):
                os.killpg(self.child.pid, signal.SIGKILL)
            if os.getpid() == 1:
                deadline = time.monotonic() + STOP_TIMEOUT
                while True:
                    try:
                        process, _status = os.waitpid(-self.child.pid, os.WNOHANG)
                    except ChildProcessError:
                        break
                    if process:
                        continue
                    if time.monotonic() >= deadline:
                        message = "Owned shortcut commands were not reaped"
                        raise RuntimeError(message)
                    time.sleep(0.01)

        attempt(reap)
        if fatal and self.runtime_socket is not None:

            def remove_socket() -> None:
                path = Path("/var/run/evmapy/evmapy.socket")
                if node_identity(path.lstat()) != self.runtime_socket:
                    message = "Fatal shortcut control socket was replaced"
                    raise RuntimeError(message)
                path.unlink()

            attempt(remove_socket)
        attempt(commands)
        if self.publisher is not None:
            attempt(self.publisher.close)
            attempt(lambda: self.wait_udev("remove"))
        if self.node is not None:
            node = self.node

            def mapping_absence() -> None:
                deadline = time.monotonic() + STOP_TIMEOUT
                while time.monotonic() < deadline:
                    if self._mapping_absent():
                        return
                    time.sleep(0.02)
                message = (
                    "Withdrawn shortcut target remains admitted by stock hotkeygen"
                )
                raise RuntimeError(message)

            attempt(mapping_absence)
            attempt(self.node.close)

            def absence() -> None:
                if node.identity is None:
                    message = "Shortcut target node identity was lost during cleanup"
                    raise RuntimeError(message)
                devt = node.identity[2]
                metadata = (
                    Path("/run/udev/data") / f"c{os.major(devt)}:{os.minor(devt)}"
                )
                if (
                    os.path.lexists(node.path)
                    or Path(
                        "/sys/devices/virtual/input", str(self.kernel_name)
                    ).exists()
                    or os.path.lexists(metadata)
                ):
                    message = (
                        "Shortcut target kernel, metadata or node cleanup is incomplete"
                    )
                    raise RuntimeError(message)

            attempt(absence)
        attempt(self.route.remove_ordinary)
        attempt(self.route.close_completion)
        if self.reader is not None:
            reader = self.reader
            attempt(lambda: os.close(reader))
            self.reader = None
        if self.channel is not None:
            attempt(self.channel.close)
            self.channel = None
        if self.pin is not None:
            attempt(self.pin.close)
            self.pin = None
        if self.grant is not None:
            attempt(self.grant.close)

        final_keys: list[int] | None = None

        def final_neutral() -> None:
            nonlocal final_keys
            if not self.final.valid() or self.final.summary() != self.final_identity:
                message = "SAME final disappeared before shortcut cleanup"
                raise RuntimeError(message)
            deadline = time.monotonic() + STOP_TIMEOUT
            while self.final.reader is not None:
                final_keys = read_ioctl_bits(
                    descriptor=self.final.reader, request=0x80804518, size=128
                )
                if not final_keys:
                    return
                if time.monotonic() >= deadline:
                    message = "SAME final remained held after shortcut withdrawal"
                    raise RuntimeError(message)
                time.sleep(0.01)

        def socket_absent() -> None:
            if os.path.lexists("/var/run/evmapy/evmapy.socket"):
                message = "Owned shortcut control socket cleanup is incomplete"
                raise RuntimeError(message)

        attempt(socket_absent)
        attempt(final_neutral)
        cleanup_node = self.node
        metadata = (
            Path("/run/udev/data")
            / (
                f"c{os.major(cleanup_node.identity[2])}:"
                f"{os.minor(cleanup_node.identity[2])}"
            )
            if cleanup_node is not None and cleanup_node.identity is not None
            else None
        )
        self.cleanup_receipt["cleanup"] = {
            "node_absent": cleanup_node is None
            or not os.path.lexists(cleanup_node.path),
            "sysfs_absent": self.kernel_name is None
            or not Path("/sys/devices/virtual/input", self.kernel_name).exists(),
            "metadata_absent": metadata is None or not os.path.lexists(metadata),
            "socket_absent": not os.path.lexists("/var/run/evmapy/evmapy.socket"),
            "publication_absent": self.route.ordinary_identity is None,
            "final_neutral": None if final_keys is None else not final_keys,
        }
        self.cleanup_receipt["final_active_keys"] = final_keys
        if errors:
            message = "Owned shortcut generation cleanup failed"
            raise ExceptionGroup(message, errors)
