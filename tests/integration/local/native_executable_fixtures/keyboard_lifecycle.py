"""Exercise KeyboardDiagnostic with ordinary resources and explicit input models.

The real owner, Unix control, holder code, pidfds, lease files, receipts, readers
and ownership-safe removal run. FIFO creation/capability ioctls, udev events,
stock mapping/focus, native-init admission and independent input inspection are
models. A relay translates only bytes actually written by the production holder;
it never manufactures a requested edge or claims stock/kernel/UI delivery.
"""

import errno
import json
import os
import queue
import select
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from contextlib import ExitStack, suppress
from pathlib import Path
from types import SimpleNamespace
from typing import override
from unittest.mock import patch

from batocera_gow.runtime import native_diagnostics as diagnostics
from batocera_gow.runtime import native_keyboard as keyboard
from batocera_gow.runtime.input_transport import (
    EventNode,
    OwnedProcess,
    Source,
    node_identity,
)
from batocera_gow.runtime.native_frontend import KeyboardClient
from batocera_gow.runtime.udev_input import OwnedRecord, UdevPublisher

MODULE = "tests.integration.local.native_executable_fixtures.keyboard_lifecycle"
EVENT = struct.Struct("llHHi")
POPEN = subprocess.Popen


def record(path: Path) -> dict[str, object]:
    """Read real root-published JSON without exporting private paths."""
    value: object = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        message = "Expected fixture JSON object"
        raise TypeError(message)
    return {str(key): item for key, item in value.items()}


def actor(role: str, path: Path) -> None:
    """Keep real peers live with readiness, or use the production public client."""
    if role == "client":
        with KeyboardClient(path) as client:
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            for line in sys.stdin:
                sys.stdout.write(json.dumps(client.request(line.strip())) + "\n")
                sys.stdout.flush()
        return
    sys.stdout.write("ready\n")
    sys.stdout.flush()
    for _ in sys.stdin:
        pass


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
                    "tests.integration.local.native_executable_fixtures.keyboard_holder",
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


class BoundaryDiagnostic(keyboard.KeyboardDiagnostic):
    """Replace stock/native-only observations, never transitions or teardown."""

    def __init__(self, model: InputModel, final: Source) -> None:
        """Assemble the production owner with explicitly modeled stock observations."""
        self.model = model
        super().__init__(
            env={"DBUS_SYSTEM_BUS_ADDRESS": "unix:path=modeled-private-bus"},
            uid=0,
            gid=0,
            focus_command=(),
            final=final,
            compositor=model.compositor,
            check=model.check,
            root=model.root,
        )

    @override
    def _admit(self, client: OwnedProcess) -> None:
        # Installed immutable observer argv and native PID1 ancestry cannot exist
        # in this host fixture. SO_PEERCRED and subsequent pidfd checks stay real.
        self.binding = record(self.root / "request.json")
        self.client, self.client_identity = client, keyboard.process_receipt(client)
        self.expires = time.monotonic() + 30
        self.client_env = {
            "XDG_RUNTIME_DIR": str(self.root),
            "WAYLAND_DISPLAY": "wayland-local",
        }
        self.display = self._display_receipt()
        self.focus = self._observe_focus()
        self.frontend = OwnedProcess(self.model.frontend.pid)
        self.frontend_identity = keyboard.process_receipt(self.frontend)
        self._guard()

    @override
    def _ancestry(self, pid: int) -> None:
        # Container PID1/confinement policy is separately covered, not host ancestry.
        del pid

    @override
    def _observe_focus(self) -> dict[str, object]:
        self.last_focus = time.monotonic()
        return dict(self.model.focus)

    @override
    def _details(self) -> dict[str, object]:
        return {
            "context": ["emulationstation", {"menu": 57}],
            "mappings": [
                [
                    [str(self.node.path), "modeled-stock-source"],
                    ["menu", {"139": "menu"}],
                ]
            ]
            if self.model.mapping and self.node is not None
            else [],
        }

    @override
    def _root_observation(self) -> dict[str, object]:
        # No /dev/uinput or namespace-wide kernel-creator inspection is claimed.
        contents = self.root.joinpath("keyboard.json").read_bytes()
        return {
            "phase": self.phase,
            "source_live": self.holder is not None and self.holder.poll() is None,
            "holder": self.holder_receipt,
            "creators": "modeled-kernel-identity",
            "receipt": json.loads(contents),
        }


def metadata(publisher: UdevPublisher, root: Path) -> dict[str, object]:
    """Remap only the fixed installed metadata directory to a real private file."""
    entry = publisher.record
    if entry is None:
        message = "Missing ordinary record"
        raise RuntimeError(message)
    return {
        "path": str(root / entry.name),
        "identity": list(entry.identity or ()),
        "bytes": entry.content.decode(),
    }


def descriptors(
    pid: int, expected: os.stat_result, *, admitted: int | None
) -> list[int]:
    """Model input classification; verify the selected real compositor FD."""
    if admitted is None:
        return []
    try:
        info = Path(f"/proc/{pid}/fd/{admitted}").stat()
    except FileNotFoundError:
        return []
    return [admitted] if node_identity(info) == node_identity(expected) else []


