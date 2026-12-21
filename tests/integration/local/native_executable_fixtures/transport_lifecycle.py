"""Run the production finite diagnostic over real Unix peers and owned resources.

Only stock processes, kernel input syscalls and udev notifications are modeled.
The service, generation constructor/cleanup and all eight diagnostic steps remain
production code. Ordinary files/pipes stand for devices, never native acceptance.
"""

import base64
import errno
import fcntl
import io
import json
import os
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from contextlib import ExitStack, closing, redirect_stderr, suppress
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import BinaryIO, override

import pytest

from batocera_gow.runtime import input_transport as broker_module
from batocera_gow.runtime import labwc_session, stock_hotkeys
from batocera_gow.runtime import legacy_input as supervisor
from batocera_gow.runtime import native_keyboard as keyboard
from batocera_gow.runtime import native_stock_lifecycle as stock
from batocera_gow.runtime import native_transport_diagnostic as diagnostic
from batocera_gow.runtime import stock_shortcut_service as shortcut
from batocera_gow.runtime import udev_input as udev_module
from batocera_gow.runtime.input_transport import (
    EventNode,
    OwnedProcess,
    Source,
    node_identity,
)
from batocera_gow.runtime.native_gamepad import SessionGamepad
from batocera_gow.runtime.selection import LEGACY_SELECTION
from batocera_gow.runtime.stock_hotkeys import confine_service, connect_completion
from batocera_gow.runtime.udev_input import OwnedRecord, UdevPublisher
from tests.integration.local import shortcut_stock_fixture as stock_model
from tests.integration.local.native_executable_fixtures.shortcut_control import (
    ProtocolKernel,
)
from tests.integration.local.native_executable_fixtures.transport_admission import (
    KernelPad,
    install_peer,
    legacy_dispatch_command,
)

MODULE = "tests.integration.local.native_executable_fixtures.transport_lifecycle"
EVENT = struct.Struct("llHHi")
CASES = [
    "normal-native-initial",
    "normal-x11-active",
    "normal-native-return",
    "hold-source",
    "remove-source",
    "hold-final",
    "remove-final",
    "complete",
]

type FilePath = str | bytes | os.PathLike[str] | os.PathLike[bytes]


@dataclass
class Device:
    """Keep independently observable backing inodes, creators and event readers."""

    number: int
    backing: Path
    sysfs: Path
    creator: tuple[int, int] | None = None
    node_info: os.stat_result | None = None
    process: "subprocess.Popen[bytes] | BorrowedChild | None" = None
    created: bool = False
    removed: bool = False
    held: list[int] = field(default_factory=list)
    writers: list[int] = field(default_factory=list)

    @property
    def name(self) -> str:
        """Return this model's fixed kernel name."""
        return "input" + str(self.number)

    @property
    def event(self) -> Path:
        """Use the production literal event-node namespace."""
        return Path("/dev/input/event" + str(self.number))

    @property
    def devt(self) -> int:
        """Encode the independent modeled Linux input device number."""
        return os.makedev(13, self.number)


