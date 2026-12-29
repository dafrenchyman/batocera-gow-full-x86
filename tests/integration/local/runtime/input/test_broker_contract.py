"""Exercise local transport decisions without native devices or a real display.

C ABI fixtures model external responses only. They do not qualify stock X11,
Pillow, evdev, hotkeygen or physical controller forwarding.
"""

import array
import errno
import json
import os
import socket
import struct
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

import pytest

import batocera_gow.runtime.input.child_process as input_child_process
import batocera_gow.runtime.input.legacy as input_legacy
import batocera_gow.runtime.input.packets as input_packets
import batocera_gow.runtime.input.process_pins as input_process_pins
import batocera_gow.runtime.input.sources as input_sources
from batocera_gow.runtime.diagnostics.input.transport import legacy as transport_legacy
from batocera_gow.runtime.diagnostics.input.transport import phases as transport_phases
from batocera_gow.runtime.diagnostics.input.transport import (
    preparation as transport_preparation,
)

if TYPE_CHECKING:
    # ctypes has no public generic annotation for the pointers its callbacks use.

    from batocera_gow.runtime.input.udev import UdevPublisher


class PipeSource(input_sources.Source):
    """Own real pipe descriptors at the broker's explicit device boundary."""

    # Source initialization acquires a device; these descriptors are already owned.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, name: str, reader: int, creator: int, *, final: bool = True
    ) -> None:
        """Transfer only fixture pipe handles, without touching devices or sysfs."""
        self.sysname: str = name
        self.reader: int | None = reader
        self.creator: int | None = creator
        self.node: input_sources.EventNode | None = None
        self.udev: UdevPublisher | None = None
        self.final: bool = final
        self.sent: bool = False
        self.alive: bool = True
        self.closed: bool = False
        self.close_failure: bool = False

    def valid(self) -> bool:
        """Expose an independently controlled creator-lifetime observation."""
        return self.alive

    def close(self) -> None:
        """Release actual owned descriptors before reporting a teardown failure."""
        was_closed = self.closed
        super().close()
        self.closed = True
        if self.close_failure and not was_closed:
            message = "source withdrawal failed"
            raise OSError(message)

    def summary(self) -> dict[str, object]:
        """Publish only consumer-facing identity, never descriptor numbers."""
        return {"sysname": self.sysname, "role": "final" if self.final else "shortcut"}


@pytest.fixture
def local_broker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> input_legacy.Broker:
    """Configure a broker whose status writes stay in an owned temporary directory."""
    monkeypatch.setattr(input_packets, "STATUS", tmp_path / "status.json")
    return input_legacy.Broker(
        ["fixture"],
        (1234, 2345),
        input_child_process.start_process,
        time.monotonic,
        time.sleep,
    )


def test_broker_handoff_waits_for_live_final_then_revocation_closes_its_pins(
    local_broker: input_legacy.Broker,
) -> None:
    """Transfer usable descriptors only after authentication and revoke once."""
    with ExitStack() as cleanup:
        parent, worker = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        cleanup.enter_context(parent)
        cleanup.enter_context(worker)
        reader, writer = os.pipe()
        cleanup.callback(os.close, writer)
        source = PipeSource("input7", reader, os.dup(reader))
        cleanup.callback(source.close)
        local_broker.sources["input7"] = source
        local_broker.connection = parent
        local_broker.handoff_sources(parent)
        worker.settimeout(0)
        with pytest.raises(BlockingIOError):
            worker.recv(8192)
        input_packets.send_message(worker, {"op": "ready"})
        local_broker.receive_worker_messages(parent)
        source.alive = False
        local_broker.handoff_sources(parent)
        with pytest.raises(BlockingIOError):
            worker.recv(8192)
        source.alive = True
        local_broker.handoff_sources(parent)
        payload, ancillary, _, _ = worker.recvmsg(
            8192, socket.CMSG_SPACE(array.array("i").itemsize)
        )
        assert json.loads(payload) == {"op": "add", "source": "input7"}
        transferred = array.array("i")
        transferred.frombytes(ancillary[0][2])
        assert len(transferred) == 1
        duplicate = transferred[0]
        cleanup.callback(os.close, duplicate)
        os.write(writer, b"independent input bytes")
        assert os.read(duplicate, 64) == b"independent input bytes"
        local_broker.handoff_sources(parent)
        with pytest.raises(BlockingIOError):
            worker.recv(8192)
        input_packets.send_message(worker, {"op": "source_ready", "source": "input7"})
        local_broker.receive_worker_messages(parent)
        local_broker.publish()
        assert (
            json.loads(input_packets.STATUS.read_text(encoding="utf-8"))["ready"]
            is True
        )
        local_broker.revoke("input7")
        assert json.loads(worker.recv(8192)) == {"op": "remove", "source": "input7"}
        assert source.closed
        assert local_broker.acknowledged == set()
        assert local_broker.sources == {}
        with pytest.raises(
            OSError, match=r"^\[Errno 9\] Bad file descriptor$"
        ) as error:
            os.fstat(reader)
        assert error.value.errno == errno.EBADF
        os.fstat(duplicate)