def descriptor_closed(descriptor: int) -> bool:
    """Observe actual closure rather than infer it from an owner field reset."""
    try:
        os.fstat(descriptor)
    except OSError as error:
        if error.errno == errno.EBADF:
            return True
        raise
    return False


def request(
    owner: keyboard.KeyboardDiagnostic, client: subprocess.Popen[bytes], phase: str
) -> dict[str, object]:
    """Drive public tick until the production client receives its actual response."""
    if client.stdin is None or client.stdout is None:
        message = "Client streams missing"
        raise RuntimeError(message)
    client.stdin.write(phase.encode() + b"\n")
    client.stdin.flush()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        owner.tick()
        if select.select([client.stdout], [], [], 0.01)[0]:
            value: object = json.loads(client.stdout.readline())
            if isinstance(value, dict):
                return {str(key): item for key, item in value.items()}
    message = "Diagnostic response absent"
    raise TimeoutError(message)


def lease_checkpoints(model: InputModel) -> None:
    """Control read completion, including the original premature-open race."""
    if model.fault == "renewed-lease-before-read":
        model.observe_holder_lease("opened")
        model.renew_lease()
        model.resume_holder_lease()
        model.observe_holder_lease("refused")
        if model.holder is not None:
            model.holder.wait(timeout=3)
        return
    model.observe_holder_lease()
    if model.fault == "renewed-lease":
        # The old validation is complete and paused. The next open must select
        # the replacement, not an inode invalidated while its read was in flight.
        model.renew_lease()
        model.resume_holder_lease()
        model.observe_holder_lease()
        model.resume_holder_lease()


def run_cycle(
    *,
    model: InputModel,
    owner: BoundaryDiagnostic,
    client: subprocess.Popen[bytes],
    fault: str,
) -> dict[str, object]:
    """Exercise public control/tick/close without replacing owner decisions."""
    phases: list[dict[str, object]] = []
    result: dict[str, object] = {}
    descriptors_to_close: list[int] = []
    try:
        with patch.object(subprocess, "Popen", model.spawn):
            phases.append(request(owner, client, "idle"))
        descriptors_to_close = [
            descriptor
            for descriptor in (owner.reader, owner.final_reader)
            if descriptor is not None
        ]
        if owner.holder_pin is not None:
            descriptors_to_close.append(owner.holder_pin.fd)
        if owner.channel is not None:
            descriptors_to_close.append(owner.channel.fileno())
        lease_checkpoints(model)
        if fault == "renewed-lease-before-read":
            result["refused"] = model.lease_observations[-1]["error"]
            result["reason"] = model.lease_observations[-1]["reason"]
        else:
            phases.append(request(owner, client, "down"))
        if fault in ("cycle", "renewed-lease"):
            phases.append(request(owner, client, "up"))
            phases.append(request(owner, client, "withdraw"))
        elif fault == "abort":
            phases.append(request(owner, client, "abort"))
        elif fault in ("close", "renewed-lease-before-read"):
            owner.close()
        else:
            damage(model=model, owner=owner, client=client, fault=fault)
            owner.last_focus = 0
            deadline = time.monotonic() + 3
            while (
                owner.control is not None
                and not owner.control.closed
                and time.monotonic() < deadline
            ):
                owner.tick()
                time.sleep(0.001)
    except (OSError, RuntimeError, InterruptedError, ExceptionGroup) as error:
        result["refused"] = type(error).__name__
        result["reason"] = str(error)
        result["error_trace"] = traceback.format_exc()
    result["phase_receipts"] = [
        {"phase": item.get("phase"), "observations": item.get("observations")}
        for item in phases
    ]
    result["observation_descriptors_closed"] = all(
        descriptor_closed(descriptor) for descriptor in descriptors_to_close
    )
    result["observation_descriptor_count"] = len(descriptors_to_close)
    return result


