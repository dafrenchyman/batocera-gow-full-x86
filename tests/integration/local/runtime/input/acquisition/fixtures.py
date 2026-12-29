"""Exercise owned input acquisition with real descriptors and confined metadata.

Kernel ioctl, pidfd_getfd, device creation and classifier execution are explicit
external boundaries. These tests do not qualify uinput or stock/native consumers.
"""

import array
import base64
import ctypes
import errno
import fcntl
import json
import os
import socket
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Literal

import pytest

import batocera_gow.runtime.input.legacy as input_legacy
import batocera_gow.runtime.input.packets as input_packets
import batocera_gow.runtime.input.process_pins as input_process_pins
import batocera_gow.runtime.input.sources as input_sources


class ProbeExecutable(Path):
    """Resolve the packaged probe's interpreter alias to the local interpreter."""

    def samefile(self, other_path: str | os.PathLike[str]) -> bool:
        """Compare real inodes after mapping the synthetic process's executable."""
        executable = (
            sys.executable if str(other_path) == "/usr/bin/python3" else other_path
        )
        return super().samefile(executable)


class TemporaryEventNode(input_sources.EventNode):
    """Replace privileged node creation, retaining real inode/open/cleanup checks."""

    # The fixture substitutes a regular file for the base's privileged device.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, path: Path, *, created: bool, after_open: Callable[[], None]
    ) -> None:
        """Allocate an ordinary owned file instead of calling mknod."""
        self.path: Path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"unconsumed-event-data")
        self.created: bool = created
        self.identity: tuple[int, int, int] | None = input_sources.node_identity(
            path.lstat()
        )
        self.after_open: Callable[[], None] = after_open
        self.opened: list[int] = []

    def open(self) -> int:
        """Use the production inode check, then expose a kernel-race boundary."""
        descriptor = super().open()
        self.opened.append(descriptor)
        self.after_open()
        return descriptor