def test_broker_socket_failure_does_not_prevent_shortcut_source_revocation(
    local_broker: input_legacy.Broker,
) -> None:
    """A dead worker cannot retain source ownership or a stale readiness claim."""
    reader, writer = os.pipe()
    source = PipeSource("shortcut", reader, os.dup(reader), final=False)
    parent, worker = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent:
        worker.close()
        local_broker.connection = parent
        local_broker.worker_ready = True
        local_broker.sources["shortcut"] = source
        local_broker.acknowledged.add("shortcut")
        try:
            with pytest.raises(BrokenPipeError):
                local_broker.revoke("shortcut")
            assert source.closed
            assert local_broker.sources == {}
            assert local_broker.acknowledged == set()
            with pytest.raises(
                OSError, match=r"^\[Errno 9\] Bad file descriptor$"
            ) as error:
                os.fstat(reader)
            assert error.value.errno == errno.EBADF
        finally:
            source.close()
            os.close(writer)


def test_broker_cleanup_attempts_every_source_and_publishes_failure(
    local_broker: input_legacy.Broker,
) -> None:
    """One withdrawal failure cannot leak later sources or leave ready status."""
    with ExitStack() as cleanup:
        sources: list[PipeSource] = []
        descriptors: list[int] = []
        for name in ("first", "second"):
            reader, writer = os.pipe()
            cleanup.callback(os.close, writer)
            source = PipeSource(name, reader, os.dup(reader))
            sources.append(source)
            cleanup.callback(source.close)
            descriptors.extend(
                [reader, source.creator if source.creator is not None else -1]
            )
            local_broker.sources[name] = source
            local_broker.acknowledged.add(name)
        sources[0].close_failure = True
        with pytest.raises(OSError, match="source withdrawal failed"):
            local_broker.finish_sources()
        assert all(source.closed for source in sources)
        assert local_broker.sources == {}
        assert local_broker.acknowledged == set()
        report = json.loads(input_packets.STATUS.read_text(encoding="utf-8"))
        assert report["ready"] is False
        assert report["error"] == "source withdrawal failed"
        for descriptor in descriptors:
            with pytest.raises(
                OSError, match=r"^\[Errno 9\] Bad file descriptor$"
            ) as error:
                os.fstat(descriptor)
            assert error.value.errno == errno.EBADF


@pytest.mark.parametrize("packet", [b"[]", b'{"error":"worker rejected source"}'])
def test_broker_rejects_worker_failure_before_publishing_readiness(
    local_broker: input_legacy.Broker, packet: bytes
) -> None:
    """Malformed or failed worker messages cannot silently establish readiness."""
    parent, worker = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, worker:
        worker.send(packet)
        with pytest.raises((TypeError, RuntimeError)):
            local_broker.receive_worker_messages(parent)
        assert not local_broker.worker_ready
        assert local_broker.acknowledged == set()


class FileNode(input_sources.EventNode):
    """Own a regular fixture inode solely for acquisition-failure cleanup."""

    # EventNode initialization creates a character device, not this regular file.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, path: Path
    ) -> None:
        """Create and pin a file without allocating a character device."""
        path.write_bytes(b"owned-event-placeholder")
        self.path: Path = path
        self.created: bool = True
        self.identity: tuple[int, int, int] | None = input_sources.node_identity(
            path.lstat()
        )


class IncompleteSource(input_sources.Source):
    """Fail after a real reader is acquired at the external device boundary."""

    allocated: ClassVar[list[int]]
    path: ClassVar[Path]

    def acquire(self, gid: int, *, suite: bool, publish_shortcuts: bool) -> None:
        """Leave partial resources for the Source constructor to unwind."""
        del gid, suite, publish_shortcuts
        self.node: input_sources.EventNode | None = FileNode(self.path)
        self.reader: int | None = self.node.open()
        self.allocated.append(self.reader)
        message = "external device changed after opening"
        raise OSError(message)