def exercise(root: Path, fault: str) -> dict[str, object]:
    """Observe one real owner/control lifetime and summarize behavior, not wiring."""
    before = len(tuple(Path("/proc/self/fd").iterdir()))
    with ExitStack() as boundary:
        model = InputModel(root, fault)
        boundary.callback(model.close)
        result: dict[str, object] = {
            "fault": fault,
            "scope": "ordinary resources; modeled input/stock boundaries",
        }
        final_node = model.node(path=Path("final"), devt=0, gid=0)
        final_publisher = model.publisher(
            syspath=root,
            node=final_node.path,
            devt=0,
            valid=lambda: True,
            required_class="ID_INPUT_KEY",
        )
        final = OrdinaryFinal(
            process=model.compositor, node=final_node, publisher=final_publisher
        )
        boundary.callback(final.close)
        owner: BoundaryDiagnostic | None = None
        client: subprocess.Popen[bytes] | None = None
        lock = root / "keyboard-inspection.lock"
        lock.touch(mode=0o600)
        boundary.enter_context(
            patch.object(diagnostics, "_KEYBOARD_INSPECTION_LOCK", str(lock))
        )
        boundary.enter_context(patch.object(keyboard, "HOME", model.home))
        boundary.enter_context(
            patch.object(
                keyboard,
                "load_keyboard_request",
                lambda _: record(root / "request.json"),
            )
        )
        boundary.enter_context(patch.object(keyboard, "EventNode", model.node))
        boundary.enter_context(patch.object(keyboard, "UdevPublisher", model.publisher))
        boundary.enter_context(
            patch.object(
                keyboard,
                "_record_metadata",
                lambda publisher: metadata(publisher, root),
            )
        )
        boundary.enter_context(
            patch.object(
                keyboard,
                "final_input_descriptors",
                lambda pid, info: descriptors(pid, info, admitted=model.final_writer),
            )
        )
        boundary.enter_context(
            patch.object(
                keyboard, "device_identity", lambda _: ("event-local-keyboard", 0)
            )
        )
        boundary.enter_context(patch.object(keyboard, "read_ioctl_bits", model.bits))
        boundary.enter_context(
            patch.object(keyboard, "open_udev_monitor", lambda: model)
        )
        # pidfd_getfd/UI_GET_SYSNAME cannot attest a pipe as UInput. Only this
        # creator-inspection boundary is modeled; holder/process pins stay real.
        boundary.enter_context(
            patch.object(
                OwnedProcess,
                "duplicate",
                lambda *_: os.open("/dev/null", os.O_RDONLY | os.O_CLOEXEC),
            )
        )
        boundary.enter_context(
            patch.object(keyboard, "sysname", lambda _: "input-local-keyboard")
        )
        try:
            owner = BoundaryDiagnostic(model, final)
            client = child("client", root / "keyboard.sock")
            initial = record(root / "keyboard.json")
            result.update(
                run_cycle(model=model, owner=owner, client=client, fault=fault)
            )
            receipt = record(root / "keyboard.json")
            result.update(
                receipt=receipt,
                processes={
                    "owner": os.getpid(),
                    "frontend": model.frontend.pid,
                    "client": client.pid,
                    "holder": model.holder.pid if model.holder is not None else None,
                },
                final_unchanged=initial["final"] == receipt["final"],
                trace=list(model.trace),
                holder_reaped=model.holder is not None
                and model.holder.poll() is not None,
                owned_source_absent=not (root / "event-local-keyboard").exists(),
                owned_metadata_absent=not (root / "c13:72").exists(),
                final_exists=final_node.path.exists(),
                holder_lease_observed=model.holder_lease_observed,
                lease_observations=list(model.lease_observations),
                lease_replacement=model.lease_replacement,
            )
            result["holder_stderr"] = (root / "holder.stderr").read_text()
            result["holder_exit"] = (
                model.holder.returncode if model.holder is not None else None
            )
        finally:
            with ExitStack() as cleanup:
                if client is not None:
                    cleanup.callback(stop, client)
                if owner is not None:
                    cleanup.callback(owner.close)
    result["foreign_preserved"] = all(
        path.exists() and path.read_bytes() == b"foreign-owned-by-case"
        for path in model.foreign_paths
    )
    result["descriptor_delta"] = len(tuple(Path("/proc/self/fd").iterdir())) - before
    return result


def damage(
    *,
    model: InputModel,
    owner: BoundaryDiagnostic,
    client: subprocess.Popen[bytes],
    fault: str,
) -> None:
    """Introduce meaningful lifetime changes through real resources or stock facts."""
    if fault == "cancel":
        model.cancelled = True
    elif fault in ("lease", "lease-revoked"):
        model.revoke_lease(expired=fault == "lease")
    elif fault == "focus":
        model.focus["active"] = False
    elif fault == "frontend-death":
        model.frontend.terminate()
        model.frontend.wait(timeout=3)
    elif fault == "client-death":
        client.terminate()
        client.wait(timeout=3)
    elif fault == "holder-death" and model.holder is not None:
        model.holder.send_signal(signal.SIGTERM)
        model.holder.wait(timeout=3)
    elif fault == "request":
        model.root.joinpath("request.json").write_text("{}")
    elif fault in ("foreign-node", "foreign-socket", "foreign-metadata"):
        paths = {
            "foreign-node": "event-local-keyboard",
            "foreign-socket": "keyboard.sock",
            "foreign-metadata": "c13:72",
        }
        path = model.root / paths[fault]
        path.rename(model.root / "retained-original")
        path.write_bytes(b"foreign-owned-by-case")
        model.foreign_paths.append(path)
        owner.close()
    elif fault == "final-replaced":
        path = model.root / "final"
        path.rename(model.root / "retained-final")
        path.write_bytes(b"foreign-owned-by-case")
        model.foreign_paths.append(path)
    else:
        message = "Unknown lifecycle case"
        raise ValueError(message)


def main() -> None:
    """Own the complete root-only temporary parent, including failure cleanup."""
    role = sys.argv[1]
    if role in ("client", "frontend"):
        actor(role, Path(sys.argv[2]))
        return
    with tempfile.TemporaryDirectory(
        prefix="keyboard-lifecycle-", dir="/run"
    ) as directory:
        sys.stdout.write(json.dumps(exercise(Path(directory), role)) + "\n")


if __name__ == "__main__":
    main()
