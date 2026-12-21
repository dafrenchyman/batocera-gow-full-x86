"""Own native stock evmapy generations without exposing creation authority to UI.

Only literal stock start/stop/clear requests cross the app credential boundary.
The final hotkey keyboard and its stable transport status are never replaced.
"""

import argparse
import ctypes
import errno
import json
import os
import secrets
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from pathlib import Path

from .input_transport import (
    LIBC,
    EventNode,
    OwnedProcess,
    Source,
    device_identity,
    final_input_descriptors,
    node_identity,
    process_stat,
    sysname,
    verify_application,
)
from .native_diagnostics import stock_shortcut_inspection
from .native_gamepad import SessionGamepad
from .native_keyboard import (
    UdevMonitor,
    open_udev_monitor,
    process_receipt,
    read_ioctl_bits,
)
from .native_ordinary import COMPLETION_TIMEOUT, ROUTE_NAME, load_route
from .native_stock_lifecycle import StockGameLifecycle, command_line, stock_details
from .native_transport_diagnostic import (
    TransportDiagnostic,
    context_file,
    transport_binding,
)
from .resources import RUNTIME_ROOT
from .transport_input_events import PointerButtonObservation
from .udev_input import UdevPublisher

ROOT = Path("/run/gow-full-x86-native")
MAX_PACKET = 65536
START_TIMEOUT = 8.0
STOP_TIMEOUT = COMPLETION_TIMEOUT
COMMANDS = ("start", "stop", "clear")
LAST_STANDARD_FD = 2
PAIR_SIZE = 2
CHORD_REQUEST_SECONDS = 5
CHORD_HOLD_SECONDS = 0.25
CHORD_OBSERVE_SECONDS = 1.0
POINTER_CASE = "stock_context_pointer_button"
POINTER_FINISH_SECONDS = 0.25
_POINTER_SOUTH = 304
_SUITE_EDGE_FIELDS = {"command", "operation", "type", "code", "value"}
_POINTER_EDGE_FIELDS = _SUITE_EDGE_FIELDS | {"observe_pointer"}


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            message = "Duplicate shortcut control field"
            raise ValueError(message)
        result[key] = value
    return result


def packet(channel: socket.socket) -> dict[str, object]:
    """Read one bounded object without accepting truncated datagram prefixes."""
    data, _ancillary, flags, _address = channel.recvmsg(MAX_PACKET)
    if not data or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        message = "Shortcut control packet is absent or oversized"
        raise RuntimeError(message)
    value: object = json.loads(data, object_pairs_hook=_pairs)
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Shortcut control requires an object"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def send_packet(channel: socket.socket, value: Mapping[str, object]) -> None:
    """Send one fixed protocol response, never descriptors or command source."""
    data = json.dumps(dict(value), separators=(",", ":")).encode("ascii")
    if len(data) > MAX_PACKET or channel.send(data) != len(data):
        message = "Shortcut control response exceeds its bound"
        raise RuntimeError(message)


def target_events(value: object) -> dict[str, list[int]]:
    """Validate the two stock target event sets, not an all-keys substitute."""
    if not isinstance(value, dict) or set(value) != {"1", "2"}:
        message = "Stock shortcut target events differ"
        raise ValueError(message)
    result: dict[str, list[int]] = {}
    for key, maximum in (("1", 767), ("2", 15)):
        values: object = value[key]
        if (
            not isinstance(values, list)
            or any(type(item) is not int or not 0 <= item <= maximum for item in values)
            or len(set(values)) != len(values)
        ):
            message = "Stock shortcut target capability set is invalid"
            raise ValueError(message)
        result[key] = sorted(values)
    return result


