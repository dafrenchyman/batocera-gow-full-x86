"""One modeled kernel lifetime backed by real processes, inodes and streams."""

import errno
import json
import os
import select
import shutil
import stat
import subprocess
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, override

import pytest

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
import batocera_gow.runtime.input.udev as input_udev
from batocera_gow.runtime.input.gamepad import SessionGamepad
from batocera_gow.runtime.input.sources import EventNode, Source, node_identity
from batocera_gow.runtime.input.udev import OwnedRecord, UdevPublisher
from tests.integration.local.runtime.diagnostics.input.transport.admission import (
    KernelPad,
)
from tests.integration.local.runtime.input.shortcut.fixtures import ProtocolKernel
from tests.integration.local.runtime.input.transport.devices import Device
from tests.integration.local.runtime.input.transport.protocol import EVENT, FilePath

if TYPE_CHECKING:
    import socket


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
                            input_shortcut_protocol.send_packet(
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
                        input_udev, "subprocess", SimpleNamespace(run=classify)
                    )
                    patches.setattr(input_udev, "OwnedRecord", record)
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