class AcquisitionEnvironment:
    """Provide confined kernel metadata and external classifier responses."""

    def __init__(self, root: Path) -> None:
        """Own a real pidfd and creator independently of the source under test."""
        self.root: Path = root
        self.event: Path = root / "sys/devices/virtual/input/input7/event9"
        self.event.mkdir(parents=True)
        (self.event / "dev").write_text("13:73\n", encoding="utf-8")
        self.runtime: Path = root / "runtime"
        self.runtime.mkdir()
        (self.runtime / "suite-gamepad.json").write_text(
            json.dumps(
                {
                    "name": "suite controller",
                    "bus": 3,
                    "vendor": 4,
                    "product": 5,
                    "version": 6,
                }
            ),
            encoding="utf-8",
        )
        self.cmdline: Path = root / "cmdline"
        self.cmdline.write_bytes(
            b"/usr/bin/python3\0"
            + os.fsencode(self.runtime / "emulator_probe.py")
            + b"\0"
        )
        self.records: Path = root / "udev-data"
        self.keyboard_codes: tuple[int, ...] = ()
        self.records.mkdir(mode=0o700)
        self.label: bytes = b"ordinary controller"
        self.identity: tuple[int, ...] = (3, 4, 5, 6)
        self.kernel_name: str = "input7"
        self.created: bool = True
        self.nodes: list[TemporaryEventNode] = []
        self.duplicates: list[int] = []
        self.notifications: list[dict[str, str]] = []
        self.classification: str = "ID_INPUT=1\nID_INPUT_KEY=1\n"
        self.after_open: Callable[[], None] = lambda: None
        self.after_duplicate: Callable[[], None] = lambda: None
        self.after_classify: Callable[[], None] = lambda: None
        self.on_notification: Callable[[str], None] = lambda _action: None
        self.failed_notification: str | None = None
        self.duplicate_error: int | None = None
        self.duplicate_from: int | None = None
        self.ioctl_error: int | None = None
        self.original_open: Callable[..., int] = os.open
        self.process: input_process_pins.OwnedProcess = input_process_pins.OwnedProcess(
            os.getpid()
        )
        try:
            self.creator: int = os.open(os.devnull, os.O_RDONLY | os.O_CLOEXEC)
        except BaseException:
            self.process.close()
            raise

    def path(self, value: str | os.PathLike[str]) -> Path:
        """Map only device/sysfs/probe paths; leave real proc stat reads intact."""
        path = Path(value)
        if path == Path("/dev/uinput"):
            return Path(os.devnull)
        if str(path).startswith(("/sys/devices/virtual/input", "/dev/input")):
            return self.root / path.relative_to("/")
        if path == Path(f"/proc/{self.process.pid}/cmdline"):
            return self.cmdline
        if path.name == "exe" and path.parent.parent == Path("/proc"):
            return ProbeExecutable(path)
        return path

    def open(
        self,
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        """Confine the real OwnedRecord directory without changing its lifecycle."""
        target = self.records if path == "/run/udev/data" else path
        return self.original_open(target, flags, mode, dir_fd=dir_fd)

    def node(self, path: Path, devt: int, gid: int) -> TemporaryEventNode:
        """Create an ordinary inode at the configured device-creation boundary."""
        del devt, gid
        node = TemporaryEventNode(
            path, created=self.created, after_open=self.after_open
        )
        self.nodes.append(node)
        return node

    def ioctl(
        self,
        descriptor: int,
        request: int,
        data: "bytearray | array.array[int]",
        mutate: Literal[True],
    ) -> int:
        """Fill real mutable ioctl buffers with external device identities."""
        assert mutate is True
        os.fstat(descriptor)
        if self.ioctl_error is not None:
            raise OSError(self.ioctl_error, "kernel ioctl refused")
        if request == 0x80204521:
            assert isinstance(data, bytearray)
            data[:] = bytes(32)
            for code in self.keyboard_codes:
                if 0 <= code < 256:
                    data[code // 8] |= 1 << (code % 8)
            return 0
        if isinstance(data, array.array):
            data[:] = array.array("H", self.identity)
        else:
            value = (
                self.kernel_name.encode("ascii")
                if request == 0x8080552C
                else self.label
            )
            data[: len(value) + 1] = value + b"\0"
        return 0

    def syscall(self, number: int, pidfd: int, descriptor: int, flags: int) -> int:
        """Transfer a real duplicate at pidfd_getfd, never a made-up descriptor."""
        del number, descriptor, flags
        os.fstat(pidfd)
        if self.duplicate_error is not None:
            ctypes.set_errno(self.duplicate_error)
            return -1
        original = self.creator if self.duplicate_from is None else self.duplicate_from
        duplicate = os.dup(original)
        self.duplicates.append(duplicate)
        self.after_duplicate()
        return duplicate

    def run(
        self,
        command: list[str],
        *,
        capture_output: bool,
        timeout: int,
        check: bool,
        text: bool = False,
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        """Supply classifier output and retain decoded external advertisements."""
        del capture_output, timeout, check, text
        if command[0] == "/usr/bin/udevadm":
            self.after_classify()
            return subprocess.CompletedProcess(command, 0, self.classification, "")
        payload = base64.b64decode(command[2]).decode("ascii")
        self.notifications.append(
            dict(field.split("=", 1) for field in payload.split("\0") if field)
        )
        action = self.notifications[-1]["ACTION"]
        self.on_notification(action)
        failed = action == self.failed_notification
        return subprocess.CompletedProcess(
            command, int(failed), b"", b"fixture notification failed" if failed else b""
        )

    def source(
        self, *, suite: bool = False, publish_shortcuts: bool = False
    ) -> input_sources.Source:
        """Transfer a freshly duplicated creator to production acquisition."""
        return input_sources.Source(
            self.process,
            (19, os.dup(self.creator)),
            "input7",
            os.getgid(),
            suite=suite,
            publish_shortcuts=publish_shortcuts,
        )

    def close(self) -> None:
        """Release fixture ownership, separately from transferred source ownership."""
        os.close(self.creator)
        self.process.close()


@pytest.fixture
def acquisition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[AcquisitionEnvironment]:
    """Keep all source checks intact while replacing privileged external APIs."""
    environment = AcquisitionEnvironment(tmp_path)
    try:
        monkeypatch.setattr(input_sources, "Path", environment.path)
        monkeypatch.setattr(input_process_pins, "Path", environment.path)
        monkeypatch.setattr(input_sources, "RUNTIME_ROOT", environment.runtime)
        monkeypatch.setattr(input_sources, "EventNode", environment.node)
        monkeypatch.setattr(input_process_pins.LIBC, "syscall", environment.syscall)
        monkeypatch.setattr(fcntl, "ioctl", environment.ioctl)
        monkeypatch.setattr(os, "open", environment.open)
        monkeypatch.setattr(subprocess, "run", environment.run)
        yield environment
    finally:
        environment.close()


def assert_closed(descriptors: list[int]) -> None:
    """Require kernel EBADF, rather than trusting a collaborator's close count."""
    for descriptor in descriptors:
        with pytest.raises(OSError, match="Bad file descriptor") as caught:
            os.fstat(descriptor)
        assert caught.value.errno == errno.EBADF


@contextmanager
def legacy_fault_children(
    acquisition: AcquisitionEnvironment,
) -> Iterator[tuple[subprocess.Popen[bytes], subprocess.Popen[bytes]]]:
    """Own real creator/application children and pin the creator independently."""
    with ExitStack() as cleanup:
        creator = subprocess.Popen(  # noqa: S603 - fixed maintained private-process fixture argv.
            [
                sys.executable,
                str(Path(__file__).parents[1] / "executable_fixtures/wait_for_byte.py"),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cleanup.callback(creator.wait, timeout=3)
        cleanup.callback(creator.terminate)
        assert creator.stdin is not None
        cleanup.callback(creator.stdin.close)
        application = subprocess.Popen(  # noqa: S603 - fixed maintained private-process fixture argv.
            [
                sys.executable,
                str(Path(__file__).parents[1] / "executable_fixtures/sleep.py"),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        cleanup.callback(application.wait, timeout=3)
        cleanup.callback(application.terminate)
        acquisition.process.close()
        acquisition.process = input_process_pins.OwnedProcess(creator.pid)
        yield creator, application


@contextmanager
def acknowledged_final(
    owner: input_legacy.Broker,
    source: input_sources.Source,
    acquisition: AcquisitionEnvironment,
) -> Iterator[tuple[socket.socket, socket.socket]]:
    """Keep a real transferred reader live across acknowledged source withdrawal."""
    with ExitStack() as cleanup:
        parent, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        cleanup.enter_context(parent)
        cleanup.enter_context(peer)
        owner.sources[source.sysname] = source
        owner.connection = parent
        cleanup.callback(owner.close_sources)
        assert source.final
        input_packets.send_message(peer, {"op": "ready"})
        owner.receive_worker_messages(parent)
        owner.handoff_sources(parent)
        received = array.array("i")
        data, ancillary, _flags, _address = peer.recvmsg(
            8192, socket.CMSG_SPACE(received.itemsize)
        )
        for level, kind, payload in ancillary:
            assert (level, kind) == (socket.SOL_SOCKET, socket.SCM_RIGHTS)
            received.frombytes(payload)
        for descriptor in received:
            cleanup.callback(os.close, descriptor)
        assert len(received) == 1
        assert json.loads(data) == {"op": "add", "source": source.sysname}
        input_packets.send_message(
            peer, {"op": "source_ready", "source": source.sysname}
        )
        owner.receive_worker_messages(parent)
        owner.publish()
        assert json.loads(input_packets.STATUS.read_text())["ready"] is True
        transferred = [source.creator, source.reader]
        yield parent, peer
        assert json.loads(peer.recv(8192)) == {
            "op": "remove",
            "source": source.sysname,
        }
        for transferred_descriptor in transferred:
            assert transferred_descriptor is not None
            assert_closed([transferred_descriptor])
        os.fstat(received[0])
        assert json.loads(input_packets.STATUS.read_text())["ready"] is False
        assert not owner.sources
        assert not list(acquisition.records.iterdir())
        assert not acquisition.nodes[0].path.exists()
        assert [event["ACTION"] for event in acquisition.notifications] == [
            "add",
            "remove",
        ]