def output_admitted(
    details: Mapping[str, object],
    node: str,
    configured: Mapping[str, list[int]],
    *,
    ordinary: Mapping[str, object] | None = None,
) -> bool:
    """Require real stock loop membership and a bound route for ordinary output."""
    context, mappings = details.get("context"), details.get("mappings")
    if (
        not isinstance(context, list)
        or len(context) != PAIR_SIZE
        or not isinstance(context[0], str)
        or not isinstance(context[1], dict)
        or not isinstance(mappings, list)
    ):
        message = "Stock shortcut admission or current context is malformed"
        raise ValueError(message)
    matching: list[list[object]] = []
    for mapping in mappings:
        if (
            not isinstance(mapping, list)
            or len(mapping) != PAIR_SIZE
            or not isinstance(mapping[0], list)
            or not mapping[0]
        ):
            message = "Stock shortcut device association is malformed"
            raise ValueError(message)
        if mapping[0][0] == node:
            matching.append(mapping)
    if not matching:
        return False
    if len(matching) != 1:
        message = "Stock shortcut target has ambiguous admission"
        raise RuntimeError(message)
    associations: object = matching[0][1]
    if (
        not isinstance(associations, list)
        or len(associations) != PAIR_SIZE
        or not isinstance(associations[1], dict)
    ):
        message = "Stock shortcut key associations are malformed"
        raise ValueError(message)
    mapped: dict[str, object] = associations[1]
    missing = [
        key for key in configured["1"] if not isinstance(mapped.get(str(key)), str)
    ]
    if (missing or configured["2"]) and (
        ordinary is None
        or ordinary.get("phase") != "running"
        or ordinary.get("node") != node
        or ordinary.get("events") != dict(configured)
    ):
        message = (
            "Configured shortcut output has no implemented ignored-seat delivery: "
            f"unmapped keys={missing}, relative={configured['2']}"
        )
        raise RuntimeError(message)
    # A stock-associated action may intentionally be absent in the CURRENT
    # emulator context. Preserve that stock no-op; never hard-code ES context.
    return True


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


