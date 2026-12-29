"""Own modeled keyboard devices and real process, descriptor and lease resources."""

import json
import os
import queue
import select
import socket
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from contextlib import ExitStack, suppress
from pathlib import Path
from types import SimpleNamespace
from typing import override

from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import EventNode, Source, node_identity
from batocera_gow.runtime.input.udev import OwnedRecord, UdevPublisher

MODULE = (
    "tests.integration.local.runtime.diagnostics.input.keyboard."
    "executable_fixtures.lifecycle"
)
EVENT = struct.Struct("llHHi")
POPEN = subprocess.Popen


def child(role: str, path: Path) -> subprocess.Popen[bytes]:
    """Start a checked executable and wait for its post-exec readiness."""
    process = POPEN(
        [sys.executable, "-m", MODULE, role, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if process.stdout is None or process.stdout.readline() != b"ready\n":
        stop(process)
        message = "Fixture actor failed readiness"
        raise RuntimeError(message)
    return process


def stop(process: subprocess.Popen[bytes]) -> None:
    """Allow owned peers to finish EOF/exception cleanup before signaling them."""
    if process.stdin is not None:
        # The exact peer may already have exited after a refused public request.
        with suppress(BrokenPipeError):
            process.stdin.close()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
    for stream in (process.stdin, process.stdout, process.stderr):
        if stream is not None:
            stream.close()


class OrdinaryFinal(Source):
    """Model only final kernel identity; own actual FIFO, record and descriptors."""

    def __init__(
        self, *, process: OwnedProcess, node: EventNode, publisher: UdevPublisher
    ) -> None:
        """Borrow final process identity and own its ordinary node/record/reader."""
        self.ordinary_node = node
        self.ordinary_publisher = publisher
        creator = node.open()
        super().__init__(
            process, (creator, creator), "input-local-final", 0, publish_shortcuts=False
        )

    @override
    def acquire(self, gid: int, *, suite: bool, publish_shortcuts: bool) -> None:
        """Replace only unavailable final-kernel acquisition with owned resources."""
        del gid, suite, publish_shortcuts
        self.node = self.ordinary_node
        self.udev = self.ordinary_publisher
        self.reader = self.node.open()
        self.name = "batocera hotkeys"
        self.devt = 0
        self.final = True

    @override
    def valid(self) -> bool:
        return (
            self.process.valid()
            and self.node is not None
            and self.node.identity == node_identity(self.node.path.lstat())
        )


class InputModel:
    """Keep unavailable input facts separate from actual owner behavior."""

    def __init__(self, root: Path, fault: str) -> None:
        """Allocate only this case's ordinary process, pipe, socket and lease."""
        self.root, self.fault = root, fault
        self.events: queue.Queue[SimpleNamespace] = queue.Queue()
        self.trace: list[dict[str, object]] = []
        self.raw_writer: int | None = None
        self.final_writer: int | None = None
        self.writers: list[int] = []
        self.active: dict[str, list[int]] = {"source": [], "final": []}
        self.mapping = False
        self.cancelled = False
        self.focus: dict[str, object] = {
            "application": "emulationstation",
            "active": True,
        }
        self.request = {"run_id": "local-cycle", "init": {"modeled": True}}
        with ExitStack() as setup:
            self.reader, self.writer = os.pipe2(os.O_CLOEXEC)
            setup.callback(os.close, self.reader)
            setup.callback(os.close, self.writer)
            self.lease_observer, self.lease_reporter = socket.socketpair(
                socket.AF_UNIX, socket.SOCK_SEQPACKET
            )
            setup.callback(self.lease_observer.close)
            setup.callback(self.lease_reporter.close)
            self.holder_lease_observed = False
            self.lease_observations: list[dict[str, object]] = []
            self.lease_replacement: dict[str, object] | None = None
            self.finished = threading.Event()
            self.thread = threading.Thread(target=self.relay, daemon=True)
            self.thread.start()
            setup.callback(self.thread.join, timeout=3)
            setup.callback(self.finished.set)
            self.frontend = child("frontend", root)
            setup.callback(stop, self.frontend)
            self.compositor = OwnedProcess(os.getpid())
            setup.callback(self.compositor.close)
            self.holder: subprocess.Popen[bytes] | None = None
            self.foreign_paths: list[Path] = []
            self.home = root / "home"
            self.home.mkdir(mode=0o750)
            os.chown(self.home, 1000, 1000)
            self.home.joinpath(".native-control").mkdir(mode=0o755)
            self.lease = self.home / ".native-control/lease"
            self.lease.write_text(json.dumps({"expires": time.monotonic() + 90}))
            self.lease.chmod(0o644)
            (root / "request.json").write_text(json.dumps(self.request))
            self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            setup.callback(self.listener.close)
            self.listener.bind(str(root / "wayland-local"))
            self.listener.listen(1)
            setup.pop_all()

    def relay(self) -> None:
        """Model timestamps/stock translation from real holder output, not phases."""
        while not self.finished.is_set():
            if not select.select([self.reader], [], [], 0.05)[0]:
                continue
            data = os.read(self.reader, EVENT.size * 16)
            if not data:
                return
            for _, _, kind, code, value in EVENT.iter_unpack(data):
                if kind != 1:
                    continue
                stamp = time.monotonic_ns() // 1000
                self.active["source"] = [code] if value else []
                self.active["final"] = [57] if value else []
                self.trace.append({"edge": [code, value]})
                for descriptor, output_code, timestamp in (
                    (self.raw_writer, code, stamp),
                    (self.final_writer, 57, stamp + 1),
                ):
                    if descriptor is not None:
                        seconds, micros = divmod(timestamp, 1000000)
                        os.write(
                            descriptor,
                            EVENT.pack(seconds, micros, kind, output_code, value),
                        )

    def node(self, path: Path, devt: int, gid: int) -> EventNode:
        """Substitute an ordinary FIFO only for unavailable mknod/device access."""
        del devt, gid
        node = EventNode.__new__(EventNode)
        node.path = self.root / path.name
        os.mkfifo(node.path, 0o600)
        node.identity, node.created = node_identity(node.path.lstat()), True
        writer = os.open(node.path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        self.writers.append(writer)
        if path.name == "final":
            self.final_writer = writer
        else:
            self.raw_writer = writer
        return node

    def publisher(
        self,
        *,
        syspath: Path,
        node: Path,
        devt: int,
        valid: Callable[[], bool],
        required_class: str,
        _ignored_seat: str | None = None,
    ) -> UdevPublisher:
        """Keep OwnedRecord and publisher.close; model classification and netlink."""
        del syspath, devt, valid, required_class, _ignored_seat
        model = self

        class Publisher(UdevPublisher):
            @override
            def notify(self, action: str, *, timeout: float = 5.0) -> None:
                """Observe only the private fixture endpoint's bounded notification."""
                del timeout
                model.trace.append(
                    {
                        "notification": action,
                        "final_active": list(model.active["final"]),
                        "holder_live": model.holder is not None
                        and model.holder.poll() is None,
                    }
                )
                model.mapping = action == "add"
                model.events.put(SimpleNamespace(action=action, device_node=str(node)))

        publisher = Publisher.__new__(Publisher)
        publisher.record = OwnedRecord(
            self.root,
            "c13:71" if node.name == "final" else "c13:72",
            b"E:ID_INPUT_KEY=1\n",
        )
        publisher.advertised = True
        publisher.properties = {"ID_INPUT_KEY": "1"}
        publisher.classifier_path = "/usr/bin/udevadm"
        if node.name != "final":
            publisher.notify("add")
        return publisher

    def poll(self, timeout: float = 0.0) -> object | None:
        """Model only the unavailable stock pyudev notification transport."""
        try:
            return self.events.get(timeout=timeout)
        except queue.Empty:
            return None

    def fileno(self) -> int:
        """Satisfy the stock monitor boundary without allocating a device."""
        return self.reader

    def bits(self, descriptor: int, request: int, size: int) -> list[int]:
        """Model EVIOCGBIT/EVIOCGKEY while production reads actual event bytes."""
        del size
        if request == 0x80804520:
            return [0, 1]
        if request == 0x80804521:
            return [139, 140] if self.fault == "capabilities" else [139]
        if request == 0x80804522:
            return [0, 1, 8]
        name = Path(f"/proc/self/fd/{descriptor}").readlink().name
        return list(self.active["final" if name == "final" else "source"])

    def spawn(  # noqa: PLR0913 - exact subprocess.Popen contract of the production holder boundary.
        self,
        command: list[str],
        *,
        env: Mapping[str, str],
        cwd: str,
        pass_fds: tuple[int, ...],
        stdin: int,
        stdout: int,
        stderr: int,
        start_new_session: bool,
    ) -> subprocess.Popen[bytes]:
        """Map only the immutable installed holder boundary to the harmless fixture."""
        del command, cwd, stderr
        channel = pass_fds[0]
        with (self.root / "holder.stderr").open("wb") as errors:
            process = POPEN(
                [
                    sys.executable,
                    "-m",
                    (
                        "tests.integration.local.runtime.diagnostics.input.keyboard."
                        "executable_fixtures.holder"
                    ),
                    str(channel),
                    str(self.writer),
                    str(self.home),
                    str(self.lease_reporter.fileno()),
                    self.fault,
                ],
                env=dict(os.environ, **env),
                pass_fds=(channel, self.writer, self.lease_reporter.fileno()),
                stdin=stdin,
                stdout=stdout,
                stderr=errors,
                start_new_session=start_new_session,
            )
        self.holder = process
        return process

    def observe_holder_lease(self, stage: str = "validated") -> None:
        """Require one exact real I/O checkpoint, not a queued open notification."""
        if self.holder is None:
            message = "Holder was not allocated"
            raise RuntimeError(message)
        with ExitStack() as resources:
            pin = OwnedProcess(self.holder.pid)
            resources.callback(pin.close)
            observed_fd = self.lease_observer.fileno()
            ready, _, _ = select.select([observed_fd, pin.fd], [], [], 3)
            if observed_fd not in ready:
                message = "Confined holder could not read its renewable lease"
                raise RuntimeError(message)
            value: object = json.loads(self.lease_observer.recv(1024))
        if not isinstance(value, dict) or value.get("stage") != stage:
            message = "Confined holder lease checkpoint differs"
            raise RuntimeError(message)
        self.lease_observations.append({str(key): item for key, item in value.items()})
        if stage == "validated":
            self.holder_lease_observed = True

    def resume_holder_lease(self) -> None:
        """Release the observed validation before the next real holder operation."""
        self.lease_observer.send(b"continue")

    def renew_lease(self) -> None:
        """Replace the live leaf and expire only the retained previous inode."""
        with self.lease.open("r+", encoding="utf-8") as previous:
            info = os.fstat(previous.fileno())
            replacement = self.lease.with_name("lease-next")
            replacement.write_text(json.dumps({"expires": time.monotonic() + 90}))
            replacement.chmod(0o644)
            replacement.replace(self.lease)
            current = self.lease.stat()
            previous.seek(0)
            previous.write(json.dumps({"expires": 0}))
            previous.truncate()
            previous.flush()
            previous.seek(0)
            self.lease_replacement = {
                "previous": [info.st_dev, info.st_ino],
                "current": [current.st_dev, current.st_ino],
                "previous_contents": json.load(previous),
            }

    def check(self) -> None:
        """Allow the owner to observe real cancellation through its public callback."""
        if self.cancelled:
            message = "Local owner cancelled"
            raise InterruptedError(message)

    def revoke_lease(self, *, expired: bool) -> None:
        """Expire the leaf or await holder withdrawal after removing it."""
        if expired:
            self.lease.write_text(json.dumps({"expires": 0}))
        else:
            self.lease.unlink()
            if self.holder is not None:
                self.holder.wait(timeout=3)

    def close(self) -> None:
        """Release every ordinary resource even if one peer refuses teardown."""
        with ExitStack() as cleanup:
            for descriptor in (
                *self.writers,
                self.reader,
                self.writer,
            ):
                cleanup.callback(os.close, descriptor)
            cleanup.callback(self.lease_observer.close)
            cleanup.callback(self.lease_reporter.close)
            cleanup.callback(self.compositor.close)
            cleanup.callback(self.listener.close)
            cleanup.callback(self.thread.join, timeout=3)
            cleanup.callback(self.finished.set)
            if self.holder is not None:
                cleanup.callback(stop, self.holder)
            cleanup.callback(stop, self.frontend)