def test_source_acquisition_failure_closes_transferred_fds_but_borrows_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A partially acquired reader cannot leak its creator pin or filesystem node."""
    allocated: list[int] = []
    path = tmp_path / "owned-node"
    monkeypatch.setattr(IncompleteSource, "path", path, raising=False)
    monkeypatch.setattr(IncompleteSource, "allocated", allocated, raising=False)
    process = input_process_pins.OwnedProcess(os.getpid())
    reader, writer = os.pipe()
    try:
        with pytest.raises(OSError, match="external device changed"):
            IncompleteSource(
                process, (17, reader), "input7", os.getgid(), publish_shortcuts=False
            )
        assert len(allocated) == 1
        assert not path.exists()
        for descriptor in [reader, *allocated]:
            with pytest.raises(
                OSError, match=r"^\[Errno 9\] Bad file descriptor$"
            ) as error:
                os.fstat(descriptor)
            assert error.value.errno == errno.EBADF
        assert process.valid()
        os.fstat(process.fd)
        os.fstat(writer)
    finally:
        process.close()
        os.close(writer)


def test_legacy_diagnostic_borrows_original_pad_creator_for_only_guide_south() -> None:
    """Observe real input_event writes and preserve the app's creator ownership."""
    reader, creator = os.pipe()
    source = PipeSource("owned-pad", reader, creator, final=False)
    # Device acquisition is outside this pipe seam. Supply the already-admitted
    # owner, then exercise the production fixed chord and cleanup operations.
    owner = object.__new__(transport_legacy.LegacyDiagnosticOwner)
    owner.pad_source = source
    owner.held = False
    event = struct.Struct("llHHi")
    try:
        owner.chord(pressed=True)
        with pytest.raises(RuntimeError, match="duplicate chord"):
            owner.chord(pressed=True)
        owner.close_diagnostic_pad()
        assert owner.held is False
        assert source.creator == creator
        os.fstat(creator)
        actual = os.read(reader, event.size * 6)
        assert [
            [kind, code, value]
            for _seconds, _micros, kind, code, value in event.iter_unpack(actual)
        ] == [
            [1, 316, 1],
            [1, 304, 1],
            [0, 0, 0],
            [1, 304, 0],
            [1, 316, 0],
            [0, 0, 0],
        ]
        owner.close_diagnostic_pad()
        os.set_blocking(reader, False)
        with pytest.raises(BlockingIOError):
            os.read(reader, event.size)
    finally:
        source.close()


def test_legacy_generation_withdrawal_resets_worker_and_does_not_reap_app_child(
    local_broker: input_legacy.Broker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Close real Broker copies without adopting an application's Popen."""
    child = subprocess.Popen(  # noqa: S603 - fixed maintained private-process fixture argv.
        [sys.executable, str(Path(__file__).parent / "executable_fixtures/pause.py")],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    reader, app_creator = os.pipe()
    source = PipeSource("evmapy-owned", reader, os.dup(app_creator), final=False)
    parent, worker = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    pin = input_process_pins.OwnedProcess(child.pid)
    try:
        source.process = pin
        monkeypatch.setattr(
            transport_legacy,
            "read_ioctl_bits",
            lambda *, request, **_kwargs: [139] if request == 0x80604521 else [],
        )
        monkeypatch.setattr(
            transport_preparation,
            "read_ioctl_bits",
            lambda *, request, **_kwargs: [139] if request == 0x80604521 else [],
        )
        monkeypatch.setattr(
            transport_phases,
            "read_ioctl_bits",
            lambda *, request, **_kwargs: [139] if request == 0x80604521 else [],
        )
        generation = transport_legacy.LegacyGeneration(source)
        owner = object.__new__(transport_legacy.LegacyDiagnosticOwner)
        owner.broker = local_broker
        owner.active = generation
        owner.last_stop = {}
        local_broker.sources[source.sysname] = source
        local_broker.connection = parent
        local_broker.worker_ready = True
        owner.stop_generation(fatal=True)
        worker.settimeout(1)
        assert json.loads(worker.recv(8192)) == {
            "op": "reset",
            "source": "evmapy-owned",
        }
        assert source.reader is None
        assert source.creator is None
        assert owner.active is None
        assert owner.last_stop == {
            "pid": child.pid,
            "root_wait": "not-child",
            "root_reaped": False,
            "app_wait_required": True,
            "creator_absent": False,
            "broker_reader_closed": True,
        }
        assert child.poll() is None
        assert pin.valid()
        os.fstat(app_creator)
        child.kill()
        assert child.wait(timeout=5) < 0
        assert not pin.valid()
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)
        source.close()
        pin.close()
        parent.close()
        worker.close()
        os.close(app_creator)