def prepare_shortcut_directory(*, uid: int, gid: int, run: Path = Path("/run")) -> None:
    """Create absent stock working state without adopting or clearing foreign files."""
    descriptor = os.open(
        run, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        info = os.fstat(descriptor)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = (
                "Shortcut working state requires the root-controlled run directory"
            )
            raise RuntimeError(message)
        created = False
        try:
            os.mkdir(path="evmapy", mode=0o700, dir_fd=descriptor)
            created = True
        except FileExistsError:
            pass
        child = os.open(
            path="evmapy",
            flags=os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=descriptor,
        )
        try:
            if created:
                os.fchown(child, uid, gid)
            owned = os.fstat(child)
            if (owned.st_uid, owned.st_gid) != (uid, gid) or owned.st_mode & 0o022:
                message = "Refusing foreign stock shortcut working state"
                raise RuntimeError(message)
        finally:
            os.close(child)
    finally:
        os.close(descriptor)


class PrivateGrant:
    """Own a root-private outer directory and one app-owned temporary alias."""

    def __init__(self, root: Path, uid: int, gid: int) -> None:
        """Allocate only fresh nodes beneath the pinned root runtime directory."""
        self.outer = root / ("shortcut-grant-" + secrets.token_hex(12))
        self.inner = self.outer / "inner"
        self.directory: int | None = None
        self.identity: tuple[int, int, int] | None = None
        self.inner_identity: tuple[int, int] | None = None
        self.closed = False
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            message = "Shortcut grant requires a root-controlled runtime"
            raise RuntimeError(message)
        self.outer.mkdir(mode=0o700)
        self.outer_identity = node_identity(self.outer.lstat())
        try:
            self.inner.mkdir(mode=0o700)
            self.directory = os.open(
                self.inner, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            inner = os.fstat(self.directory)
            self.inner_identity = inner.st_dev, inner.st_ino
            self.mount_id = self._mount_id()
            os.mknod(
                path="uinput",
                mode=stat.S_IFCHR | 0o600,
                device=os.makedev(10, 223),
                dir_fd=self.directory,
            )
            self.identity = node_identity(os.stat("uinput", dir_fd=self.directory))
            os.chown(path="uinput", uid=uid, gid=gid, dir_fd=self.directory)
            os.fchown(self.directory, uid, gid)
            self.validate()
        except BaseException:
            self.close()
            raise

    def _mount_id(self) -> str:
        fields = dict(
            line.split(":", 1)
            for line in Path(f"/proc/self/fdinfo/{self.directory}")
            .read_text()
            .splitlines()
            if ":" in line
        )
        return fields["mnt_id"].strip()

    def validate(self) -> None:
        """Refuse substituted grant directories or node identity."""
        if self.directory is None:
            message = "Shortcut grant directory is closed"
            raise RuntimeError(message)
        info = os.fstat(self.directory)
        if (
            node_identity(self.outer.lstat()) != self.outer_identity
            or (info.st_dev, info.st_ino) != self.inner_identity
            or self._mount_id() != self.mount_id
            or node_identity(os.stat("uinput", dir_fd=self.directory)) != self.identity
        ):
            message = "Shortcut grant identity changed"
            raise RuntimeError(message)

    def revoke(self) -> None:
        """Require the child's unlink, then close the parent's last directory FD."""
        if self.directory is None:
            return
        if os.path.lexists(self.inner / "uinput"):
            message = "Shortcut child did not unlink its temporary grant"
            raise RuntimeError(message)
        os.close(self.directory)
        self.directory = None

    def close(self) -> None:
        """Remove only the exact owned alias and empty pinned directories."""
        if self.closed:
            return
        try:
            if self.inner_identity is not None:
                info = self.inner.lstat()
                if (info.st_dev, info.st_ino) != self.inner_identity:
                    message = "Shortcut grant inner directory was replaced"
                    raise RuntimeError(message)
                os.chown(self.inner, 0, 0, follow_symlinks=False)
                node = self.inner / "uinput"
                if os.path.lexists(node):
                    if (
                        self.identity is None
                        or node_identity(node.lstat()) != self.identity
                    ):
                        message = "Shortcut grant alias was replaced"
                        raise RuntimeError(message)
                    node.unlink()
                self.inner.rmdir()
                self.inner_identity = None
            if node_identity(self.outer.lstat()) != self.outer_identity:
                message = "Shortcut grant outer directory was replaced"
                raise RuntimeError(message)
            self.outer.rmdir()
            self.closed = True
        finally:
            if self.directory is not None:
                os.close(self.directory)
                self.directory = None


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
        self.ordinary_identity: tuple[int, int, int] | None = None
        self.ordinary_payload: bytes | None = None
        self.cleanup_receipt: dict[str, object] = {}
        self.runtime_socket: tuple[int, int, int] | None = None
        self.running = False
        self.completion_token = secrets.randbelow(2**31 - 1) + 1
        self.completion_path = root / f"shortcut-drain-{self.completion_token}.socket"
        self.completion_identity: tuple[int, int, int] | None = None
        self.completion_listener: socket.socket | None = None
        self.completion_peer: socket.socket | None = None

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

    def _target_live(self) -> bool:
        return (
            self.pin is not None
            and self.pin.valid()
            and self.node is not None
            and self.kernel_name is not None
            and device_identity(self.kernel_name)
            == (self.node.path.name, self.node.path.stat().st_rdev)
        )

    def _discover(self) -> None:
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
                self._discover()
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
        self._validate_target()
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

    def _validate_target(self) -> None:  # noqa: C901, PLR0912, PLR0915 - keep independent confinement, actual target and admission refusals explicit.
        if self.pin is None or self.events is None or self.grant is None:
            message = "Shortcut child identity is absent"
            raise RuntimeError(message)
        verify_application(process=self.pin, uid=self.uid, gid=self.gid)
        fields = dict(
            line.split(":", 1)
            for line in Path(f"/proc/{self.pin.pid}/status").read_text().splitlines()
            if ":" in line
        )
        if (
            int(fields["CapBnd"], 16)
            or set(map(int, fields["Groups"].split())) != set(self.groups)
            or Path(f"/proc/{self.pin.pid}/fd").stat().st_uid != 0
        ):
            message = "Shortcut child retains unexpected credentials"
            raise RuntimeError(message)
        for entry in Path(f"/proc/{self.pin.pid}/fd").iterdir():
            info = entry.stat()
            number = int(entry.name)
            if (info.st_dev, info.st_ino) == self.grant.inner_identity:
                message = "Shortcut child retained a temporary grant directory FD"
                raise RuntimeError(message)
            if number > LAST_STANDARD_FD:
                flags = dict(
                    line.split(":", 1)
                    for line in Path(f"/proc/{self.pin.pid}/fdinfo/{number}")
                    .read_text()
                    .splitlines()
                    if ":" in line
                )
                if not int(flags["flags"].strip(), 8) & os.O_CLOEXEC:
                    message = "Shortcut child retained an exec-inheritable descriptor"
                    raise RuntimeError(message)
        if self.receipt.get("creator") is None:
            if (
                any(self.events.values())
                or self.node is not None
                or self.receipt.get("output")
                not in ("inactive-no-output", "action-only")
            ):
                message = "Configured shortcut output has no usable kernel target"
                raise RuntimeError(message)
            return
        configured = any(self.events.values())
        output = self.receipt.get("output")
        if output not in ("usable", "inactive-no-output", "action-only") or (
            (output == "usable") != configured
        ):
            message = "Stock shortcut output disposition is invalid"
            raise RuntimeError(message)
        self._discover()
        if (
            self.node is None
            or self.reader is None
            or self.receipt.get("creator") != self.creator
            or self.receipt.get("sysname") != self.kernel_name
            or self.receipt.get("node") != str(self.node.path)
            or self.receipt.get("devt") != self.node.path.stat().st_rdev
        ):
            message = "Stock UInput returned a foreign or missing shortcut target"
            raise RuntimeError(message)
        keys, relative = (
            read_ioctl_bits(descriptor=self.reader, request=0x80804521, size=128),
            read_ioctl_bits(descriptor=self.reader, request=0x80804522, size=128),
        )
        if keys != self.events["1"] or relative != self.events["2"]:
            message = (
                "Kernel shortcut target capabilities differ from the prepared union"
            )
            raise RuntimeError(message)
        info = Path(f"/proc/{self.pin.pid}/fd/{self.creator}").stat()
        if node_identity(info) != self.grant.identity or info.st_nlink != 0:
            message = "Shortcut creator is not the exact deleted temporary alias"
            raise RuntimeError(message)
        if not configured:
            # Retain and inspect the real empty target, but advertise no input
            # class or delivery route. Teardown still owns its creator and node.
            return
        self._publish_ordinary()
        self.publisher = UdevPublisher(
            syspath=Path("/sys/devices/virtual/input")
            / str(self.kernel_name)
            / self.node.path.name,
            node=self.node.path,
            devt=self.node.path.stat().st_rdev,
            valid=self._target_live,
            required_class="ID_INPUT_KEY" if keys else "ID_INPUT_MOUSE",
            _ignored_seat="gow-shortcut-" + str(self.generation),
        )
        self._wait_udev("add")
        deadline = time.monotonic() + STOP_TIMEOUT
        while time.monotonic() < deadline:
            self.guard()
            ordinary = load_route(str(self.node.path), root=self.root)
            if output_admitted(
                self._stock_details(),
                str(self.node.path),
                self.events,
                ordinary=ordinary,
            ):
                self._accept_completion(deadline)
                return
            time.sleep(0.02)
        message = "Stock did not admit the configured shortcut target"
        raise RuntimeError(message)

    def _publish_ordinary(self) -> None:
        """Authorize exactly this validated source before stock sees its ADD."""
        if (
            self.pin is None
            or self.node is None
            or self.events is None
            or self.final.node is None
            or self.final.reader is None
        ):
            msg = "Ordinary route is missing its actual source or final"
            raise RuntimeError(msg)
        final_events = {
            "1": read_ioctl_bits(
                descriptor=self.final.reader, request=0x80804521, size=128
            ),
            "2": read_ioctl_bits(
                descriptor=self.final.reader, request=0x80804522, size=128
            ),
        }
        if final_events["2"] != [0, 1, 8] or any(
            not set(codes) <= set(final_events[kind])
            for kind, codes in self.events.items()
        ):
            msg = "Configured ordinary output is unsupported by the actual SAME final"
            raise RuntimeError(msg)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.completion_listener = listener
        listener.bind(str(self.completion_path))
        self.completion_identity = node_identity(self.completion_path.lstat())
        self.completion_path.chmod(0o660)
        os.chown(self.completion_path, 0, self.gid)
        listener.listen(1)
        value = {
            "schema": 1,
            "phase": "running",
            "generation": self.generation,
            "node": str(self.node.path),
            "node_identity": list(self.node.identity or ()),
            "sysname": self.kernel_name,
            "name": "evmapy",
            "events": self.events,
            "child": process_receipt(self.pin),
            "uid": self.uid,
            "bus_address": self.env["DBUS_SYSTEM_BUS_ADDRESS"],
            "completion": {
                "token": self.completion_token,
                "pid": os.getpid(),
                "start": process_stat(os.getpid())[1],
            },
            "final": {
                "node": str(self.final.node.path),
                "node_identity": list(self.final.node.identity or ()),
                "process": process_receipt(self.final.process),
                "creator_fd": self.final.number,
                "sysname": self.final.sysname,
                "events": final_events,
            },
        }
        payload = json.dumps(value, sort_keys=True).encode("ascii")
        staged = self.root / (".shortcut-ordinary-" + secrets.token_hex(16))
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
                -100, os.fsencode(staged), -100, os.fsencode(self.root / ROUTE_NAME), 1
            ):
                raise OSError(
                    ctypes.get_errno(),
                    "Cannot publish an already-owned ordinary route",
                    str(self.root / ROUTE_NAME),
                )
            self.ordinary_identity = node_identity(os.fstat(descriptor))
            self.ordinary_payload = payload
        finally:
            os.close(descriptor)
            with suppress(FileNotFoundError):
                staged.unlink()

    def _remove_ordinary(self) -> None:
        """Never replace or delete a previous/concurrently modified publication."""
        if self.ordinary_identity is None:
            return
        path = self.root / ROUTE_NAME
        if (
            node_identity(path.stat(follow_symlinks=False)) != self.ordinary_identity
            or path.read_bytes() != self.ordinary_payload
        ):
            msg = "Owned ordinary route publication was replaced"
            raise RuntimeError(msg)
        path.unlink()
        self.ordinary_identity = None
        self.ordinary_payload = None

    def _accept_completion(self, deadline: float) -> None:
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
            self.final.process.pid,
            self.uid,
            self.gid,
        ) or not self.final.process.valid():
            message = "Stock completion peer is not the pinned final daemon"
            raise PermissionError(message)

    def _completion_packet(
        self, channel: socket.socket, deadline: float
    ) -> dict[str, object]:
        if (
            not self._target_live()
            or not self.final.valid()
            or self.final.summary() != self.final_identity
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
            not self._target_live()
            or not self.final.valid()
            or self.final.summary() != self.final_identity
        ):
            message = "Stock completion source or consumer lifetime changed"
            raise RuntimeError(message)
        return value

    def _drain_before_retire(self, deadline: float) -> None:
        """Keep the producer alive through original stock event-handler return."""
        channel, peer = self.channel, self.completion_peer
        if channel is None or peer is None:
            message = "Stock completion channel is absent"
            raise RuntimeError(message)
        if self._completion_packet(channel, deadline) != {
            "phase": "draining",
            "token": self.completion_token,
        }:
            message = "Stock producer did not complete neutralization"
            raise RuntimeError(message)
        expected = {
            "phase": "drained",
            "generation": self.generation,
            "token": self.completion_token,
        }
        if self._completion_packet(peer, deadline) != expected:
            message = "Stock consumer completion belongs to another generation"
            raise RuntimeError(message)
        self.cleanup_receipt["completion"] = expected
        send_packet(channel, {"command": "retire", "token": self.completion_token})

    def _close_completion(self) -> None:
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

    def _wait_udev(self, action: str) -> None:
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

    def _stock_details(self) -> dict[str, object]:
        result = subprocess.run(
            [
                sys.executable,
                "-E",
                "-s",
                "-B",
                "-m",
                "batocera_gow.runtime.native_keyboard",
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
        mappings: object = self._stock_details().get("mappings")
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
                        if self.completion_peer is not None:
                            request["token"] = self.completion_token
                        send_packet(self.channel, request)
                        if self.completion_peer is not None:
                            self._drain_before_retire(deadline)
                    except Exception as error:  # noqa: BLE001 - still reap and close all owned resources on drain failure.
                        errors.append(error)
                        with suppress(OSError):
                            send_packet(
                                self.channel,
                                {"command": "abort", "token": self.completion_token},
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
            attempt(lambda: self._wait_udev("remove"))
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
        attempt(self._remove_ordinary)
        attempt(self._close_completion)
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
            "publication_absent": self.ordinary_identity is None,
            "final_neutral": None if final_keys is None else not final_keys,
        }
        self.cleanup_receipt["final_active_keys"] = final_keys
        if errors:
            message = "Owned shortcut generation cleanup failed"
            raise ExceptionGroup(message, errors)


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
        self.receiver_owner: OwnedProcess | None = None
        self.receiver_binding: dict[str, object] | None = None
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
        self.pad: SessionGamepad | None = None
        self.pad_owner: OwnedProcess | None = None
        self.pointer_observation: PointerButtonObservation | None = None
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
        self._close_pad()

    def _receiver_peer(self, peer: OwnedProcess) -> None:
        """Bind only the exact installed receiver and its live LabWC ancestry."""
        binding = transport_binding(self.diagnostic_env)
        if command_line(peer.pid)[:2] != [
            "/usr/bin/python3",
            str(RUNTIME_ROOT / "transport_probe.py"),
        ] or not Path(f"/proc/{peer.pid}/exe").samefile("/usr/bin/python3"):
            message = "Receiver role requires the installed transport probe"
            raise PermissionError(message)
        if self.receiver_binding is not None and binding != self.receiver_binding:
            message = "Receiver diagnostic binding changed"
            raise PermissionError(message)
        if self.receiver_owner is not None and (
            not self.receiver_owner.valid()
            or (peer.pid, peer.start)
            != (self.receiver_owner.pid, self.receiver_owner.start)
        ):
            message = "Receiver role belongs to another pinned process"
            raise PermissionError(message)
        current = peer.pid
        while current != self.compositor.pid:
            if current <= 1:
                message = "Receiver peer is outside owned LabWC ancestry"
                raise PermissionError(message)
            current, _start = process_stat(current)
        if not peer.valid() or not self.compositor.valid():
            raise ProcessLookupError(peer.pid)
        if self.receiver_owner is None:
            self.receiver_owner = OwnedProcess(peer.pid)
            self.receiver_binding = binding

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

    def _pad_peer(self, peer: OwnedProcess, *, receiver: bool = False) -> None:
        """Keep emulator admission; allow only the separately bound receiver."""
        if receiver and command_line(peer.pid)[:2] == [
            "/usr/bin/python3",
            str(RUNTIME_ROOT / "transport_probe.py"),
        ]:
            self._receiver_peer(peer)
        elif command_line(peer.pid)[:2] != [
            "/usr/bin/python3",
            str(RUNTIME_ROOT / "emulator_probe.py"),
        ] or not Path(f"/proc/{peer.pid}/exe").samefile("/usr/bin/python3"):
            msg = "Fixed suite pad requires the installed emulator probe"
            raise PermissionError(msg)
        if self.pad_owner is not None and (
            not self.pad_owner.valid()
            or self.pad_owner.pid != peer.pid
            or self.pad_owner.start != peer.start
        ):
            msg = "Fixed suite pad belongs to another live probe"
            raise PermissionError(msg)
        current = peer.pid
        while current != self.compositor.pid:
            if current <= 1:
                msg = "Fixed suite pad peer is outside owned LabWC ancestry"
                raise PermissionError(msg)
            current, _start = process_stat(current)

    def _close_pad(self) -> None:
        if self.pointer_observation is not None:
            self.pointer_observation.close()
        try:
            if self.pad is not None:
                pad, self.pad = self.pad, None
                pad.close()
        finally:
            if self.pad_owner is not None:
                self.pad_owner.close()
                self.pad_owner = None

    def _arm_pointer(self, peer: OwnedProcess) -> None:
        """Open the three case-owned inputs before the original Guide write."""
        pad = self.pad
        if not self._pointer_receiver(peer) or self.pad_owner is None or pad is None:
            message = "Pointer observation requires the selected receiver and its pad"
            raise PermissionError(message)
        if self.pointer_observation is not None:
            return
        source, active = pad.source, self.active
        self.pointer_observation = PointerButtonObservation(
            {
                "pad": source.node if source is not None else None,
                "shortcut": active.node if active is not None else None,
                "final": self.final.node,
            }
        )

    def _pointer_receiver(self, peer: OwnedProcess) -> bool:
        return (
            self.diagnostic_env.get("GOW_INPUT_TRIAL_CASE") == POINTER_CASE
            and self.receiver_owner is not None
            and (peer.pid, peer.start)
            == (self.receiver_owner.pid, self.receiver_owner.start)
        )

    def _finish_pointer(self) -> dict[str, object]:
        trace = self.pointer_observation
        if trace is None:
            return {"status": "not-armed"}
        try:
            return {
                "status": "collected",
                "armed": trace.armed,
                "after_action": trace.collect(),
            }
        finally:
            trace.close()

    def _suite_edge(
        self, peer: OwnedProcess, pad: SessionGamepad, request: Mapping[str, object]
    ) -> dict[str, object]:
        observe = (
            request.keys() == _POINTER_EDGE_FIELDS
            and request.get("observe_pointer") is True
        )
        if request.keys() != _SUITE_EDGE_FIELDS and not observe:
            msg = "Invalid fixed suite pad operation"
            raise ValueError(msg)
        kind, code, value = request["type"], request["code"], request["value"]
        if type(kind) is not int or type(code) is not int or type(value) is not int:
            msg = "Fixed suite pad edges require numeric values"
            raise ValueError(msg)
        if observe:
            if (kind, code, value) != (1, pad.definition["guide_code"], 1):
                msg = "Pointer observation must precede the original Guide edge"
                raise ValueError(msg)
            self._arm_pointer(peer)
        trace = self.pointer_observation
        before_release = (
            trace.collect()
            if trace is not None and (kind, code, value) == (1, _POINTER_SOUTH, 0)
            else None
        )
        pad.edges.edge(kind=kind, code=code, value=value)
        state = pad.state()
        if trace is not None and before_release is not None:
            state["pointer_before_release"] = before_release
            state["pointer_armed"] = trace.armed
        return state

    def _suite(  # noqa: C901, PLR0912 - enforce each fixed-pad operation's exact request and current owner.
        self, peer: OwnedProcess, request: Mapping[str, object]
    ) -> dict[str, object]:
        self._pad_peer(peer, receiver=True)
        operation = request.get("operation")
        if operation == "create" and set(request) == {"command", "operation"}:
            if self.pad is not None:
                msg = "Fixed suite pad already exists"
                raise RuntimeError(msg)
            owner = OwnedProcess(peer.pid)
            try:
                self.pad = SessionGamepad(gid=self.gid, root=self.root)
                self.pad_owner = owner
                if not peer.valid():
                    raise ProcessLookupError(peer.pid)  # noqa: TRY301 - close the newly owned pad on peer loss.
                return self.pad.state()
            except BaseException:
                if self.pad_owner is None:
                    owner.close()
                self._close_pad()
                raise
        if self.pad is None:
            msg = "Fixed suite pad is absent"
            raise RuntimeError(msg)
        if operation == "pointer-finish" and set(request) == {"command", "operation"}:
            if not self._pointer_receiver(peer):
                msg = "Pointer observation belongs to the selected receiver"
                raise PermissionError(msg)
            return self._finish_pointer()
        if operation == "edge":
            return self._suite_edge(peer, self.pad, request)
        if set(request) == {"command", "operation"} and operation in (
            "syn",
            "neutral",
            "close",
        ):
            if operation == "syn":
                self.pad.edges.writer.syn()
            elif operation == "neutral":
                self.pad.edges.neutral()
            else:
                self._close_pad()
                return {"phase": "stopped"}
        else:
            msg = "Invalid fixed suite pad operation"
            raise ValueError(msg)
        return self.pad.state()

    def _chord(self, peer: OwnedProcess, action: object) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 - one bounded transaction retains original peer/device/admission, exact events and all cleanup.
        """Observe actual final EV_KEY from ordinary stock controller forwarding."""
        self._pad_peer(peer)
        if action not in ("menu", "exit") or self.pad is None or self.pad.edges.held:
            msg = "Stock chord requires a neutral owned pad and menu/exit"
            raise ValueError(msg)
        if (
            self.stock.emulator is None
            or not self.stock.emulator.valid()
            or self.active is None
        ):
            msg = "Stock chord requires the pinned live emulator and evmapy generation"
            raise PermissionError(msg)
        self.active.guard()
        before, admission_before = self.stock.final_state()
        details = stock_details(self.env, self.final, self.uid)
        context = details["context"]
        if (
            not isinstance(context, list)
            or len(context) != PAIR_SIZE
            or not isinstance(context[1], dict)
        ):
            msg = "Stock chord context shape differs"
            raise ValueError(msg)
        keys = context[1].get(action)
        if type(keys) is int:
            keys = [keys]
        if (
            not isinstance(keys, list)
            or not keys
            or any(type(code) is not int for code in keys)
        ):
            msg = "Stock action is not an actual keyboard chord"
            raise ValueError(msg)
        if self.final.node is None:
            msg = "Final keyboard node disappeared"
            raise RuntimeError(msg)
        modifier_seconds = self.stock.menu_modifier_seconds() if action == "menu" else 0
        if (
            modifier_seconds + CHORD_HOLD_SECONDS + CHORD_OBSERVE_SECONDS
            >= CHORD_REQUEST_SECONDS
        ):
            msg = "Selected hotkey delay exceeds the original chord request bound"
            raise RuntimeError(msg)
        expected = [[1, code, value] for value in (1, 0) for code in keys]
        events: list[list[int]] = []
        event = struct.Struct("llHHi")
        descriptor = self.final.node.open()
        try:
            if read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96):
                msg = "Final keyboard is not neutral before ordinary chord"
                raise RuntimeError(msg)
            guide = self.pad.definition["guide_code"]
            button = 304 if action == "menu" else self.pad.definition["start_code"]
            if type(guide) is not int or type(button) is not int:
                msg = "Invalid fixed suite chord definition"
                raise ValueError(msg)
            try:
                self.pad.edges.edge(kind=1, code=guide, value=1)
                if modifier_seconds:
                    self.pad.edges.writer.syn()
                    time.sleep(modifier_seconds)
                self.pad.edges.edge(kind=1, code=button, value=1)
                self.pad.edges.writer.syn()
                time.sleep(CHORD_HOLD_SECONDS)
            finally:
                self.pad.edges.neutral()
            deadline = time.monotonic() + CHORD_OBSERVE_SECONDS
            while time.monotonic() < deadline:
                if select.select([descriptor], [], [], 0.02)[0]:
                    data = os.read(descriptor, event.size * 64)
                    if len(data) % event.size:
                        msg = "Truncated ordinary final keyboard event"
                        raise RuntimeError(msg)
                    for _seconds, _micros, kind, code, value in event.iter_unpack(data):
                        if kind == 1:
                            events.append([kind, code, value])
                self.check()
            neutral = not read_ioctl_bits(
                descriptor=descriptor, request=0x80604518, size=96
            )
            after, admission_after = self.stock.final_state()
            if (
                events != expected
                or not neutral
                or before != after
                or admission_before != admission_after
            ):
                msg = (
                    "Ordinary controller forwarding lost "
                    "exact-once/final/neutral invariants"
                )
                raise RuntimeError(msg)
            return {
                "status": "passed",
                "action": action,
                "route": "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
                "shortcut_api_used": False,
                "context": context,
                "expected_keys": keys,
                "events": events,
                "neutral": neutral,
                "modifier_seconds": modifier_seconds,
                "device": after,
                "admission": admission_after,
            }
        finally:
            os.close(descriptor)

    def _transport_request(
        self, peer: OwnedProcess, phase: object
    ) -> dict[str, object]:
        self._receiver_peer(peer)
        if not isinstance(phase, str):
            message = "Transport operation must be a literal phase"
            raise ValueError(message)  # noqa: TRY004 - malformed wire values use the existing ValueError refusal boundary; unexpected TypeError remains fatal.
        if phase == "prepare":
            if self.transport is not None:
                error = ValueError("Transport diagnostic cannot be prepared twice")
                self.transport.fail(error)
                raise error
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
        if shortcut is not None and self.receiver_owner is not None:
            self._receiver_peer(peer)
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
            return self._suite(peer, request)
        if operation == "stock-state" and set(request) == {"command"}:
            return self._stock_state(peer)
        if operation == "stock-chord" and set(request) == {"command", "action"}:
            return self._chord(peer, request["action"])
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
        if self.pad_owner is not None and not self.pad_owner.valid():
            with stock_shortcut_inspection(root=self.root):
                self._close_pad()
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
                    self._close_pad,
                    self.stock.close,
                    self._stop,
                    self._clear,
                ):
                    try:
                        action()
                    except Exception as error:  # noqa: BLE001 - attempt every independently owned cleanup.
                        errors.append(error)
                pins = (
                    self.receiver_owner,
                    self.transport.peer if self.transport is not None else None,
                )
                self.receiver_owner = None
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