class Kernel(ProtocolKernel):
    """Model evdev/udev at real FD, inode, child-process and packet boundaries."""

    def __init__(self, root: Path, mode: str) -> None:
        """Keep real filesystem observations outside modeled kernel fields."""
        super().__init__(root / "stock")
        self.root, self.mode = root, mode
        self.real_fstat, self.real_read = os.fstat, os.read
        self.real_open, self.real_unlink = os.open, os.unlink
        self.source = Device(91, self.directory / "reader", root / "kernel/input91")
        self.real_mknod = os.mknod
        self.final = Device(92, root / "event92", root / "kernel/input92")
        self.pointer_pad: Device | None = None
        self.devices: tuple[Device, ...] = (self.source, self.final)
        self.extra = root / "extra-input"
        self.extra.write_bytes(b"foreign modeled input")
        self.extra.chmod(0o644)
        self.metadata = root / "metadata"
        self.metadata.mkdir()
        self.streams: dict[tuple[int, int], Device] = {}
        self.readers: list[int] = []
        self.reader_identities: dict[int, tuple[int, int]] = {}
        self.all_writers: list[int] = []
        self.trace: list[list[int]] = []
        self.udev_events: list[SimpleNamespace] = []
        self.retainer: subprocess.Popen[bytes] | None = None
        self.pad_held: set[int] = set()
        self.display: socket.socket | None = None
        self.compositor_pid: int | None = None
        self.observation_delayed = False
        self.updating = False
        self.announced_routes: set[bytes] = set()
        self.final.backing.write_bytes(b"final event node")

    def physical_identity(self, info: os.stat_result) -> tuple[int, int]:
        """Read the physical backing identity used across fixture cleanup."""
        return info.st_dev, info.st_ino

    def _creator_copies(self, device: Device) -> bool:
        if device.creator is None:
            return False
        for entry in Path("/proc/self/fd").iterdir():
            try:
                if (
                    self.physical_identity(self.real_fstat(int(entry.name)))
                    == device.creator
                ):
                    return True
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
        return self.retainer is not None and self.retainer.poll() is None

    def update(self) -> None:
        """A device disappears only after real creator death and every copy closes."""
        if self.updating:
            return
        self.updating = True
        try:
            for device in self.devices:
                live = device.process is not None and device.process.poll() is None
                if (
                    device.created
                    and not device.removed
                    and not live
                    and not self._creator_copies(device)
                ):
                    device.removed = True
                    if device.sysfs.exists():
                        shutil.rmtree(device.sysfs)
                    if device is self.source and self.source.held:
                        self.emit(self.source, 139, 0)
                        if self.mode != "stuck-source":
                            self.emit(self.final, 57, 0)
                            if self.mode == "duplicate-source-release":
                                self.emit(self.final, 57, 0)
                    if device is self.final:
                        self.final.held.clear()
                        if self.display is not None:
                            shortcut.send_packet(
                                self.display,
                                {
                                    "remove": True,
                                    "extra": self.mode == "extra-final-fd",
                                },
                            )
        finally:
            self.updating = False

    def emit(self, device: Device, code: int, value: int) -> None:
        """Write actual input_event bytes from the independent stock/kernel model."""
        device.held = [code] if value else []
        data = EVENT.pack(0, 0, 1, code, value)
        self._send_event(device, data)

    @staticmethod
    def _send_event(device: Device, data: bytes) -> None:
        for descriptor in device.writers:
            with suppress(BrokenPipeError):
                os.write(descriptor, data)

    def edge(self, kind: int, code: int, value: int) -> None:
        """Model the fixed stock Guide+B binding, not a requested phase result."""
        self.trace.append([kind, code, value])
        if self.pointer_pad is not None:
            self.emit(self.pointer_pad, code, value)
        if value:
            self.pad_held.add(code)
        else:
            self.pad_held.discard(code)
        if code == 304 and 316 in self.pad_held and not self.source.removed:
            self.emit(self.source, 139, value)
            self.emit(self.final, 57 if self.pointer_pad is None else 272, value)
            if self.mode == "duplicate-normal" and value:
                self.emit(self.final, 57, value)

    def commit_pointer(self) -> None:
        """Commit the modeled kernel's frames only on the original SYN request."""
        if self.pointer_pad is not None:
            for device in self.devices:
                self._send_event(device, EVENT.pack(0, 10, 0, 0, 0))

    def stream(self, device: Device) -> int:
        """Create one real nonblocking event stream for the modeled device."""
        reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        self.streams[self.physical_identity(self.real_fstat(reader))] = device
        self.readers.append(reader)
        self.reader_identities[reader] = self.physical_identity(self.real_fstat(reader))
        self.all_writers.append(writer)
        device.writers.append(writer)
        return reader

    def _map(self, path: FilePath) -> FilePath:
        text = os.fsdecode(path)
        for device in self.devices:
            paths = {
                str(device.event): device.backing,
                "/sys/devices/virtual/input/" + device.name: device.sysfs,
                "/sys/class/input/" + device.name: device.sysfs,
                "/sys/class/input/"
                + device.name
                + "/"
                + device.event.name: device.sysfs / device.event.name,
                "/run/udev/data/c13:" + str(device.number): self.metadata
                / ("c13:" + str(device.number)),
            }
            if text in paths:
                return paths[text]
        return {
            "/var/run/evmapy/evmapy.socket": self.directory / "evmapy.socket",
            "/var/run/hotkeygen.state": self.root / "context",
        }.get(text, path)

    def _info(self, info: os.stat_result) -> os.stat_result:
        physical = self.physical_identity(info)
        for device in self.devices:
            if physical == device.creator:
                values = list(info)
                values[0] = stat.S_IFCHR | 0o600
                return os.stat_result(values, {"st_rdev": os.makedev(10, 223)})
            if physical in self.streams and self.streams[physical] is device:
                backing = device.node_info
                if backing is None:
                    message = "Modeled event stream has no pinned node identity"
                    raise RuntimeError(message)
                values = list(backing)
                values[0] = stat.S_IFCHR | 0o660
                return os.stat_result(values, {"st_rdev": device.devt})
            try:
                backing = self.real_stat(device.backing)
            except FileNotFoundError:
                continue
            device.node_info = backing
            if physical == self.physical_identity(backing):
                values = list(info)
                values[0] = stat.S_IFCHR | 0o660
                return os.stat_result(values, {"st_rdev": device.devt})
        if physical == self.physical_identity(self.real_stat(self.extra)):
            values = list(info)
            values[0] = stat.S_IFCHR | 0o660
            return os.stat_result(values, {"st_rdev": os.makedev(13, 93)})
        return info

    @override
    def stat(
        self,
        path: FilePath | int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        """Preserve real ownership/inodes and model only kernel device fields."""
        self.update()
        if (
            self.final.removed
            and not self.observation_delayed
            and self.mode in ("delayed-final-observation", "late-final-observation")
            and not isinstance(path, int)
            and os.fsdecode(path).startswith(f"/proc/{self.compositor_pid}/fd/")
        ):
            self.observation_delayed = True
            # Delay the external FD-stat syscall, not its real result or clock.
            time.sleep(2.05 if self.mode == "late-final-observation" else 0.05)
        mapped = path if isinstance(path, int) else self._map(path)
        return self._info(
            self.real_stat(mapped, dir_fd=dir_fd, follow_symlinks=follow_symlinks)
        )

    def lstat(self, path: FilePath, *, dir_fd: int | None = None) -> os.stat_result:
        """Retain real no-follow link semantics at the input-node boundary."""
        return self.stat(path, dir_fd=dir_fd, follow_symlinks=False)

    def fstat(self, descriptor: int) -> os.stat_result:
        """Corroborate a real open FD before supplying modeled kernel fields."""
        self.update()
        return self._info(self.real_fstat(descriptor))

    def open(
        self,
        path: FilePath,
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        """Open the actual owned backing inode for fixed external paths."""
        return self.real_open(self._map(path), flags, mode, dir_fd=dir_fd)

    def unlink(self, path: FilePath, *, dir_fd: int | None = None) -> None:
        """Apply production unlink ownership checks to actual backing files."""
        self.real_unlink(self._map(path), dir_fd=dir_fd)

    @override
    def mknod(self, *, path: str, mode: int, device: int, dir_fd: int) -> None:
        """Let the existing grant model allocate its actual deleted creator."""
        super().mknod(path=path, mode=mode, device=device, dir_fd=dir_fd)
        self.source.creator = self.grant

    def sysname(self, descriptor: int) -> str:
        """Identify only actual creator inodes retained by a pinned process."""
        physical = self.physical_identity(self.real_fstat(descriptor))
        for device in self.devices:
            if physical == device.creator:
                if not device.created:
                    device.created = True
                    device.sysfs.mkdir(parents=True)
                    (device.sysfs / device.event.name).mkdir()
                return device.name
        message = "Descriptor is not a modeled creator"
        raise OSError(errno.ENOTTY, message)

    def device_identity(self, name: str) -> tuple[str, int]:
        """Model sysfs identity only while at least one actual creator survives."""
        self.update()
        device = next((item for item in self.devices if item.name == name), None)
        if device is None or device.removed:
            raise FileNotFoundError(name)
        return device.event.name, device.devt

    def bits(self, descriptor: int, request: int, size: int) -> list[int]:
        """Return independent capability/held state for a real input stream."""
        del size
        self.update()
        device = self.streams[self.physical_identity(self.real_fstat(descriptor))]
        if request == 0x80804521:
            return [139] if device is self.source else [57, 139]
        if request == 0x80804522:
            return [] if device is self.source else [0, 1, 8]
        return list(device.held)

    def read(self, descriptor: int, size: int) -> bytes:
        """Read actual event bytes; model ENODEV only after true creator closure."""
        self.update()
        physical = self.physical_identity(self.real_fstat(descriptor))
        device = self.streams.get(physical)
        try:
            return self.real_read(descriptor, size)
        except BlockingIOError:
            if (
                device is not None
                and device.removed
                and not (self.mode == "missing-enodev" and device is self.source)
            ):
                message = "Modeled evdev device disconnected"
                raise OSError(errno.ENODEV, message) from None
            raise

    def details(self) -> dict[str, object]:
        """Report stock's external bus view from real process/publication state."""
        self.update()
        route_path = self.root / "shortcut-ordinary.json"
        if route_path.exists():
            payload = route_path.read_bytes()
            if payload not in self.announced_routes:
                consumer = self.final.process
                if (
                    consumer is None
                    or consumer.stdin is None
                    or consumer.stdout is None
                ):
                    message = "Owned final completion consumer is absent"
                    raise RuntimeError(message)
                consumer.stdin.write(
                    json.dumps(
                        {"root": str(self.root), "route": json.loads(payload)}
                    ).encode()
                    + b"\n"
                )
                consumer.stdin.flush()
                if (
                    not select.select([consumer.stdout], [], [], 3)[0]
                    or consumer.stdout.readline() != b"connected\n"
                ):
                    message = "Owned final completion consumer did not connect"
                    raise RuntimeError(message)
                self.announced_routes.add(payload)
        return {
            "pid": self.final.process.pid if self.final.process else None,
            "uid": 1000,
            "context": ["emulationstation", {"menu": 57}],
            "mappings": [[[str(self.source.event)], ["stock", {"139": "menu"}]]]
            if self.source.created
            and not self.source.removed
            and (self.metadata / "c13:91").exists()
            else [],
        }

    def monitor(self) -> object:
        """Observe queued external ADD/REMOVE publications, never requested phases."""
        kernel = self

        class Monitor:
            def poll(self, timeout: float = 0) -> object:
                del timeout
                return kernel.udev_events.pop(0) if kernel.udev_events else None

        return Monitor()

    def node_type(self) -> type[EventNode]:
        """Replace kernel construction/open only; retain production inode cleanup."""
        kernel = self

        class Node(EventNode):
            def __init__(self, path: Path, devt: int, gid: int) -> None:
                """Initialize production ownership against the real modeled backing."""
                device = next(item for item in kernel.devices if item.event == path)
                if devt != device.devt:
                    raise ValueError(devt)
                if device.backing.parent == kernel.directory:
                    # Stock configuration stays app-owned; device names do not.
                    nodes = kernel.root / "input-nodes"
                    nodes.mkdir(mode=0o755, exist_ok=True)
                    backing = nodes / path.name
                    os.link(device.backing, backing, follow_symlinks=False)
                    device.backing = backing
                os.chown(device.backing, 0, gid, follow_symlinks=False)
                device.backing.chmod(0o660)
                # Model the kernel node only. Production init still pins/checks it.
                with pytest.MonkeyPatch.context() as patches:
                    patches.setattr(os, "mknod", kernel.real_mknod)
                    super().__init__(path=device.backing, devt=devt, gid=gid)
                self.path = path
                self.created = True
                self.device = device

            @override
            def open(self) -> int:
                """Create an independent real pipe-backed kernel reader."""
                return kernel.stream(self.device)

        return Node

    def publisher_type(self) -> type[UdevPublisher]:
        """Model udev around production root-owned record creation and removal."""
        kernel = self

        class Publisher(UdevPublisher):
            def __init__(
                self,
                *,
                syspath: Path,
                node: Path,
                devt: int,
                valid: Callable[[], bool],
                required_class: str,
                _ignored_seat: str | None = None,
            ) -> None:
                """Run production init using only modeled classifier/publication I/O."""
                del _ignored_seat
                if required_class != "ID_INPUT_KEY" or not valid():
                    message = "Modeled kernel source is not available for publication"
                    raise RuntimeError(message)
                self.node = node

                def classify(
                    args: list[str], **_kwargs: object
                ) -> subprocess.CompletedProcess[str]:
                    return subprocess.CompletedProcess(
                        args=args,
                        returncode=0,
                        stdout="ID_INPUT=1\nID_INPUT_KEY=1\n",
                        stderr="",
                    )

                def record(directory: str, name: str, content: bytes) -> OwnedRecord:
                    del directory
                    return OwnedRecord(
                        directory=kernel.metadata, name=name, content=content
                    )

                with pytest.MonkeyPatch.context() as patches:
                    patches.setattr(
                        udev_module, "subprocess", SimpleNamespace(run=classify)
                    )
                    patches.setattr(udev_module, "OwnedRecord", record)
                    super().__init__(
                        syspath=syspath,
                        node=node,
                        devt=devt,
                        valid=valid,
                        required_class=required_class,
                    )

            @override
            def notify(self, action: str, *, timeout: float = 5.0) -> None:
                """Observe real publication before announcing the modeled event."""
                del timeout
                kernel.udev_events.append(
                    SimpleNamespace(action=action, device_node=str(self.node))
                )

            @override
            def close(self) -> None:
                """Withdraw the actual owned record before modeled REMOVE."""
                if self.record is not None:
                    self.record.close()
                    self.record = None
                    kernel.udev_events.append(
                        SimpleNamespace(action="remove", device_node=str(self.node))
                    )

        return Publisher

    def pad_type(self) -> type[SessionGamepad]:
        """Retain real pad allocation/edges and model only stock forwarding."""
        kernel = self

        class Pad(KernelPad):
            def __init__(self, *, gid: int, root: Path) -> None:
                super().__init__(gid=gid, root=root)
                self.source = None
                if kernel.mode == "pointer-observation":
                    device = Device(90, self.path, root / "kernel/input90")
                    kernel.pointer_pad = device
                    kernel.devices = (*kernel.devices, device)
                    source = object.__new__(Source)
                    source.node = kernel.node_type()(device.event, device.devt, gid)
                    self.source = source
                    self.identity = node_identity(os.fstat(self.descriptor))

            @override
            def write(self, etype: int, code: int, value: int, /) -> None:
                super().write(etype, code, value)
                kernel.edge(etype, code, value)

            @override
            def syn(self) -> None:
                super().syn()
                kernel.commit_pointer()

        return Pad


class Final(Source):
    """Replace initial kernel construction only; use production Source cleanup."""

    def __init__(
        self, kernel: Kernel, process: OwnedProcess, creator: int, number: int
    ) -> None:
        """Initialize production Source ownership before modeled acquisition."""
        self.kernel = kernel
        super().__init__(
            process=process,
            creator=(number, creator),
            name="input92",
            gid=1000,
            publish_shortcuts=False,
        )

    @override
    def acquire(self, gid: int, *, suite: bool, publish_shortcuts: bool) -> None:
        """Model kernel construction under Source's real initialization cleanup."""
        del suite, publish_shortcuts
        self.name, self.final, self.devt = "batocera hotkeys", True, os.makedev(13, 92)
        self.node = self.kernel.node_type()(Path("/dev/input/event92"), self.devt, gid)
        self.reader = self.node.open()
        self.udev = self.kernel.publisher_type()(
            syspath=self.kernel.final.sysfs,
            node=self.node.path,
            devt=self.devt,
            valid=self.valid,
            required_class="ID_INPUT_KEY",
        )

    @override
    def valid(self) -> bool:
        """Pin the actual creator process and kernel lifetime independently."""
        self.kernel.update()
        return (
            self.creator is not None
            and self.process.valid()
            and not self.kernel.final.removed
        )


class Processes:
    """Translate only installed stock CLI/helper subprocesses to owned fixtures."""

    DEVNULL = subprocess.DEVNULL
    TimeoutExpired = subprocess.TimeoutExpired
    SubprocessError = subprocess.SubprocessError

    def __init__(self, kernel: Kernel) -> None:
        """Track every actual owned stock helper and diagnostic API child."""
        self.kernel = kernel
        self.children: list[subprocess.Popen[bytes]] = []
        self.api_creator: int | None = None
        self.api_command: tuple[str, ...] = (sys.executable, "-m", MODULE)

    def Popen(  # noqa: N802, PLR0913 - exact external subprocess boundary.
        self,
        args: list[str],
        *,
        env: Mapping[str, str],
        stdin: int,
        stdout: int,
        pass_fds: tuple[int, ...] = (),
        start_new_session: bool = False,
        stderr: int | None = None,
    ) -> subprocess.Popen[bytes]:
        """Retain real child ownership at installed stock executable boundaries."""
        del stderr
        if args == ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"]:
            parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            writers = self.kernel.final.writers
            command = [
                *self.api_command,
                "api",
                str(child.fileno()),
                *map(str, writers),
            ]
            process = subprocess.Popen(  # noqa: S603 - fixed owned API fixture module under the current interpreter.
                command,
                env=env,
                pass_fds=(
                    child.fileno(),
                    *writers,
                    *((self.api_creator,) if self.api_creator is not None else ()),
                ),
                stdin=stdin,
                stdout=stdout,
            )
            child.close()
            try:
                parent.settimeout(3)
                if shortcut.packet(parent) != {"written": True}:
                    message = "Stock API fixture did not write its actual events"
                    raise RuntimeError(message)
            finally:
                parent.close()
            self.kernel.final.held = [57]
        else:
            helper = [
                sys.executable,
                "-m",
                "tests.integration.local.shortcut_stock_service_fixture",
            ]
            if args[5] == "clear":
                helper.extend([*args[5:], str(self.kernel.directory)])
            else:
                helper.extend(
                    [
                        args[5],
                        args[6],
                        str(self.kernel.directory),
                        str(self.kernel.directory / "outcome"),
                        "parent-transport",
                    ]
                )
            process = subprocess.Popen(  # noqa: S603 - fixed stock fixture helper selected from installed owned test files.
                helper,
                env=env,
                pass_fds=pass_fds,
                stdin=stdin,
                stdout=stdout,
                start_new_session=start_new_session,
            )
            if args[5] != "clear":
                self.kernel.source.process = process
        self.children.append(process)
        return process

    def run(
        self, args: list[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        """Supply stock's observed details over its external CLI boundary."""
        if args[-1] != "details":
            raise ValueError(args)
        return subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=json.dumps(self.kernel.details()).encode(),
            stderr=b"",
        )


@dataclass
class DisplayController:
    """Retain the display's actual descriptors while routing fixed peer requests."""

    channel: socket.socket
    children: list[subprocess.Popen[bytes]]
    final_fd: int
    log_fd: int
    extra: Path

    def request(self) -> tuple[bool, int, int]:
        """Handle one owner message, preserving explicit numeric exit facts."""
        value = shortcut.packet(self.channel)
        if value.get("stop"):
            status, signum = value.get("exit", 0), value.get("signal", 0)
            if type(status) is not int or type(signum) is not int:
                raise ValueError((status, signum))
            return False, status, signum
        if value.get("remove"):
            os.close(self.final_fd)
            self.final_fd = -1
            if value.get("extra"):
                self.final_fd = os.open(self.extra, os.O_RDONLY | os.O_CLOEXEC)
            os.write(self.log_fd, b"event92 batocera hotkeys removed\n")
            shortcut.send_packet(self.channel, {"removed": True})
        else:
            self.forward(value)
        return True, 0, 0

    def forward(self, value: dict[str, object]) -> None:
        """Write the exact request to the selected actual receiver pipe."""
        index = value.get("peer", 0)
        if type(index) is not int or self.children[index].stdin is None:
            raise ValueError(index)
        incoming = self.children[index].stdin
        if incoming is None:
            message = "Owned receiver stdin disappeared"
            raise RuntimeError(message)
        incoming.write(json.dumps(value["request"]).encode() + b"\n")
        incoming.flush()


def _display_messages(controller: DisplayController) -> tuple[int, int]:
    channel, children = controller.channel, controller.children
    exit_status, exit_signal = 0, 0
    running = True
    while running:
        streams = {
            child.stdout.fileno(): child.stdout
            for child in children
            if child.stdout is not None
        }
        ready, _, _ = select.select([channel.fileno(), *streams], [], [], 15)
        if not ready:
            message = "Display fixture lost its owned controller"
            raise TimeoutError(message)
        for descriptor in ready:
            if descriptor == channel.fileno():
                running, exit_status, exit_signal = controller.request()
            else:
                line = streams[descriptor].readline()
                if not line:
                    message = "Owned receiver exited before display teardown"
                    raise RuntimeError(message)
                shortcut.send_packet(channel, {"response": json.loads(line)})
    return exit_status, exit_signal


def _reap_receivers(children: list[subprocess.Popen[bytes]]) -> list[int | None]:
    peer_failures: list[int | None] = []
    for child in children:
        if child.stdin is not None:
            child.stdin.close()
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=3)
        if type(child.returncode) is not int or child.returncode != 0:
            peer_failures.append(child.returncode)
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()
    return peer_failures


def display(
    channel_fd: int,
    *,
    final_fd: int,
    log_fd: int,
    receiver: tuple[Path, Path],
    extra: Path,
) -> None:
    """Own actual receiver children and compositor input FD removal independently."""
    installed, endpoint = receiver
    executable = str(Path(sys.executable).resolve())
    confine_service(uid=1000, gid=1000, groups=[1000])
    children: list[subprocess.Popen[bytes]] = []
    command = ["/usr/bin/python3", str(installed)]
    if "LEGACY_FIXTURE_ROOT" not in os.environ:
        command.extend(("peer", str(endpoint)))
    exit_status, exit_signal = 0, 0
    peer_failures: list[int | None] = []
    with socket.socket(fileno=channel_fd) as channel:
        controller = DisplayController(channel, children, final_fd, log_fd, extra)
        try:
            children.extend(
                subprocess.Popen(  # noqa: S603 - installed owned receiver bytes under the resolved fixture interpreter.
                    command,
                    executable=executable,
                    env=dict(
                        os.environ,
                        LEGACY_FIXTURE_OWNER="1"
                        if _number == 0 and "LEGACY_FIXTURE_ROOT" in os.environ
                        else "0",
                    ),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                )
                for _number in range(2)
            )
            ready: dict[str, object] = {"ready": True}
            if "LEGACY_FIXTURE_ROOT" in os.environ:
                stream = children[0].stdout
                if stream is None or not select.select([stream], [], [], 5)[0]:
                    message = "Legacy app did not allocate its creators"
                    raise TimeoutError(message)
                ready["owners"] = json.loads(stream.readline())["owner"]
            shortcut.send_packet(channel, ready)
            exit_status, exit_signal = _display_messages(controller)
        finally:
            if controller.final_fd >= 0:
                os.close(controller.final_fd)
            peer_failures.extend(_reap_receivers(children))
            os.close(log_fd)
    if peer_failures:
        message = "Owned receiver did not exit with numeric zero: " + repr(
            peer_failures
        )
        raise RuntimeError(message)
    if exit_signal:
        os.kill(os.getpid(), exit_signal)
    if exit_status:
        raise SystemExit(exit_status)


def holder(channel_fd: int, descriptor: int) -> None:
    """Retain a real creator FD until a real owned signal, not a fake returncode."""
    confine_service(uid=1000, gid=1000, groups=[1000])
    with socket.socket(fileno=channel_fd) as channel:
        shortcut.send_packet(channel, {"creator": descriptor})
        while True:
            signal.pause()


def final_consumer(directory: Path) -> None:
    """Retain the inherited final creator while consuming only terminal markers.

    Unlike the graceful-only shortcut fixture, fatal diagnostic withdrawal can
    close a generation without a marker. Keep the same final process alive in
    that case, but never acknowledge the abandoned generation.
    """
    confine_service(uid=1000, gid=1000, groups=[1000])
    path = directory / "completion-events"
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as events:
        events.bind(str(path))
        try:
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            for line in sys.stdin:
                route = json.loads(line)
                # Match completion_consumer's actual root-owned route handshake.
                # The inherited creator remains open in this authenticated PID.
                stock_hotkeys.__dict__["ROOT"] = Path(route["root"])
                consume_completion(events, route["route"])
        finally:
            path.unlink()


def consume_completion(events: socket.socket, route: Mapping[str, object]) -> None:
    """Acknowledge a consumed matching marker, or abandon a fatal generation."""
    completion = connect_completion(route)
    with completion.channel as channel:
        sys.stdout.write("connected\n")
        sys.stdout.flush()
        ready, _, _ = select.select([events, channel], [], [])
        if channel in ready:
            if channel.recv(64) != b"":
                message = "Unexpected root completion packet"
                raise RuntimeError(message)
            return
        completion.acknowledge(int(events.recv(64)))
        if channel.recv(64) != b"":
            message = "Root completion connection did not retire"
            raise RuntimeError(message)


def api(channel_fd: int, writers: list[int]) -> None:
    """Model the fixed stock API by writing literal real pipe events in its child."""
    with socket.socket(fileno=channel_fd) as channel:
        for descriptor in writers:
            with suppress(BrokenPipeError):
                os.write(descriptor, EVENT.pack(0, 0, 1, 57, 1))
        shortcut.send_packet(channel, {"written": True})
        time.sleep(5)
        for descriptor in writers:
            with suppress(BrokenPipeError):
                os.write(descriptor, EVENT.pack(0, 0, 1, 57, 0))


def _expect_creator(channel: socket.socket, descriptor: int) -> None:
    if shortcut.packet(channel) != {"creator": descriptor}:
        message = "Owned creator fixture did not become ready"
        raise RuntimeError(message)


def start_holder(descriptor: int, env: Mapping[str, str]) -> subprocess.Popen[bytes]:
    """Start an actual confined child holding only the specified creator."""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    process: subprocess.Popen[bytes] | None = None
    try:
        process = subprocess.Popen(  # noqa: S603 - fixed owned holder module with explicit inherited creator descriptors.
            [
                sys.executable,
                "-m",
                MODULE,
                "holder",
                str(child.fileno()),
                str(descriptor),
            ],
            env=env,
            pass_fds=(child.fileno(), descriptor),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            start_new_session=True,
        )
        child.close()
        parent.settimeout(3)
        _expect_creator(parent, descriptor)
    except BaseException:
        if process is not None:
            cleanup_process(process)
        raise
    else:
        return process
    finally:
        parent.close()
        child.close()


def fixture_init_identity() -> dict[str, int]:
    """Observe the root fixture actor modeling installed PID1."""
    namespace = Path("/proc/self/ns/pid").stat()
    return {
        "start_time_ticks": broker_module.process_stat(os.getpid())[1],
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
    }


def binding_files(home: Path) -> dict[str, str]:
    """Seed the root-owned transport binding and finite renewable lease."""
    home.mkdir()
    control = home / ".native-control"
    control.mkdir(mode=0o700)
    (home / ".native-owner").write_text("root-transport-test", encoding="utf-8")
    value = {
        "schema": 1,
        "run_id": "finite-eight",
        "image": "sha256:" + "1" * 64,
        "build_id": "3" * 32,
        "container_id": "4" * 64,
        "token": "root-transport-test",
        "init": fixture_init_identity(),
        "home": keyboard.filesystem_identity(home.stat()),
        "control": keyboard.filesystem_identity(control.stat()),
    }
    path = control / "transport-request.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    path.chmod(0o600)
    (control / "lease").write_text(
        json.dumps({"expires": time.monotonic() + 90}), encoding="utf-8"
    )
    return {
        "GOW_NATIVE_TRANSPORT": "stock-eight",
        "GOW_NATIVE_TRANSPORT_RUN": str(value["run_id"]),
        "GOW_NATIVE_TRANSPORT_IMAGE": str(value["image"]),
        "GOW_NATIVE_TRANSPORT_BUILD_ID": str(value["build_id"]),
        "GOW_NATIVE_TRANSPORT_OWNER": str(value["token"]),
    }


def cleanup_process(child: subprocess.Popen[bytes]) -> None:
    """Reap the actual owned child after bounded TERM then KILL."""
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=3)


def cleanup_consumer(child: subprocess.Popen[bytes], path: Path) -> None:
    """Reap the final owner and close its control pipes and modeled event socket."""
    cleanup_process(child)
    for stream in (child.stdin, child.stdout):
        if stream is not None:
            stream.close()
    with suppress(FileNotFoundError):
        path.unlink()


def start_consumer(
    descriptor: int, directory: Path, env: Mapping[str, str]
) -> subprocess.Popen[bytes]:
    """Pin real completion credentials and final creator in the same child."""
    process = subprocess.Popen(  # noqa: S603 - fixed owned consumer module with an explicitly inherited final creator.
        [sys.executable, "-m", MODULE, "final-consumer", str(directory)],
        env=env,
        pass_fds=(descriptor,),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        if (
            process.stdout is None
            or not select.select([process.stdout], [], [], 3)[0]
            or process.stdout.readline() != b"ready\n"
        ):
            message = "Owned final completion consumer did not become ready"
            raise RuntimeError(message)  # noqa: TRY301 - startup refusal must reap the owned child and close its streams/socket through the same cleanup boundary.
    except BaseException:
        cleanup_consumer(process, directory / "completion-events")
        raise
    return process


def read_default_context(path: Path) -> str:
    """Read the fixture's persisted context name, rejecting malformed JSON types."""
    value: object = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise TypeError(value)
    name: object = value.get("name")
    if not isinstance(name, str):
        raise TypeError(value)
    return name


class BorrowedChild:
    """Observe a real app-owned child without ever claiming its wait operation."""

    stdin: BinaryIO | None = None
    stdout: BinaryIO | None = None

    def __init__(self, pin: OwnedProcess) -> None:
        """Borrow a real process pin without taking ownership of its wait."""
        self.pin, self.pid = pin, pin.pid

    def poll(self) -> int | None:
        """Return liveness only; the app separately retains actual wait status."""
        return None if self.pin.valid() else -signal.SIGKILL


class LegacyKernel(Kernel):
    """Model43 stock/kernel ABI while retaining actual app creator ancestry."""

    def __init__(self, root: Path, mode: str) -> None:
        """Keep real app source lifetimes and independent delivery observations."""
        super().__init__(root, mode.removeprefix("legacy-"))
        self.pad = Device(94, root / "event94", root / "kernel/input94")
        self.helper = Device(95, root / "event95", root / "kernel/input95")
        self.devices = (*self.devices, self.pad, self.helper)
        for device in (self.pad, self.helper):
            device.backing.write_bytes(b"modeled event node")
        self.real_write = os.write
        self.uinput = root / "uinput"
        self.uinput.write_bytes(b"modeled uinput")
        self.journal = self.directory / "input-events.json"
        self.journal.write_text("[]", encoding="utf-8")
        # The confined consumer reads root observations inside its private directory.
        self.journal.chmod(0o644)
        self.journal_events: list[dict[str, object]] = []
        self.final_release_observed = False

    def record_delivery(self, value: int) -> None:
        """Retain an edge only after the independent kernel/worker boundary acts."""
        marker = self.directory / "foreground-unfocus-while"
        role = "foreground"
        if marker.exists():
            identity = json.loads(marker.read_text(encoding="ascii"))
            try:
                with closing(OwnedProcess(identity["pid"])) as pin:
                    if pin.valid() and pin.start == identity["start"]:
                        role = "cover"
            except (FileNotFoundError, ProcessLookupError):
                pass
        self.journal_events.append(
            {
                "role": role,
                "action": "press" if value else "release",
                "monotonic_ns": time.monotonic_ns(),
            }
        )
        staged = self.journal.with_suffix(".tmp")
        staged.write_text(json.dumps(self.journal_events), encoding="utf-8")
        staged.chmod(0o644)
        staged.replace(self.journal)

    @override
    def emit(self, device: Device, code: int, value: int) -> None:
        super().emit(device, code, value)
        if device is self.final:
            self.record_delivery(value)

    @override
    def _map(self, path: FilePath) -> FilePath:
        if os.fsdecode(path) == "/dev/uinput":
            return self.uinput
        return super()._map(path)

    @override
    def _info(self, info: os.stat_result) -> os.stat_result:
        if self.physical_identity(info) == self.physical_identity(
            self.real_stat(self.uinput)
        ):
            values = list(info)
            values[0] = stat.S_IFCHR | 0o660
            return os.stat_result(values, {"st_rdev": os.makedev(10, 223)})
        return super()._info(info)

    @override
    def bits(self, descriptor: int, request: int, size: int) -> list[int]:
        del size
        self.update()
        device = self.streams[self.physical_identity(self.real_fstat(descriptor))]
        if request in (0x80604521, 0x80804521):
            return (
                [304, 305, 307, 315, 316]
                if device is self.pad
                else [139]
                if device in (self.source, self.helper)
                else [57, 139]
            )
        if request in (0x80084522, 0x80804522):
            return []
        return list(device.held)

    def write(self, descriptor: int, data: bytes) -> int:
        """Observe actual writes to the borrowed real app pad creator."""
        size = self.real_write(descriptor, data)
        if self.physical_identity(self.real_fstat(descriptor)) == self.pad.creator:
            for _seconds, _micros, kind, code, value in EVENT.iter_unpack(data):
                if kind:
                    self.edge(kind, code, value)
        return size

    def ioctl(
        self, descriptor: int, request: int, data: object, _mutate: int = 1
    ) -> int:
        """Return fixed Linux identity only for a real independently owned reader."""
        device = self.streams.get(self.physical_identity(self.real_fstat(descriptor)))
        if device is None or not isinstance(data, bytearray) or request != 0x80084502:
            raise OSError(errno.ENOTTY, "Not a modeled evdev identity request")
        data[:] = struct.pack("4H", 3, 0x1209, 0x4301, 1)
        return 0


class LegacySource(Source):
    """Supply modeled construction only, preserving production Source.close."""

    def __init__(
        self,
        *,
        kernel: LegacyKernel,
        device: Device,
        process: OwnedProcess,
        creator: tuple[int, int],
        name: str,
    ) -> None:
        """Initialize production ownership around the actual app creator."""
        self.kernel, self.device, self.input_name = kernel, device, name
        super().__init__(
            process=process,
            creator=creator,
            name=device.name,
            gid=1000,
            publish_shortcuts=True,
        )

    @override
    def acquire(self, gid: int, *, suite: bool, publish_shortcuts: bool) -> None:
        """Supply only external node acquisition under Source's real cleanup."""
        del suite, publish_shortcuts
        self.name, self.final, self.devt = self.input_name, False, self.device.devt
        self.node = self.kernel.node_type()(self.device.event, self.devt, gid)
        self.reader = self.node.open()

    @override
    def valid(self) -> bool:
        """Keep creator identity, pinned app lifetime and kernel removal independent."""
        self.kernel.update()
        return (
            self.creator is not None
            and self.process.valid()
            and not self.device.removed
            and self.kernel.physical_identity(self.kernel.real_fstat(self.creator))
            == self.device.creator
        )


class LegacyProcesses(Processes):
    """Model stock43 get_context/send at the existing subprocess boundary."""

    def __init__(self, kernel: LegacyKernel) -> None:
        """Model stock43 command ABI without replacing the production protocol."""
        super().__init__(kernel)
        self.legacy_kernel = kernel

    @override
    def run(
        self, args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        if args[:2] == ["/usr/bin/python3", "-c"]:
            return subprocess.CompletedProcess(
                args=args,
                returncode=0,
                stdout=b'{"name":"emulationstation","keys":{"menu":57}}',
                stderr=b"",
            )
        return super().run(args, **kwargs)

    def Popen(  # noqa: N802, PLR0913 - exact external subprocess boundary.
        self,
        args: list[str],
        *,
        env: Mapping[str, str],
        stdin: int,
        stdout: int,
        pass_fds: tuple[int, ...] = (),
        start_new_session: bool = False,
        stderr: int | None = None,
        **_identity: object,
    ) -> subprocess.Popen[bytes]:
        """Translate only the installed stock send helper to an owned real child."""
        if args != ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"]:
            return super().Popen(
                args=args,
                env=env,
                stdin=stdin,
                stdout=stdout,
                pass_fds=pass_fds,
                start_new_session=start_new_session,
                stderr=stderr,
            )
        self.api_command = (
            str(Path(sys.executable).resolve()),
            str(self.legacy_kernel.root / "transport_probe.py"),
        )
        kernel = self.legacy_kernel
        if kernel.final.process is None:
            message = "Legacy helper requires the actual final creator"
            raise TypeError(message)
        creator = kernel.real_open(
            kernel.root / "helper.creator", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600
        )
        kernel.helper.creator = kernel.physical_identity(kernel.real_fstat(creator))
        self.api_creator = creator
        try:
            process = super().Popen(
                args=args,
                env=dict(
                    env,
                    PYTHONPATH=str(kernel.root / "python"),
                    LEGACY_FIXTURE_HELPER_FD=str(creator),
                    LEGACY_FIXTURE_FINAL_PID=str(kernel.final.process.pid),
                    LEGACY_FIXTURE_HELPER_EXEC=(shutil.which("sleep") or "")
                    if kernel.mode.startswith("helper-exec")
                    else "",
                ),
                stdin=stdin,
                stdout=stdout,
            )
            kernel.helper.process = process
            kernel.helper.held = {
                "helper-exec-neutral": [],
                "helper-exec-extra-key": [42, 139],
            }.get(kernel.mode, [139])
            kernel.sysname(creator)
            kernel.record_delivery(1)
            return process
        finally:
            self.api_creator = None
            os.close(creator)


class LegacyRun:
    """Keep legacy owner preparation, peer driving and cleanup in one lifetime."""

    def __init__(
        self,
        fixture: "LifecycleFixture",
        *,
        resources: ExitStack,
        patches: pytest.MonkeyPatch,
    ) -> None:
        """Pin actual app creators before opening the production Broker endpoint."""
        kernel = fixture.kernel
        bootstrap = fixture.peer_bootstrap
        if not isinstance(kernel, LegacyKernel) or not isinstance(bootstrap, dict):
            message = "Legacy kernel/app bootstrap missing"
            raise TypeError(message)
        self.fixture, self.kernel = fixture, kernel
        self.pidfile = fixture.root / "hotkeygen.pid"
        fixture.service.close()
        self.owner = supervisor.Broker(
            command=legacy_dispatch_command(fixture.root),
            identity=(1000, 1000),
            process_factory=broker_module.start_process,
            monotonic=time.monotonic,
            sleep=time.sleep,
        )
        fixture.result["broker_pid"] = os.getpid()
        self.peer = resources.enter_context(
            closing(OwnedProcess(int(bootstrap["pid"])))
        )
        self.source_pin = resources.enter_context(
            closing(OwnedProcess(int(bootstrap["source_pid"])))
        )
        resources.callback(self.stop_worker)
        resources.callback(self.owner.close_sources)
        self.prepare_sources(
            descriptors=(int(bootstrap["source_fd"]), int(bootstrap["pad_fd"])),
            resources=resources,
        )
        self.real_command = stock.command_line
        self.source_command = self.real_command(self.source_pin.pid)
        self.scan_creators = diagnostic.creator_descriptors
        self.send_packet = shortcut.send_packet
        self.configure(patches)
        self.owner.open_diagnostic_control()
        resources.callback(self.owner.close_diagnostic_control)

    def stop_worker(self) -> None:
        """Bound the actual borrowed Worker shutdown without claiming app waits."""
        fixture = self.fixture
        if fixture.compositor.poll() is None:
            shortcut.send_packet(fixture.display_parent, {"stop": True})
            try:
                fixture.compositor.wait(timeout=3)
            except subprocess.TimeoutExpired:
                cleanup_process(fixture.compositor)

    def prepare_sources(
        self, *, descriptors: tuple[int, int], resources: ExitStack
    ) -> None:
        """Borrow actual app creators and keep Source's real revoke/close contract."""
        fixture, kernel, owner = self.fixture, self.kernel, self.owner
        kernel.source.process = BorrowedChild(self.source_pin)
        kernel.pad.process = BorrowedChild(self.peer)
        for device, actor, number in (
            (kernel.source, self.source_pin, descriptors[0]),
            (kernel.pad, self.peer, descriptors[1]),
        ):
            # Only the pad reopen is writable, as with actual pidfd_getfd.
            descriptor = (
                kernel.real_open(
                    f"/proc/{actor.pid}/fd/{number}", os.O_RDWR | os.O_CLOEXEC
                )
                if device is kernel.pad
                else fixture.duplicate(actor, number)
            )
            device.creator = kernel.physical_identity(kernel.real_fstat(descriptor))
            kernel.sysname(descriptor)
            source = LegacySource(
                kernel=kernel,
                device=device,
                process=actor,
                creator=(number, descriptor),
                name="evmapy" if device is kernel.source else "gow input trial gamepad",
            )
            owner.sources[source.sysname] = source
        owner.sources[fixture.final.sysname] = fixture.final
        owner.acknowledged.add(fixture.final.sysname)
        owner.worker_identity, owner.worker_ready = fixture.compositor_pin, True
        owner.tree = broker_module.ProcessTree(self.peer)
        resources.callback(owner.tree.close)
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        resources.callback(parent.close)
        resources.callback(child.close)
        owner.connection = parent
        self.pidfile.write_text(str(fixture.final_child.pid), encoding="ascii")
        os.chown(self.pidfile, 1000, 1000)
        (fixture.root / "image-selection.json").write_text(
            json.dumps(LEGACY_SELECTION.record()), encoding="utf-8"
        )

    def command_line(self, pid: int) -> list[str]:
        """Model stock evmapy's installed spelling, retaining actual peer argv."""
        observed = self.real_command(pid)
        return (
            ["/usr/bin/python", "/usr/bin/evmapy"]
            if pid == self.source_pin.pid and observed == self.source_command
            else observed
        )

    def discover(self, process: OwnedProcess, _device: int) -> None:
        """Admit only the real helper pin and its independently observed creator."""
        diagnostic_owner = self.owner.diagnostic_owner
        if (
            diagnostic_owner is None
            or process is not diagnostic_owner.helper_pin
            or not process.valid()
        ):
            message = "Wrong actual helper process"
            raise RuntimeError(message)
        if (
            self.kernel.mode.startswith("helper-exec")
            and "helper_exec" not in self.fixture.result
        ):
            before = keyboard.process_receipt(process)
            os.kill(process.pid, signal.SIGUSR1)
            expires = time.monotonic() + 3
            while process.valid() and time.monotonic() < expires:
                after = keyboard.process_receipt(process)
                if after["executable_inode"] != before["executable_inode"]:
                    self.fixture.result["helper_exec"] = {
                        "before": before,
                        "after": after,
                    }
                    break
            else:
                message = "Real helper did not cross the gated executable transition"
                raise RuntimeError(message)
        for entry in Path(f"/proc/{process.pid}/fd").iterdir():
            number = int(entry.name)
            if (
                self.kernel.physical_identity(self.kernel.real_stat(entry))
                == self.kernel.helper.creator
            ):
                descriptor = self.fixture.duplicate(process, number)
                source = LegacySource(
                    kernel=self.kernel,
                    device=self.kernel.helper,
                    process=process,
                    creator=(number, descriptor),
                    name="virtual keyboard",
                )
                self.owner.sources[source.sysname] = source
                return
        message = "Real helper creator descriptor absent"
        raise RuntimeError(message)

    def namespace_creators(
        self, process: OwnedProcess, name: str
    ) -> list[dict[str, object]]:
        """Model only installed root PID1, retaining real scanned FD identities."""
        rows = self.scan_creators(process, name)
        for row in rows:
            if row["pid"] == os.getpid():
                row["pid"] = 1
        return rows

    def configure(self, patches: pytest.MonkeyPatch) -> None:
        """Replace only installed stock/kernel paths and externally observed actors."""
        fixture, kernel = self.fixture, self.kernel
        patches.setattr(diagnostic, "command_line", self.command_line)
        patches.setattr(
            diagnostic,
            "read_pidfile",
            lambda _path, uid: broker_module.read_pidfile(self.pidfile, uid),
        )
        patches.setattr(
            diagnostic.LegacyDiagnosticOwner,
            "context_path",
            fixture.root / "legacy-context",
        )
        patches.setattr(supervisor, "RUNTIME_ROOT", fixture.root)
        patches.setattr(shortcut, "ROOT", fixture.root)
        patches.setattr(diagnostic, "creator_descriptors", self.namespace_creators)
        patches.setattr(supervisor, "sysname", kernel.sysname)
        patches.setattr(
            supervisor,
            "write_status",
            lambda value: (fixture.root / "broker-status.json").write_text(
                json.dumps(value), encoding="utf-8"
            ),
        )
        patches.setattr(fcntl, "ioctl", kernel.ioctl)
        patches.setattr(os, "write", kernel.write)
        patches.setattr(self.owner, "discover_process", self.discover)
        for key, value in fixture.diagnostic_env.items():
            patches.setenv(key, value)
        if fixture.mode.startswith("legacy-reply-"):
            patches.setattr(supervisor, "send_packet", self.send_reply)

    def send_reply(
        self, connection: socket.socket, value: Mapping[str, object]
    ) -> None:
        """Corrupt only the successful wire reply, never the real dispatch or client."""
        reply = dict(value)
        if reply.get("command") == "prepare-transport-diagnostic":
            damage = self.fixture.mode.removeprefix("legacy-reply-")
            if damage == "missing-command":
                reply.pop("command")
            elif damage == "wrong-command":
                reply["command"] = "transport-diagnostic"
            elif damage == "refused":
                reply = {"ok": False, "error": "fixture wire refusal"}
            elif damage == "malformed":
                connection.send(b"[]")
                return
            else:
                raise ValueError(damage)
        self.send_packet(connection, reply)

    def drive(
        self, value: dict[str, object], *, local: bool = False
    ) -> dict[str, object]:
        """Route one actual app request through Broker and retain its real reply."""
        fixture = self.fixture
        shortcut.send_packet(fixture.display_parent, {"request": value, "peer": 0})
        if not local:
            listener = self.owner.diagnostic_listener
            if listener is None or not select.select([listener], [], [], 5)[0]:
                message = "Legacy receiver did not reach Broker endpoint"
                raise TimeoutError(message)
            self.owner.tick_diagnostic()
        while True:
            response = shortcut.packet(fixture.display_parent)
            if "response" in response:
                result = response["response"]
                if not isinstance(result, dict):
                    raise TypeError(result)
                fixture.replies.append(result)
                return result

    def run_consumers(self) -> None:
        """Drive actual consumer requests within the original response boundaries."""
        fixture, kernel = self.fixture, self.kernel
        shortcut.send_packet(
            fixture.display_parent,
            {
                "request": {
                    "fixture": "run-consumers",
                    "final": fixture.final.summary(),
                },
                "peer": 0,
            },
        )
        listener = self.owner.diagnostic_listener
        if listener is None:
            message = "Legacy diagnostic listener missing"
            raise RuntimeError(message)
        while True:
            ready, _, _ = select.select([listener, fixture.display_parent], [], [], 15)
            if not ready:
                message = "Legacy ConsumerDiagnostic stopped issuing bounded requests"
                raise TimeoutError(message)
            if listener in ready:
                self.owner.tick_diagnostic()
            if fixture.display_parent in ready:
                response = shortcut.packet(fixture.display_parent)
                if (
                    response.get("removed") is True
                    and not kernel.final_release_observed
                ):
                    kernel.final_release_observed = True
                    kernel.record_delivery(0)
                if "response" in response:
                    report = response["response"]
                    if not isinstance(report, dict):
                        raise TypeError(report)
                    fixture.result.update(report)
                    consumer_raw = (
                        fixture.directory / "native-transport-consumers.json"
                    ).read_bytes()
                    fixture.result["consumer_receipt"] = json.loads(consumer_raw)
                    fixture.result["consumer_bytes"] = base64.b64encode(
                        consumer_raw
                    ).decode()
                    return

    def run_operations(self) -> None:
        """Keep early-complete and replay refusals on the production ordered API."""
        self.drive({"command": "prepare-transport-diagnostic"})
        operations = (
            ["complete"] if self.fixture.mode == "legacy-early-complete" else CASES
        )
        for name in operations:
            response = self.drive(
                {"command": "transport-diagnostic", "operation": name}
            )
            if name == "remove-source":
                self.fixture.result.update(
                    self.drive({"fixture": "wait-source"}, local=True)
                )
            if response.get("ok") is not True:
                break
            if self.fixture.mode == "legacy-replay":
                self.drive({"command": "transport-diagnostic", "operation": name})
                break

    def run(self) -> tuple[dict[str, object], dict[str, object]]:
        """Retain durable evidence and attempt all independent cleanup on failure."""
        fixture = self.fixture
        try:
            if fixture.mode in (
                "legacy-no-session",
                "legacy-stuck-source",
            ) or fixture.mode.startswith("legacy-reply-"):
                self.run_consumers()
            else:
                self.run_operations()
            if not fixture.durable.exists():
                message = json.dumps(
                    {"consumer_result": fixture.result, "replies": fixture.replies},
                    indent=2,
                )
                raise RuntimeError(message)
            raw = fixture.durable.read_bytes()
            info = fixture.durable.stat()
            fixture.result.update(
                receipt=json.loads(raw),
                durable_bytes=base64.b64encode(raw).decode(),
                durable_owner=[info.st_uid, info.st_gid],
                durable_mode=stat.S_IMODE(info.st_mode),
                durable_nlink=info.st_nlink,
                replies=fixture.replies,
            )
        finally:
            self.owner.close_diagnostic_control()
            for name in list(self.owner.sources):
                self.owner.revoke(name)
            cleanup = fixture.cleanup([])
        return fixture.result, cleanup


def run_legacy(
    fixture: "LifecycleFixture",
    *,
    resources: ExitStack,
    patches: pytest.MonkeyPatch,
) -> tuple[dict[str, object], dict[str, object]]:
    """Exercise the existing Broker API with actual confined app-owned creators."""
    return LegacyRun(fixture, resources=resources, patches=patches).run()


class LifecycleFixture:
    """Drive one owned fixture lifetime with unchanged production protocol steps."""

    def __init__(
        self,
        root: Path,
        mode: str,
        *,
        resources: ExitStack,
        patches: pytest.MonkeyPatch,
    ) -> None:
        """Prepare the same owned stock files and kernel/process boundaries."""
        self.root, self.mode = root, mode
        self.before_fds = len(list(Path("/proc/self/fd").iterdir()))
        self.root.chmod(0o755)
        self.directory = self.root / "stock"
        self._prepare_stock_files()
        self.installed, peer_env = install_peer(self.root)
        self.env = dict(
            peer_env,
            PYTHONPATH=peer_env["PYTHONPATH"]
            + os.pathsep
            + str(Path(__file__).resolve().parents[4]),
            DBUS_SYSTEM_BUS_ADDRESS="unix:path=modeled-stock-bus",
        )
        if mode.startswith("legacy-"):
            self._prepare_legacy_environment()
        self.diagnostic_env = binding_files(self.root / "home")
        self.kernel = (
            LegacyKernel(self.root, self.mode)
            if mode.startswith("legacy-")
            else Kernel(self.root, self.mode)
        )
        self.processes = (
            LegacyProcesses(self.kernel)
            if isinstance(self.kernel, LegacyKernel)
            else Processes(self.kernel)
        )
        self.result: dict[str, object] = {}
        self.replies: list[dict[str, object]] = []
        self.teardown_errors: list[str] = []
        self.real_samefile = Path.samefile

        def samefile(path: Path, other: str | os.PathLike[str]) -> bool:
            if (
                str(path).startswith("/proc/")
                and path.name == "exe"
                and str(other) == "/usr/bin/python3"
            ):
                return self.real_samefile(path, sys.executable)
            return self.real_samefile(path, other)

        def duplicate(actor: OwnedProcess, number: int) -> int:
            if not actor.valid():
                raise ProcessLookupError(actor.pid)
            return self.kernel.real_open(
                f"/proc/{actor.pid}/fd/{number}", os.O_RDONLY | os.O_CLOEXEC
            )

        def default_name() -> str:
            return read_default_context(self.root / "default-context")

        self.samefile = samefile
        self.duplicate = duplicate
        self.default_name = default_name
        creator_path = self.root / "final.creator"
        self.creator = os.open(
            creator_path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600
        )
        self.kernel.final.creator = self.kernel.physical_identity(
            os.fstat(self.creator)
        )
        self.final_child = start_consumer(
            descriptor=self.creator, directory=self.directory, env=self.env
        )
        resources.callback(
            cleanup_consumer, self.final_child, self.directory / "completion-events"
        )
        self.kernel.final.process = self.final_child
        self.kernel.sysname(self.creator)
        self.pin = resources.enter_context(closing(OwnedProcess(self.final_child.pid)))
        self._patch_kernel(patches)
        self.final = Final(self.kernel, self.pin, os.dup(self.creator), self.creator)
        os.close(self.creator)
        resources.callback(self.final.close)
        self.log = self.root / "labwc.log"
        self.endpoint = self.root / "shortcut-control"
        self.display_parent, self.compositor = self._start_display_process(resources)
        self.compositor_pin = resources.enter_context(
            closing(OwnedProcess(self.compositor.pid))
        )
        self.display_parent.settimeout(10)
        ready = shortcut.packet(self.display_parent)
        if ready.get("ready") is not True:
            message = "Owned display fixture did not become ready"
            raise RuntimeError(message)
        self.peer_bootstrap = ready.get("owners")
        self.service = self._create_service()
        self.durable = self.root / "home/.native-control/transport-result.json"

    def _prepare_legacy_environment(self) -> None:
        """Install the legacy-only peer environment and fixed consumer helper."""
        self.env["LEGACY_FIXTURE_ROOT"] = str(self.root)
        self.env["LEGACY_FIXTURE_PYTHON"] = str(Path(sys.executable).resolve())
        self.env["LEGACY_FIXTURE_BROKER_PID"] = str(os.getpid())
        self.env["TRANSPORT_FIXTURE_PHASE"] = str(self.directory / "phase")
        self.env["TRANSPORT_FIXTURE_EVENTS"] = str(self.directory / "input-events.json")
        shutil.copyfile(
            Path(__file__).with_name("transport_consumer.py"),
            self.root / "python/batocera_gow/runtime/native_transport_consumer.py",
        )

    def _prepare_stock_files(self) -> None:
        self.directory.mkdir(mode=0o700)
        stock_model.prepare(self.directory)
        (self.directory / "event1.json").write_text('{"actions":[]}', encoding="utf-8")
        os.chown(self.directory, 1000, 1000)
        for path in self.directory.iterdir():
            os.chown(path, 1000, 1000)
        (self.root / "context").write_text(
            '{"context":{"name":"emulationstation","keys":{"menu":"KEY_SPACE"}}}',
            encoding="utf-8",
        )
        (self.root / "default-context").write_text(
            '{"name":"emulationstation"}', encoding="utf-8"
        )

    def _patch_kernel(self, patches: pytest.MonkeyPatch) -> None:
        patches.setattr(os, "stat", self.kernel.stat)
        patches.setattr(os, "lstat", self.kernel.lstat)
        patches.setattr(os, "fstat", self.kernel.fstat)
        patches.setattr(os, "open", self.kernel.open)
        patches.setattr(os, "unlink", self.kernel.unlink)
        patches.setattr(os, "read", self.kernel.read)
        patches.setattr(os, "mknod", self.kernel.mknod)
        patches.setattr(OwnedProcess, "duplicate", self.duplicate)
        patches.setattr(Path, "samefile", self.samefile)
        patches.setattr(
            keyboard,
            "native_init_identity",
            fixture_init_identity,
        )
        patches.setattr(diagnostic, "HOME", self.root / "home")
        patches.setattr(diagnostic, "RUNTIME_ROOT", self.root)
        patches.setattr(diagnostic, "CONTEXT_PATH", self.root / "context")
        patches.setattr(diagnostic, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(diagnostic, "sysname", self.kernel.sysname)
        patches.setattr(
            diagnostic, "stock_details", lambda *_args, **_kwargs: self.kernel.details()
        )
        patches.setattr(diagnostic, "default_context_name", self.default_name)
        patches.setattr(diagnostic, "subprocess", self.processes)
        patches.setattr(shortcut, "RUNTIME_ROOT", self.root)
        patches.setattr(shortcut, "EventNode", self.kernel.node_type())
        patches.setattr(shortcut, "UdevPublisher", self.kernel.publisher_type())
        patches.setattr(shortcut, "SessionGamepad", self.kernel.pad_type())
        patches.setattr(shortcut, "open_udev_monitor", self.kernel.monitor)
        patches.setattr(shortcut, "read_ioctl_bits", self.kernel.bits)
        patches.setattr(shortcut, "sysname", self.kernel.sysname)
        patches.setattr(shortcut, "device_identity", self.kernel.device_identity)
        patches.setattr(shortcut, "subprocess", self.processes)
        patches.setattr(stock, "subprocess", self.processes)

    def _start_display_process(
        self,
        resources: ExitStack,
    ) -> tuple[socket.socket, subprocess.Popen[bytes]]:
        input_fd = self.kernel.stream(self.kernel.final)
        display_parent, display_child = socket.socketpair(
            socket.AF_UNIX, socket.SOCK_SEQPACKET
        )
        resources.callback(display_parent.close)
        log_fd = os.open(
            self.log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600
        )
        compositor = subprocess.Popen(  # noqa: S603 - fixed owned display module with explicit inherited channel and input descriptors.
            [
                sys.executable,
                "-m",
                MODULE,
                "display",
                str(display_child.fileno()),
                str(input_fd),
                str(log_fd),
                str(self.installed),
                str(self.endpoint),
                str(self.kernel.extra),
            ],
            env=self.env,
            pass_fds=(display_child.fileno(), input_fd, log_fd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        resources.callback(cleanup_process, compositor)
        self.kernel.compositor_pid = compositor.pid
        display_child.close()
        os.close(input_fd)
        self.kernel.readers.remove(input_fd)
        os.close(log_fd)
        self.kernel.display = display_parent
        return display_parent, compositor

    def _create_service(self) -> shortcut.StockShortcutService:
        def check() -> None:
            self.kernel.update()
            if (
                self.compositor.poll() is not None
                or self.final_child.poll() is not None
            ):
                message = "Required stock final/display process exited"
                raise RuntimeError(message)

        def terminal_check() -> None:
            self.kernel.update()
            if self.compositor.poll() is not None:
                message = "Required display process exited"
                raise RuntimeError(message)

        def removal_log(event: str, name: str) -> list[str]:
            return [
                line
                for line in self.log.read_text(encoding="utf-8").splitlines()
                if event in line and name in line and "removed" in line
            ]

        return shortcut.StockShortcutService(
            root=self.root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env=self.env,
            final=self.final,
            compositor=self.compositor_pin,
            check=check,
            diagnostic_env=self.diagnostic_env,
            terminal_check=terminal_check,
            removal_log=removal_log,
            final_child=self.final_child,
        )

    def drive(
        self, value: dict[str, object], *, peer_index: int = 0
    ) -> dict[str, object]:
        """Route one literal request through the real confined receiver."""
        shortcut.send_packet(
            self.display_parent, {"request": value, "peer": peer_index}
        )
        if not select.select([self.service.listener], [], [], 5)[0]:
            message = "Real receiver did not reach shortcut endpoint"
            raise TimeoutError(message)
        self.service.tick()
        while True:
            response = shortcut.packet(self.display_parent)
            if "response" in response:
                packet = response["response"]
                if not isinstance(packet, dict):
                    raise ValueError(packet)
                self.replies.append(packet)
                return packet

    def _retain_creator(self, name: str, resources: ExitStack) -> None:
        retain_source = self.mode == "retained-creator" and name == "remove-source"
        retain_final = self.mode == "retained-final-creator" and name == "remove-final"
        if retain_source or retain_final:
            if retain_source:
                active = self.service.active
                if active is None or active.pin is None or active.creator is None:
                    message = "No actual shortcut creator to retain"
                    raise RuntimeError(message)
                copy = active.pin.duplicate(active.creator)
            else:
                copy = self.final.process.duplicate(self.final.number)
            try:
                self.kernel.retainer = start_holder(copy, self.env)
                resources.callback(cleanup_process, self.kernel.retainer)
            finally:
                os.close(copy)

    def _pointer_case(self) -> None:
        selected = "stock_context_pointer_button"
        self.service.diagnostic_env["GOW_INPUT_TRIAL_CASE"] = selected
        self.drive({"command": "suite-pad", "operation": "create"})
        self.drive({"command": "start"})
        edge = {"command": "suite-pad", "operation": "edge", "type": 1}
        syn: dict[str, object] = {"command": "suite-pad", "operation": "syn"}
        self.result["arm"] = self.drive(
            {**edge, "code": 316, "value": 1, "observe_pointer": True}
        )
        self.drive({**edge, "code": 304, "value": 1})
        self.drive(syn)
        self.result["pre_release"] = self.drive({**edge, "code": 304, "value": 0})
        self.drive({**edge, "code": 316, "value": 0})
        self.drive(syn)
        self.result["finish"] = self.drive(
            {"command": "suite-pad", "operation": "pointer-finish"}
        )
        self.result["edges"] = self.kernel.trace.copy()

    def _cases(self, resources: ExitStack) -> bytes:
        self.drive({"command": "suite-pad", "operation": "create"})
        self.drive({"command": "start"})
        self.drive({"command": "transport-diagnostic", "operation": "prepare"})
        if self.mode in ("primary-failure", "dual-failure"):
            if self.mode == "dual-failure":
                self.endpoint.unlink()
            (self.root / "primary-missing").read_bytes()
        if self.mode == "early-complete":
            self.drive({"command": "transport-diagnostic", "operation": "complete"})
        else:
            if self.mode == "wrong-peer":
                self.result["wrong_peer"] = self.drive(
                    {
                        "command": "transport-diagnostic",
                        "operation": "normal-native-initial",
                    },
                    peer_index=1,
                )
            for name in CASES:
                self._retain_creator(name, resources)
                response = self.drive(
                    {"command": "transport-diagnostic", "operation": name}
                )
                if response.get("ok") is not True:
                    break
                if self.mode == "replay" and name == "normal-native-initial":
                    self.drive({"command": "transport-diagnostic", "operation": name})
                    break
                if self.mode == "no-post-final-edges" and name == "remove-final":
                    before = len(self.kernel.trace)
                    self.result["post_final"] = self.drive(
                        {
                            "command": "suite-pad",
                            "operation": "edge",
                            "type": 1,
                            "code": 304,
                            "value": 1,
                        }
                    )
                    self.result["post_final_edge_delta"] = (
                        len(self.kernel.trace) - before
                    )
        raw = self.durable.read_bytes()
        info = self.durable.stat()
        self.result.update(
            receipt=json.loads(raw),
            durable_bytes=base64.b64encode(raw).decode(),
            durable_owner=[info.st_uid, info.st_gid],
            durable_mode=stat.S_IMODE(info.st_mode),
            durable_nlink=info.st_nlink,
            replies=self.replies,
            source_trace=self.kernel.trace.copy(),
        )
        return raw

    def _completed_exit(self, resources: ExitStack, raw: bytes) -> None:
        original_start = self.compositor_pin.start
        self.compositor_pin.start += 1
        try:
            labwc_session.owned_compositor_live(self.compositor, self.compositor_pin)
        except RuntimeError as error:
            stale_refusal: str | None = str(error)
        else:
            stale_refusal = None
        finally:
            self.compositor_pin.start = original_start
        replacement = subprocess.Popen(  # noqa: S603 - fixed owned sleep fixture under the current interpreter.
            [sys.executable, str(Path(__file__).with_name("sleep_child.py"))],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.processes.children.append(replacement)
        resources.callback(cleanup_process, replacement)
        try:
            labwc_session.owned_compositor_live(replacement, self.compositor_pin)
        except RuntimeError as error:
            replacement_refusal: str | None = str(error)
        else:
            replacement_refusal = None
        cleanup_process(replacement)
        loop_poll = self.compositor.poll()
        shortcut.send_packet(
            self.display_parent,
            {
                "stop": True,
                "exit": 7 if self.mode == "completed-nonzero" else 0,
                "signal": 15 if self.mode == "completed-signal" else 0,
            },
        )
        self.compositor.wait(timeout=3)
        try:
            settled: bool | None = labwc_session.owned_compositor_live(
                self.compositor, self.compositor_pin
            )
        except RuntimeError as error:
            settled = None
            completion_refusal: str | None = str(error)
        else:
            completion_refusal = None
        wait_stderr = io.StringIO()
        wait_status: int | None = None
        if settled is False:
            with (
                self.log.open(encoding="utf-8") as stream,
                redirect_stderr(wait_stderr),
            ):
                wait_status = labwc_session.wait_for_compositor_exit(
                    self.compositor, stream
                )
        self.service.tick()
        self.result["completed_exit"] = {
            "returncode": self.compositor.returncode,
            "loop_poll": loop_poll,
            "wait_status": wait_status,
            "wait_stderr": wait_stderr.getvalue(),
            "compositor_live": self.compositor_pin.valid(),
            "settled_live": settled,
            "completion_refusal": completion_refusal,
            "stale_refusal": stale_refusal,
            "replacement_refusal": replacement_refusal,
            "receipt_unchanged": self.durable.read_bytes() == raw,
        }

    def _cleanup_input_fds(self, cleanup: dict[str, object]) -> None:
        for descriptor in self.kernel.readers:
            with suppress(OSError):
                if (
                    self.kernel.physical_identity(self.kernel.real_fstat(descriptor))
                    == self.kernel.reader_identities[descriptor]
                ):
                    os.close(descriptor)
        for descriptor in self.kernel.all_writers:
            os.close(descriptor)
        owned_identities = {
            *self.kernel.streams,
            self.kernel.source.creator,
            self.kernel.final.creator,
        }
        remaining: list[int] = []
        for entry in Path("/proc/self/fd").iterdir():
            try:
                physical = self.kernel.physical_identity(
                    self.kernel.real_fstat(int(entry.name))
                )
            except OSError as error:
                if error.errno != errno.EBADF:
                    raise
                continue
            if physical in owned_identities:
                remaining.append(int(entry.name))
        cleanup["owned_input_fds_closed"] = not remaining
        cleanup["foreign_input_unchanged"] = (
            self.kernel.extra.read_bytes() == b"foreign modeled input"
        )

    def cleanup(self, cleanup_errors: list[BaseException]) -> dict[str, object]:
        """Retain independent process, metadata and descriptor cleanup evidence."""
        try:
            self.service.close()
        except BaseException as error:  # noqa: BLE001 - retain every independent cleanup failure alongside the primary.
            cleanup_errors.append(error)
            self.teardown_errors.append(str(error))
        self.final.close()
        if self.kernel.retainer is not None:
            self.result["retainer_survived_refusal"] = (
                self.kernel.retainer.poll() is None
            )
            cleanup_process(self.kernel.retainer)
        if self.compositor.poll() is None:
            shortcut.send_packet(self.display_parent, {"stop": True})
        try:
            self.compositor.wait(timeout=3)
        except subprocess.TimeoutExpired:
            cleanup_process(self.compositor)
        self.kernel.display = None
        cleanup_consumer(self.final_child, self.directory / "completion-events")
        for child in self.processes.children:
            cleanup_process(child)
        self.kernel.update()
        self.result["compositor_returncode"] = self.compositor.returncode
        cleanup: dict[str, object] = {
            "pad_absent": not (self.root / "modeled-pad").exists(),
            "control_absent": not self.endpoint.exists(),
            "ordinary_absent": not (self.root / "shortcut-ordinary.json").exists(),
            "source_node_absent": not self.kernel.source.backing.exists(),
            "final_node_absent": not self.kernel.final.backing.exists(),
            "metadata_absent": not any(self.kernel.metadata.iterdir()),
            "children_reaped": all(
                child.poll() is not None
                for child in [
                    self.final_child,
                    self.compositor,
                    *self.processes.children,
                ]
            ),
            "grant_absent": not any(self.root.glob("shortcut-grant-*")),
            "socket_absent": not (self.directory / "evmapy.socket").exists(),
            "errors": self.teardown_errors,
        }
        self._cleanup_input_fds(cleanup)
        self.result["cleanup"] = cleanup
        return cleanup

    def run(
        self,
        resources: ExitStack,
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Keep primary failures and all independently observed cleanup failures."""
        primary: BaseException | None = None
        cleanup_errors: list[BaseException] = []
        try:
            if self.mode == "pointer-observation":
                self._pointer_case()
            else:
                raw = self._cases(resources)
                if self.mode in (
                    "completed-exit",
                    "completed-nonzero",
                    "completed-signal",
                ):
                    self._completed_exit(resources, raw)
        except BaseException as error:
            primary = error
            raise
        finally:
            cleanup = self.cleanup(cleanup_errors)
            if cleanup_errors:
                if primary is not None:
                    cleanup_errors.insert(0, primary)
                failure = BaseExceptionGroup(
                    "Lifecycle fixture and independent cleanup failures",
                    cleanup_errors,
                )
                failure.add_note(
                    "Observed lifecycle cleanup: " + json.dumps(cleanup, sort_keys=True)
                )
                raise failure from None
        return self.result, cleanup


def run(root: Path, mode: str) -> dict[str, object]:
    """Drive prepare/all8 and faults through actual public credentialed requests."""
    with ExitStack() as resources, pytest.MonkeyPatch.context() as patches:
        fixture = LifecycleFixture(root, mode, resources=resources, patches=patches)
        result, cleanup = (
            run_legacy(fixture, resources=resources, patches=patches)
            if mode.startswith("legacy-")
            else fixture.run(resources)
        )
    cleanup["root_fds_closed"] = (
        len(list(Path("/proc/self/fd").iterdir())) == fixture.before_fds
    )
    return result


def main() -> None:
    """Keep every model effect in actual owned fixture files and processes."""
    role = sys.argv[1]
    if role == "display":
        display(
            channel_fd=int(sys.argv[2]),
            final_fd=int(sys.argv[3]),
            log_fd=int(sys.argv[4]),
            receiver=(Path(sys.argv[5]), Path(sys.argv[6])),
            extra=Path(sys.argv[7]),
        )
    elif role == "holder":
        holder(int(sys.argv[2]), int(sys.argv[3]))
    elif role == "final-consumer":
        final_consumer(Path(sys.argv[2]))
    elif role == "api":
        api(int(sys.argv[2]), [int(value) for value in sys.argv[3:]])
    else:
        with tempfile.TemporaryDirectory(
            prefix="native-transport-lifecycle-", dir="/run"
        ) as directory:
            sys.stdout.write(json.dumps(run(Path(directory), role)))


if __name__ == "__main__":
    main()
