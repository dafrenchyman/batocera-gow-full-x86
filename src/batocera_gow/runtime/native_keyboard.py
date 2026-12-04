"""Own the opt-in, single-cycle KEY_MENU fixture, never production input.

Only the fixed holder opens UInput. The root session owns its node, stock udev
publication and independent readers. Creator inspection duplicates are bounded
by try/finally and are never retained in a Source.
"""

import asyncio
import errno
import fcntl
import importlib
import json
import os
import re
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import Protocol, runtime_checkable

from .input_transport import (
    LIBC,
    EventNode,
    OwnedProcess,
    Source,
    device_identity,
    final_input_descriptors,
    process_stat,
    sysname,
)
from .native_diagnostics import (
    DiagnosticError,
    _native_init_identity,
    _require_lease,
    bus_connection_identity,
    frontend_ready_flag,
    native_keyboard_inspection,
    native_keyboard_observation,
)
from .native_frontend import (
    KEYBOARD_MAX_MESSAGE,
    KEYBOARD_MAX_RESPONSE,
    KEYBOARD_PHASES,
    STOCK_KEYBOARD,
    USER_KEYBOARD,
    _frontend_identity,
    active_frontend,
    inspect_keyboard_configuration,
    keyboard_control_pairs,
    parse_phase,
)
from .stock_hotkeys import confine_service
from .udev_input import UdevPublisher

ROOT = Path("/run/gow-full-x86-native")
HOME = Path("/home/retro")
MAX_RECEIPT = 65536
MAX_SOURCE_LIFETIME = 30
CONTROL_FILE_MODE = 0o600
FOCUS_INTERVAL = 0.2
PAIR_SIZE = 2
KEY_SPACE = 57
UNIX_SOCKET_FIELDS = 8
MAX_KERNEL_EVENTS = 16
SYN_DROPPED = 3
HOLDER_ARGC = 3
HOLDER_EDGES = ("down", "up")
_EVENT = struct.Struct("llHHi")


def prepare_keyboard_inspection(root: Path = ROOT) -> None:
    """Create the opt-in root lock before any published creator inspection."""
    descriptor = os.open(
        root / "keyboard-inspection.lock",
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
    finally:
        os.close(descriptor)


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Keyboard control object required"
        raise DiagnosticError(message)
    return {str(key): item for key, item in value.items()}


def filesystem_identity(info: os.stat_result) -> list[int]:
    """Return the same owner/type inode pin used by the host's native state."""
    return [
        info.st_dev,
        info.st_ino,
        stat.S_IFMT(info.st_mode),
        info.st_uid,
        info.st_gid,
    ]


def process_receipt(process: OwnedProcess) -> dict[str, object]:
    """Observe a still-pinned live process's kernel and executable identities."""
    if not process.valid():
        raise ProcessLookupError(process.pid)
    try:
        namespace = Path(f"/proc/{process.pid}/ns/pid").stat()
        executable = Path(f"/proc/{process.pid}/exe").stat()
        parent, start = process_stat(process.pid)
    except FileNotFoundError as error:
        raise ProcessLookupError(process.pid) from error
    value: dict[str, object] = {
        "pid": process.pid,
        "parent": parent,
        "start": start,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }
    if parent != process.parent or start != process.start or not process.valid():
        raise ProcessLookupError(process.pid)
    return value


def _root_file(path: Path, limit: int) -> tuple[bytes, os.stat_result]:
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_nlink != 1
            or info.st_mode & 0o022
            or info.st_size > limit
        ):
            message = "Unsafe root keyboard control file"
            raise DiagnosticError(message)
        data = stream.read(limit + 1)
        if len(data) > limit:
            message = "Oversized keyboard control file"
            raise DiagnosticError(message)
        return data, info


def load_keyboard_request(
    env: Mapping[str, str], home: Path = HOME
) -> dict[str, object]:
    """Validate the keyboard request against this exact native init and home."""
    return load_native_request(
        env, prefix="GOW_NATIVE_KEYBOARD", filename="keyboard-request.json", home=home
    )


def load_native_request(
    env: Mapping[str, str], *, prefix: str, filename: str, home: Path = HOME
) -> dict[str, object]:
    """Read a fixed root-seeded diagnostic binding through pinned directories.

    Callers supply installed literal names, never request-controlled paths. The
    host seeds the file only after independent owned-container inspection.
    """
    with ExitStack() as handles:
        directory = os.open(
            home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        handles.callback(os.close, directory)
        control = os.open(
            ".native-control",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        handles.callback(os.close, control)
        info = os.fstat(control)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = "Unsafe root keyboard control directory"
            raise DiagnosticError(message)
        # Resolve through the pinned directory descriptors, not a second path walk.
        control_path = Path(f"/proc/self/fd/{control}")
        raw, request_info = _root_file(control_path / filename, KEYBOARD_MAX_MESSAGE)
        if stat.S_IMODE(request_info.st_mode) != CONTROL_FILE_MODE:
            message = "Keyboard request must be root-only"
            raise DiagnosticError(message)
        value = _object(json.loads(raw, object_pairs_hook=keyboard_control_pairs))
        expected = {
            "run_id": env.get(prefix + "_RUN"),
            "image": env.get(prefix + "_IMAGE"),
            "build_id": env.get(prefix + "_BUILD_ID"),
            "token": env.get(prefix + "_OWNER"),
        }
        keys = {"schema", "container_id", "home", "control", "init", *expected}
        if (
            set(value) != keys
            or type(value.get("schema")) is not int
            or value["schema"] != 1
            or any(not text or value.get(key) != text for key, text in expected.items())
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", str(value.get("run_id")))
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(value.get("image")))
            or not re.fullmatch(r"[0-9a-f]{64}", str(value.get("container_id")))
            or not re.fullmatch(r"[0-9a-f]{32}", str(value.get("build_id")))
            or value.get("home") != filesystem_identity(os.fstat(directory))
            or value.get("control") != filesystem_identity(info)
            or value.get("init") != _native_init_identity()
        ):
            message = "Keyboard request binding differs from owned native session"
            raise DiagnosticError(message)
        marker, _ = _root_file(
            Path(f"/proc/self/fd/{directory}/.native-owner"), KEYBOARD_MAX_MESSAGE
        )
        if marker != str(value["token"]).encode():
            message = "Keyboard owner marker differs"
            raise DiagnosticError(message)
        return value


class KeyboardControl:
    """Own one credential-pinned Unix client and enforce the one-cycle grammar.

    The callbacks are the public lifetime seam. Any malformed request, callback
    failure, EOF, peer replacement, lease loss or close runs abort unconditionally.
    """

    def __init__(  # noqa: PLR0913 - exact peer identity and four lifecycle callbacks are deliberately explicit.
        self,
        *,
        path: Path,
        uid: int,
        gid: int,
        admit: Callable[[OwnedProcess], None],
        guard: Callable[[], None],
        perform: Callable[[str], dict[str, object]],
        abort: Callable[[], None],
    ) -> None:
        """Create a fresh endpoint; borrow callbacks and own every socket/pidfd."""
        self.path, self.uid, self.gid = path, uid, gid
        self.admit, self.guard, self.perform, self.abort = admit, guard, perform, abort
        self.connection: socket.socket | None = None
        self.peer: OwnedProcess | None = None
        self.peer_identity: dict[str, object] | None = None
        self.buffer = bytearray()
        self.index = 0
        self.closed = False
        self._aborted = False
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.identity: tuple[int, int] | None = None
        try:
            self.listener.bind(str(path))
            info = path.lstat()
            self.identity = info.st_dev, info.st_ino
            os.chown(path, os.geteuid(), gid, follow_symlinks=False)
            path.chmod(0o660, follow_symlinks=False)
            self.listener.listen(1)
            self.listener.settimeout(0)
        except BaseException:
            self.close()
            raise

    def tick(self) -> None:
        """Consume at most one bounded request without blocking ordinary startup."""
        if self.closed:
            return
        try:
            self._tick()
        except BaseException:
            self.close()
            raise

    def _accept(self) -> socket.socket | None:
        try:
            connection, _ = self.listener.accept()
        except BlockingIOError:
            return None
        self.connection = connection
        pid, uid, gid = struct.unpack(
            "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if (uid, gid) != (self.uid, self.gid):
            message = "Keyboard client credentials differ"
            raise DiagnosticError(message)
        self.peer = OwnedProcess(pid)
        self.admit(self.peer)
        self.peer_identity = process_receipt(self.peer)
        connection.settimeout(0)
        self.listener.close()
        return connection

    def _abort(self) -> None:
        if not self._aborted:
            self._aborted = True
            self.abort()

    def _perform_phase(self, phase: str) -> dict[str, object]:
        if phase == "abort":
            self._abort()
            return {"schema": 1, "phase": "withdrawn"}
        if (
            self.index >= len(KEYBOARD_PHASES) - 1
            or phase != KEYBOARD_PHASES[self.index]
        ):
            message = "Keyboard phase sequence differs"
            raise DiagnosticError(message)
        if phase != "withdraw":
            self.guard()
        result = self.perform(phase)
        self.index += 1
        return result

    def _tick(self) -> None:
        connection = self.connection or self._accept()
        if connection is None:
            return
        if self.peer is None or process_receipt(self.peer) != self.peer_identity:
            message = "Keyboard client identity changed"
            raise DiagnosticError(message)
        try:
            data = connection.recv(KEYBOARD_MAX_MESSAGE + 1)
        except BlockingIOError:
            self.guard()
            return
        if not data:
            self.close()
            return
        self.buffer.extend(data)
        if len(self.buffer) > KEYBOARD_MAX_MESSAGE:
            message = "Keyboard request exceeded bound"
            raise DiagnosticError(message)
        if b"\n" not in self.buffer:
            self.guard()
            return
        phase = parse_phase(bytes(self.buffer))
        self.buffer.clear()
        result = self._perform_phase(phase)
        connection.settimeout(2)
        response = (json.dumps(result) + "\n").encode()
        if len(response) > KEYBOARD_MAX_RESPONSE:
            message = "Keyboard root response exceeded bound"
            raise DiagnosticError(message)
        connection.sendall(response)
        connection.settimeout(0)
        if phase in ("withdraw", "abort"):
            self.close()

    def close(self) -> None:
        """Abort before closing pins and remove only this endpoint's inode."""
        if self.closed:
            return
        self.closed = True
        try:
            self._abort()
        finally:
            if self.connection is not None:
                self.connection.close()
            self.listener.close()
            if self.peer is not None:
                self.peer.close()
            with suppress(FileNotFoundError):
                info = self.path.lstat()
                if (info.st_dev, info.st_ino) == self.identity:
                    self.path.unlink()


def _send(connection: socket.socket, value: dict[str, object]) -> None:
    connection.sendall((json.dumps(value) + "\n").encode())


def _receive(connection: socket.socket) -> dict[str, object]:
    data = bytearray()
    while not data.endswith(b"\n"):
        block = connection.recv(min(1024, KEYBOARD_MAX_MESSAGE + 1 - len(data)))
        if not block or len(data) + len(block) > KEYBOARD_MAX_MESSAGE:
            message = "Holder channel closed or oversized"
            raise DiagnosticError(message)
        data.extend(block)
    return _object(json.loads(data, object_pairs_hook=keyboard_control_pairs))


def _emit_menu(descriptor: int, *, down: bool) -> None:
    """Write exactly one KEY_MENU edge and SYN, refusing a partial kernel write."""
    payload = _EVENT.pack(0, 0, 1, 139, int(down)) + _EVENT.pack(0, 0, 0, 0, 0)
    if os.write(descriptor, payload) != len(payload):
        message = "Incomplete fixed keyboard kernel write"
        raise OSError(errno.EIO, message)


def _holder_cycle(
    *, connection: socket.socket, creator: int, expires: float, lease: Path
) -> None:
    stage = 0
    held = False
    try:
        while True:
            if time.monotonic() >= expires:
                message = "Fixed keyboard holder lifetime expired"
                raise InterruptedError(message)
            if not select.select([connection], [], [], 0.2)[0]:
                _require_lease(lease)
                continue
            request = _receive(connection)
            if set(request) != {"phase"}:
                message = "Invalid fixed holder operation"
                raise DiagnosticError(message)
            phase = request["phase"]
            if phase == "abort":
                if held:
                    _emit_menu(creator, down=False)
                    held = False
                _send(connection, {"phase": "neutral"})
                if _receive(connection) != {"phase": "destroy"}:
                    message = "Invalid holder destruction acknowledgement"
                    raise DiagnosticError(message)
                return
            _require_lease(lease)
            if stage >= len(HOLDER_EDGES) or phase != HOLDER_EDGES[stage]:
                message = "Holder input cycle already consumed"
                raise DiagnosticError(message)
            held = phase == "down"
            _emit_menu(creator, down=held)
            stage += 1
            _send(connection, {"phase": phase})
    finally:
        if held:
            _emit_menu(creator, down=False)


def _holder_lease(resources: ExitStack) -> Path:
    """Pin the renewable lease's root-controlled directory before confinement."""
    # The app owns its 0750 home. Cap-free UID0 cannot traverse it, so retain
    # only the root-controlled directory, not an obsolete renewable file.
    control = os.open(
        HOME / ".native-control",
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
    )
    resources.callback(os.close, control)
    info = os.fstat(control)
    if info.st_uid != 0 or info.st_mode & 0o022:
        message = "Keyboard lease directory is not root-controlled"
        raise DiagnosticError(message)
    return Path(f"/proc/self/fd/{control}/lease")


def run_holder(descriptor: int) -> None:
    """Create one fixed KEY_MENU source only after irreversible confinement.

    This role accepts only an inherited socket and a validated run identifier.
    Root owns node/metadata publication. Handled EOF, lease loss and TERM release
    the source. PDEATHSIG is best effort: fatal PID1/SIGKILL is failed acceptance,
    not a guarantee that Python cleanup, ordered REMOVE or neutral proof executes.
    """
    parent = os.getppid()
    with ExitStack() as resources, socket.socket(fileno=descriptor) as connection:
        connection.settimeout(3)
        seed = _receive(connection)
        run_id = seed.get("run_id")
        if (
            set(seed) != {"run_id"}
            or not isinstance(run_id, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run_id)
        ):
            message = "Invalid fixed holder seed"
            raise DiagnosticError(message)
        if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
            message = "Keyboard holder requires root identity"
            raise DiagnosticError(message)

        # Install the handler before arming PDEATHSIG and close its setup race.
        def terminate(number: int, frame: object) -> None:
            del number, frame
            message = "Keyboard holder parent or lifetime ended"
            raise InterruptedError(message)

        signal.signal(signal.SIGTERM, terminate)
        signal.signal(signal.SIGINT, terminate)
        if LIBC.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != parent:
            message = "Keyboard holder parent changed"
            raise DiagnosticError(message)
        lease = _holder_lease(resources)
        confine_service(uid=0, gid=0, groups=[])
        if LIBC.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != parent:
            message = "Confined keyboard holder parent changed"
            raise DiagnosticError(message)
        expires = time.monotonic() + MAX_SOURCE_LIFETIME
        creator = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        created = False
        try:
            fcntl.ioctl(creator, 0x40045564, 1)  # UI_SET_EVBIT(EV_KEY)
            fcntl.ioctl(creator, 0x40045565, 139)  # UI_SET_KEYBIT(KEY_MENU)
            name = "gow-key-menu-" + run_id
            setup = struct.pack("HHHH80sI", 3, 0, 0, 1, name.encode(), 0)
            fcntl.ioctl(creator, 0x405C5503, setup)  # UI_DEV_SETUP
            fcntl.ioctl(creator, 0x5501)  # UI_DEV_CREATE
            created = True
            _send(
                connection,
                {
                    "creator_fd": creator,
                    "creator_fd_flags": fcntl.fcntl(creator, fcntl.F_GETFD),
                    "creator_status_flags": fcntl.fcntl(creator, fcntl.F_GETFL),
                    "sysname": sysname(creator),
                    "name": name,
                    "dumpable": int(LIBC.prctl(3, 0, 0, 0, 0)),
                },
            )
            _holder_cycle(
                connection=connection, creator=creator, expires=expires, lease=lease
            )
        finally:
            try:
                if created:
                    fcntl.ioctl(creator, 0x5502)  # UI_DEV_DESTROY
            finally:
                os.close(creator)


@runtime_checkable
class UdevMonitor(Protocol):
    """The actual stock pyudev monitor's small synchronous observation API."""

    def filter_by(self, subsystem: str) -> None:
        """Select only kernel input-device observations."""
        ...

    def start(self) -> None:
        """Begin the actual netlink monitor before source publication."""
        ...

    def poll(self, timeout: float) -> object:
        """Read one bounded actual udev event."""
        ...


@runtime_checkable
class ContextFactory(Protocol):
    """Construct the stock libudev context only inside the opt-in fixture."""

    def __call__(self) -> object:
        """Construct the actual installed libudev context."""
        ...


@runtime_checkable
class MonitorFactory(Protocol):
    """Construct a real udev-netlink monitor, never an event substitute."""

    def __call__(self, context: object) -> UdevMonitor:
        """Bind the actual udev netlink monitor to that context."""
        ...


def _monitor() -> UdevMonitor:
    module = importlib.import_module("pyudev")
    context: object = module.Context
    monitor: object = module.Monitor.from_netlink
    if not isinstance(context, ContextFactory) or not isinstance(
        monitor, MonitorFactory
    ):
        message = "Stock udev monitor API unavailable"
        raise DiagnosticError(message)
    result = monitor(context())
    result.filter_by(subsystem="input")
    result.start()
    return result


def _bits(descriptor: int, request: int, size: int) -> list[int]:
    data = bytearray(size)
    fcntl.ioctl(descriptor, request, data, True)  # noqa: FBT003 - ioctl's mutation flag is positional-only.
    return [index for index in range(size * 8) if data[index // 8] & (1 << (index % 8))]


def _metadata(source: Source) -> dict[str, object]:
    if source.udev is None or source.udev.record is None:
        message = "Final publication is absent"
        raise DiagnosticError(message)
    return _record_metadata(source.udev)


def _record_metadata(publisher: UdevPublisher) -> dict[str, object]:
    record = publisher.record
    if record is None or record.identity is None:
        message = "Keyboard metadata is absent"
        raise DiagnosticError(message)
    return {
        "path": "/run/udev/data/" + record.name,
        "identity": list(record.identity),
        "bytes": record.content.decode("ascii"),
    }


class KeyboardDiagnostic:
    """Keep diagnostic source lifetime strictly inside the stock daemon lifetime."""

    def __init__(  # noqa: PLR0913 - explicit owner, final, compositor, app identity and fixed helper boundary.
        self,
        *,
        env: Mapping[str, str],
        uid: int,
        gid: int,
        focus_command: Sequence[str],
        final: Source,
        compositor: OwnedProcess,
        check: Callable[[], None],
        root: Path = ROOT,
    ) -> None:
        """Pin the existing final and expose only a one-client diagnostic control."""
        if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
            message = "Keyboard diagnostic requires the existing root owner"
            raise DiagnosticError(message)
        self.env, self.uid, self.gid = dict(env), uid, gid
        self.focus_command = list(focus_command)
        self.final, self.compositor, self.check = final, compositor, check
        self.role_env = {
            "PATH": "/usr/bin:/usr/sbin:/bin:/sbin",
            "HOME": "/userdata/system",
            "LANG": "C.UTF-8",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": "/opt/gow-full-x86",
            "DBUS_SYSTEM_BUS_ADDRESS": env["DBUS_SYSTEM_BUS_ADDRESS"],
        }
        self.root = root
        self.binding: dict[str, object] | None = None
        self.client: OwnedProcess | None = None
        self.client_env: dict[str, str] = {}
        self.client_identity: dict[str, object] | None = None
        self.focus: dict[str, object] | None = None
        self.display: dict[str, object] | None = None
        self.frontend: OwnedProcess | None = None
        self.frontend_identity: dict[str, object] | None = None
        self.holder: subprocess.Popen[bytes] | None = None
        self.holder_pin: OwnedProcess | None = None
        self.channel: socket.socket | None = None
        self.node: EventNode | None = None
        self.reader: int | None = None
        self.final_reader: int | None = None
        self.publisher: UdevPublisher | None = None
        self.monitor: UdevMonitor | None = None
        self.context_pin: dict[str, object] | None = None
        self.phase = "absent"
        self.holder_receipt: dict[str, object] | None = None
        self.source_receipt: dict[str, object] | None = None
        self.raw_events: list[list[int]] = []
        self.final_events: list[list[int]] = []
        self.observations: dict[str, object] = {
            "add": None,
            "remove": None,
            "details_admitted": None,
            "details_withdrawn": None,
            "raw": self.raw_events,
            "final": self.final_events,
            "neutral": True,
        }
        self.history: list[dict[str, object]] = []
        self.root_phases: list[dict[str, object]] = []
        self.cleanup: dict[str, object] = {}
        self.closed = False
        self._inspection_held = False
        self.last_focus = 0.0
        self.expires: float | None = None
        self.supervisor = OwnedProcess(os.getpid())
        self.final_receipt: dict[str, object] = {}
        self.control: KeyboardControl | None = None
        try:
            self.final_receipt = self._final_receipt()
            self._publish()
            self.control = KeyboardControl(
                path=root / "keyboard.sock",
                uid=uid,
                gid=gid,
                admit=self._admit,
                guard=self._guard,
                perform=self._perform,
                abort=self.withdraw,
            )
        except BaseException:
            self.close()
            raise

    @contextmanager
    def _inspection(self) -> Iterator[None]:
        """Reuse only this single-threaded owner's held transition lock."""
        if self._inspection_held:
            yield
            return
        with native_keyboard_inspection():
            self._inspection_held = True
            try:
                yield
            finally:
                self._inspection_held = False

    def _final_receipt(self) -> dict[str, object]:
        source = self.final
        with self._inspection():
            valid = source.valid()
        if (
            source.node is None
            or source.creator is None
            or source.reader is None
            or not valid
        ):
            message = "Final keyboard is not pinned for diagnostic"
            raise DiagnosticError(message)
        descriptors = final_input_descriptors(
            self.compositor.pid, source.node.path.stat()
        )
        if len(descriptors) != 1:
            message = "Final keyboard is not solely admitted"
            raise DiagnosticError(message)
        return {
            "source_pid": source.process.pid,
            "start": source.process.start,
            "creator_fd": source.number,
            "supervisor_creator_fd": source.creator,
            "sysname": source.sysname,
            "name": source.name,
            "devt": source.devt,
            "node": str(source.node.path),
            "node_identity": list(source.node.identity or ()),
            "metadata": _metadata(source),
            "input_fds": descriptors,
            "relative_capabilities": _bits(source.reader, 0x80804522, 128),
            "compositor_pid": self.compositor.pid,
            "compositor_start": self.compositor.start,
        }

    def _publish(self) -> dict[str, object]:
        with self._inspection():
            return self._publish_locked()

    def _publish_locked(self) -> dict[str, object]:
        value: dict[str, object] = {
            "schema": 1,
            "binding": self.binding,
            "phase": self.phase,
            "supervisor": process_receipt(self.supervisor),
            "holder": self.holder_receipt,
            "source": self.source_receipt,
            "final": self.final_receipt,
            "client": self.client_identity,
            "focus": self.focus,
            "observations": self.observations,
            "cleanup": self.cleanup,
            "history": self.history,
            "root_phases": self.root_phases,
        }
        content = (json.dumps(value, sort_keys=True) + "\n").encode()
        if len(content) > MAX_RECEIPT:
            message = "Keyboard receipt exceeded bound"
            raise DiagnosticError(message)
        path = self.root / "keyboard.json"
        temporary = self.root / ".keyboard.json"
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o644,
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fchmod(stream.fileno(), 0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return value

    def _admit(self, client: OwnedProcess) -> None:
        self.binding = load_keyboard_request(self.env)
        self.client = client
        self.client_identity = process_receipt(client)
        self._ancestry(client.pid)
        command = Path(f"/proc/{client.pid}/cmdline").read_bytes().split(b"\0")
        if command != [
            os.fsencode(sys.executable),
            b"/opt/gow-full-x86/native_frontend.py",
            b"",
        ]:
            message = "Keyboard control peer is not the fixed frontend observer"
            raise DiagnosticError(message)
        self.expires = time.monotonic() + MAX_SOURCE_LIFETIME
        raw = Path(f"/proc/{client.pid}/environ").read_bytes()
        if len(raw) > MAX_RECEIPT:
            message = "Keyboard client environment exceeded bound"
            raise DiagnosticError(message)
        values = dict(item.split(b"=", 1) for item in raw.split(b"\0") if b"=" in item)
        for key in ("DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY"):
            text = values.get(key.encode())
            if text is not None:
                self.client_env[key] = text.decode()
        if not self.client_env.get("WAYLAND_DISPLAY") or not self.client_env.get(
            "XDG_RUNTIME_DIR"
        ):
            message = "Keyboard client has no authenticated inner Wayland display"
            raise DiagnosticError(message)
        self.display = self._display_receipt()
        self.focus = self._observe_focus()
        frontend_pid = self.focus.get("pid")
        if type(frontend_pid) is not int:
            message = "Keyboard active frontend PID absent"
            raise DiagnosticError(message)
        self.frontend = OwnedProcess(frontend_pid)
        self.frontend_identity = process_receipt(self.frontend)
        self._ancestry(frontend_pid)
        if Path(f"/proc/{frontend_pid}/exe").resolve().name != "emulationstation":
            message = "Keyboard active client is not stock ES"
            raise DiagnosticError(message)
        self._guard()
        self._publish()

    def _display_receipt(self) -> dict[str, object]:
        runtime = Path(self.client_env["XDG_RUNTIME_DIR"])
        display = self.client_env["WAYLAND_DISPLAY"]
        path = Path(display) if Path(display).is_absolute() else runtime / display
        if path.parent != runtime or runtime.resolve(strict=True) != runtime:
            message = "Keyboard Wayland socket is outside the owned runtime"
            raise DiagnosticError(message)
        info = path.lstat()
        matches = []
        for line in Path("/proc/net/unix").read_text().splitlines()[1:]:
            fields = line.split()
            if (
                len(fields) == UNIX_SOCKET_FIELDS
                and fields[7] == str(path)
                and fields[5] == "01"
            ):
                matches.append(fields[6])
        if (
            len(matches) != 1
            or not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != self.uid
        ):
            message = "Keyboard Wayland listener identity is absent"
            raise DiagnosticError(message)
        target = "socket:[" + matches[0] + "]"
        owned = False
        for descriptor in Path(f"/proc/{self.compositor.pid}/fd").iterdir():
            try:
                owned = str(descriptor.readlink()) == target
            except FileNotFoundError:
                continue
            if owned:
                break
        if not owned:
            message = "Keyboard Wayland socket is not owned by the pinned compositor"
            raise DiagnosticError(message)
        return {
            "path": str(path),
            "identity": filesystem_identity(info),
            "listener_inode": int(matches[0]),
        }

    def _ancestry(self, pid: int) -> None:
        seen: set[int] = set()
        while pid != 1:
            if pid <= 1 or pid in seen:
                message = "Keyboard client is outside owned init ancestry"
                raise DiagnosticError(message)
            seen.add(pid)
            fields = _status(pid)
            if (
                fields.get("Uid", "").split() != [str(self.uid)] * 4
                or fields.get("Gid", "").split() != [str(self.gid)] * 4
                or fields.get("NoNewPrivs") != "1"
                or any(
                    int(fields.get(key, "-1"), 16) != 0
                    for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
                )
                or "0" in fields.get("Groups", "").split()
            ):
                message = "Keyboard client lost confined application identity"
                raise DiagnosticError(message)
            pid, _ = process_stat(pid)
            # The root native session is the allowed boundary for app descendants.
            if pid == self.supervisor.pid:
                break
        if self.binding is None or self.binding.get("init") != _native_init_identity():
            message = "Keyboard owned init binding changed"
            raise DiagnosticError(message)

    def _observe_focus(self) -> dict[str, object]:
        with self._inspection():
            return self._observe_focus_locked()

    def _observe_focus_locked(self) -> dict[str, object]:
        result = subprocess.run(  # noqa: S603 - fixed generated setpriv argv runs only the immutable focus role.
            self.focus_command,
            env={**self.role_env, **self.client_env},
            cwd="/opt/gow-full-x86",
            capture_output=True,
            timeout=3,
            check=True,
        )
        if len(result.stdout) > MAX_RECEIPT:
            message = "Keyboard focus observation exceeded bound"
            raise DiagnosticError(message)
        self.last_focus = time.monotonic()
        return _object(json.loads(result.stdout))

    def _guard(self, *, force_focus: bool = False) -> None:
        self.check()
        if self.binding is None:
            return
        if self.expires is None or time.monotonic() >= self.expires:
            message = "Keyboard fixed source lifetime expired"
            raise InterruptedError(message)
        if load_keyboard_request(self.env) != self.binding:
            message = "Keyboard request changed"
            raise DiagnosticError(message)
        _require_lease(HOME / ".native-control/lease")
        if self._display_receipt() != self.display:
            message = "Keyboard pinned Wayland listener changed"
            raise DiagnosticError(message)
        if not self.compositor.valid() or self._final_receipt() != self.final_receipt:
            message = "Keyboard same-final identity or admission changed"
            raise DiagnosticError(message)
        if self.client is None or process_receipt(self.client) != self.client_identity:
            message = "Keyboard control client changed"
            raise DiagnosticError(message)
        self._ancestry(self.client.pid)
        if (
            self.frontend is not None
            and process_receipt(self.frontend) != self.frontend_identity
        ):
            message = "Keyboard focused frontend died"
            raise DiagnosticError(message)
        if (
            force_focus or time.monotonic() - self.last_focus >= FOCUS_INTERVAL
        ) and self._observe_focus() != self.focus:
            message = "Keyboard frontend focus, flag or effective binding changed"
            raise DiagnosticError(message)
        if self.holder_pin is not None and not self.holder_pin.valid():
            message = "Keyboard source holder died"
            raise DiagnosticError(message)

    def tick(self) -> None:
        """Service only the enabled fixture while the ordinary final stays live."""
        if self.control is not None:
            self.control.tick()

    def _create(self) -> None:
        if self.binding is None:
            message = "Keyboard source has no request binding"
            raise DiagnosticError(message)
        self.monitor = _monitor()
        upstream, downstream = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        self.channel = upstream
        upstream.settimeout(3)
        try:
            command = [
                sys.executable,
                "-m",
                "batocera_gow.runtime.native_keyboard",
                "holder",
                str(downstream.fileno()),
            ]
            self.holder = subprocess.Popen(  # noqa: S603 - immutable holder module and one inherited socket FD, no caller command.
                command,
                env=self.role_env,
                cwd="/opt/gow-full-x86",
                pass_fds=(downstream.fileno(),),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        finally:
            downstream.close()
        self.holder_pin = OwnedProcess(self.holder.pid, self.supervisor)
        _send(upstream, {"run_id": self.binding["run_id"]})
        created = _receive(upstream)
        descriptor = created.get("creator_fd")
        name = created.get("sysname")
        if type(descriptor) is not int or not isinstance(name, str):
            message = "Keyboard holder failed to attest creator"
            raise DiagnosticError(message)
        with self._inspection():
            duplicate = self.holder_pin.duplicate(descriptor)
            try:
                if sysname(duplicate) != name or not stat.S_ISCHR(
                    os.fstat(duplicate).st_mode
                ):
                    message = "Keyboard holder creator differs"
                    raise DiagnosticError(message)
            finally:
                os.close(duplicate)
        self.holder_receipt = {
            **process_receipt(self.holder_pin),
            **created,
            "command": command,
            "credentials": _status(self.holder.pid),
        }
        fields = _object(self.holder_receipt["credentials"])
        if (
            any(str(fields.get(key, "")).split() != ["0"] * 4 for key in ("Uid", "Gid"))
            or any(
                int(str(fields.get(key, "-1")), 16) != 0
                for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
            )
            or fields.get("NoNewPrivs") != "1"
            or created.get("dumpable") != 0
        ):
            message = "Keyboard holder confinement differs"
            raise DiagnosticError(message)
        self._admit_source(name, created, str(self.binding["run_id"]))

    def _admit_source(self, name: str, created: dict[str, object], run_id: str) -> None:
        event, devt = device_identity(name)
        self.node = EventNode(Path("/dev/input") / event, devt, self.gid)
        if not self.node.created:
            message = "Keyboard source node preexisted"
            raise DiagnosticError(message)
        self.reader = self.node.open()
        if self.final.node is None:
            message = "Keyboard final node disappeared"
            raise DiagnosticError(message)
        self.final_reader = self.final.node.open()
        capabilities = {
            "0": _bits(self.reader, 0x80804520, 128),
            "1": _bits(self.reader, 0x80804521, 128),
        }
        if capabilities != {"0": [0, 1], "1": [139]}:
            message = "Keyboard source has unexpected kernel capabilities"
            raise DiagnosticError(message)
        self.source_receipt = {
            "sysname": name,
            "name": created["name"],
            "devt": devt,
            "node": str(self.node.path),
            "node_identity": list(self.node.identity or ()),
            "capabilities": capabilities,
        }
        self.publisher = UdevPublisher(
            syspath=Path("/sys/devices/virtual/input") / name / event,
            node=self.node.path,
            devt=devt,
            valid=self._source_valid,
            required_class="ID_INPUT_KEY",
            _ignored_seat="gow-key-menu-" + run_id,
        )
        self.source_receipt.update(
            {
                "metadata": _record_metadata(self.publisher),
                "udev_properties": self.publisher.properties,
                "classifier_path": self.publisher.classifier_path,
            }
        )
        self.observations["add"] = self._wait_udev("add")
        self.observations["details_admitted"] = self._wait_mapping(present=True)
        self._drain()
        if (
            self.raw_events
            or self.final_events
            or self._active(self.reader)
            or self._active(self.final_reader)
        ):
            message = "Keyboard fixture did not start neutral"
            raise DiagnosticError(message)
        self.phase = "live"

    def _source_valid(self) -> bool:
        if self.holder_pin is None or self.node is None or self.source_receipt is None:
            return False
        if not self.holder_pin.valid():
            return False
        name = str(self.source_receipt["sysname"])
        return device_identity(name) == (
            self.node.path.name,
            self.source_receipt["devt"],
        )

    def _wait_udev(self, action: str, *, cleanup: bool = False) -> dict[str, object]:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if not cleanup:
                self.check()
            if self.monitor is not None:
                device = self.monitor.poll(timeout=0.05)
                device_node = getattr(device, "device_node", None)
                if (
                    device is not None
                    and getattr(device, "action", None) == action
                    and isinstance(device_node, str)
                    and device_node
                    == str(self.node.path if self.node is not None else "")
                ):
                    return {
                        "action": action,
                        "node": device_node,
                        "monotonic_ns": time.monotonic_ns(),
                    }
        message = "Matching keyboard udev notification absent"
        raise DiagnosticError(message)

    def _details(self) -> dict[str, object]:
        with self._inspection():
            return self._details_locked()

    def _details_locked(self) -> dict[str, object]:
        result = subprocess.run(
            [sys.executable, "-m", "batocera_gow.runtime.native_keyboard", "details"],
            env=self.role_env,
            cwd="/opt/gow-full-x86",
            capture_output=True,
            timeout=3,
            check=True,
        )
        if len(result.stdout) > MAX_RECEIPT:
            message = "Stock keyboard details exceeded bound"
            raise DiagnosticError(message)
        value = _object(json.loads(result.stdout))
        if value.get("pid") != self.final.process.pid or value.get("uid") != self.uid:
            message = "Stock keyboard service owner differs"
            raise DiagnosticError(message)
        return value

    def _source_mappings(self, mappings: list[object]) -> list[list[object]]:
        matching = []
        for mapping in mappings:
            if (
                not isinstance(mapping, list)
                or len(mapping) != PAIR_SIZE
                or not isinstance(mapping[0], list)
            ):
                message = "Stock keyboard mapping shape differs"
                raise DiagnosticError(message)
            if mapping[0][0] == str(self.node.path if self.node is not None else ""):
                matching.append(mapping)
        return matching

    def _wait_mapping(
        self, *, present: bool, cleanup: bool = False
    ) -> dict[str, object]:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if not cleanup:
                self.check()
            value = self._details()
            context = value.get("context")
            mappings = value.get("mappings")
            if not isinstance(mappings, list):
                message = "Stock keyboard mappings are absent"
                raise DiagnosticError(message)
            if present and (
                not isinstance(context, list)
                or len(context) != PAIR_SIZE
                or context[0] != "emulationstation"
                or _object(context[1]).get("menu") != KEY_SPACE
            ):
                message = "Stock effective default keyboard context differs"
                raise DiagnosticError(message)
            matching = self._source_mappings(mappings)
            if not present and not matching:
                return value
            if present and len(matching) == 1:
                associations = matching[0][1]
                if (
                    isinstance(associations, list)
                    and len(associations) == PAIR_SIZE
                    and _object(associations[1]) == {"139": "menu"}
                ):
                    pin = {
                        "context": context,
                        "mapping": matching[0],
                    }
                    if self.context_pin is not None and self.context_pin != pin:
                        message = "Stock keyboard admission or context changed"
                        raise DiagnosticError(message)
                    self.context_pin = pin
                    return value
            time.sleep(0.02)
        message = "Stock keyboard mapping admission or revocation absent"
        raise DiagnosticError(message)

    @staticmethod
    def _active(descriptor: int | None) -> list[int]:
        return [] if descriptor is None else _bits(descriptor, 0x80604518, 96)

    def _read_events(self, descriptor: int) -> bytes:
        try:
            data = os.read(descriptor, _EVENT.size * 64)
        except BlockingIOError:
            return b""
        except OSError as error:
            if (
                error.errno == errno.ENODEV
                and descriptor == self.reader
                and self.holder is not None
                and self.holder.poll() is not None
            ):
                return b""
            raise
        if len(data) % _EVENT.size:
            message = "Truncated keyboard kernel event"
            raise DiagnosticError(message)
        return data

    def _drain(self) -> None:
        for descriptor, events in (
            (self.reader, self.raw_events),
            (self.final_reader, self.final_events),
        ):
            if descriptor is None:
                continue
            while True:
                data = self._read_events(descriptor)
                if not data:
                    break
                for seconds, microseconds, type_, code, value in _EVENT.iter_unpack(
                    data
                ):
                    if type_ == 1:
                        events.append([seconds * 1000000 + microseconds, code, value])
                    elif type_ == 0 and code == SYN_DROPPED:
                        message = "Keyboard observation lost kernel events"
                        raise DiagnosticError(message)
                if len(events) > MAX_KERNEL_EVENTS:
                    message = "Unexpected keyboard event volume"
                    raise DiagnosticError(message)

    def _edge(self, phase: str) -> None:
        self._guard()
        self.observations["details"] = self._wait_mapping(present=True)
        if self.channel is None:
            message = "Keyboard holder channel absent"
            raise DiagnosticError(message)
        self._guard(force_focus=True)
        _send(self.channel, {"phase": phase})
        if _receive(self.channel) != {"phase": phase}:
            message = "Keyboard holder phase acknowledgement differs"
            raise DiagnosticError(message)
        expected = [1] if phase == "down" else [1, 0]
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            self._guard()
            self._drain()
            raw = [event[2] for event in self.raw_events]
            final = [event[2] for event in self.final_events]
            if raw == final == expected:
                break
            time.sleep(0.01)
        self._drain()
        if (
            [event[1:] for event in self.raw_events]
            != [[139, value] for value in expected]
            or [event[1:] for event in self.final_events]
            != [[57, value] for value in expected]
            or any(
                raw[0] > final[0]
                for raw, final in zip(self.raw_events, self.final_events, strict=True)
            )
            or self._active(self.reader) != ([139] if phase == "down" else [])
            or self._active(self.final_reader) != ([57] if phase == "down" else [])
        ):
            message = "Raw KEY_MENU and same-final SPACE edges differ"
            raise DiagnosticError(message)
        if phase == "up" and not (
            self.raw_events[0][0]
            <= self.final_events[0][0]
            <= self.raw_events[1][0]
            <= self.final_events[1][0]
        ):
            message = "Keyboard down/up kernel ordering differs"
            raise DiagnosticError(message)
        self.phase = phase
        self.observations["neutral"] = phase == "up"

    def _perform(self, phase: str) -> dict[str, object]:
        with self._inspection():
            try:
                if phase == "idle":
                    self._create()
                elif phase in ("down", "up"):
                    self._edge(phase)
                else:
                    self.withdraw()
                if phase != "withdraw":
                    self._guard(force_focus=True)
                self._publish()
            except BaseException:
                self.withdraw()
                raise
        proof = self._root_observation()
        if len(self.root_phases) >= len(KEYBOARD_PHASES) - 1:
            message = "Keyboard phase history already consumed"
            raise DiagnosticError(message)
        self.root_phases.append(
            {
                key: item
                for key, item in proof.items()
                if key not in ("receipt", "binding")
            }
        )
        self.root_phases[-1]["monotonic_ns"] = time.monotonic_ns()
        self.history.append(
            {
                "phase": self.phase,
                "monotonic_ns": time.monotonic_ns(),
                "raw": [list(event) for event in self.raw_events],
                "final": [list(event) for event in self.final_events],
                "neutral": self.observations["neutral"],
                "root_observation": {
                    key: proof[key]
                    for key in (
                        "phase",
                        "source_live",
                        "holder",
                        "creators",
                    )
                },
            }
        )
        value = self._publish()
        value["root_observation"] = self._root_observation()
        return value

    def _root_observation(self) -> dict[str, object]:
        if self._inspection_held:
            message = "Independent keyboard observation cannot nest a transition lock"
            raise DiagnosticError(message)

        return native_keyboard_observation(
            status=_object(
                json.loads(Path("/run/gow-full-x86-input-transport.json").read_bytes())
            ),
            uinput=Path("/dev/uinput").stat(),
            expected_init=_object(self.binding or {}).get("init"),
            binding=self.binding or {},
        )

    def withdraw(self) -> None:
        """Release/reap the holder and prove removal before the stock daemon stops.

        This never requires an input lease or live/focused frontend. Every cleanup
        action is attempted even if neutralization, notification or proof fails.
        Failure is retained in the receipt and raised, never labeled withdrawn.
        """
        with self._inspection():
            self._withdraw_locked()

    def _neutralize(self, holder: subprocess.Popen[bytes]) -> None:
        if self.channel is not None and holder.poll() is None:
            acknowledgement = None
            try:
                _send(self.channel, {"phase": "abort"})
                acknowledgement = _receive(self.channel)
            except (OSError, DiagnosticError) as error:
                try:
                    holder.wait(timeout=0.3)
                except subprocess.TimeoutExpired as wait_error:
                    raise error from wait_error
            if acknowledgement is not None and acknowledgement != {"phase": "neutral"}:
                message = "Holder neutral acknowledgement differs"
                raise DiagnosticError(message)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            self._drain()
            if not self._active(self.final_reader):
                self.phase = "neutral"
                self.observations["neutral"] = True
                self._publish()
                return
            time.sleep(0.01)
        message = "Final keyboard failed to neutralize before withdrawal"
        raise DiagnosticError(message)

    def _close_channel(self) -> None:
        if self.channel is not None:
            channel, self.channel = self.channel, None
            channel.close()

    def _close_observation_readers(self, errors: list[Exception]) -> None:
        for descriptor in (self.reader, self.final_reader):
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError as error:
                    errors.append(error)
        self.reader = self.final_reader = None
        if self.holder_pin is not None:
            try:
                self.holder_pin.close()
            except Exception as error:  # noqa: BLE001 - retain every teardown failure without preventing remaining cleanup.
                errors.append(error)
            self.holder_pin = None

    def _stop_holder(self, holder: subprocess.Popen[bytes]) -> None:
        try:
            if self.channel is not None and holder.poll() is None:
                _send(self.channel, {"phase": "destroy"})
        finally:
            try:
                self._close_channel()
            finally:
                try:
                    holder.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    holder.kill()
                    holder.wait(timeout=2)

    def _prove_absence(self, holder: subprocess.Popen[bytes]) -> None:
        source = self.source_receipt or {}
        metadata = _object(source.get("metadata", {}))
        syspath = Path("/sys/devices/virtual/input") / str(
            source.get("sysname", ".absent")
        )
        deadline = time.monotonic() + 1
        while syspath.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        while self._active(self.final_reader) and time.monotonic() < deadline:
            time.sleep(0.01)
        self.cleanup = {
            "holder_reaped": holder.poll() is not None,
            "creator_absent": self.holder_pin is None or not self.holder_pin.valid(),
            "node_absent": not os.path.lexists(
                str(source.get("node", "/dev/input/.absent"))
            ),
            "metadata_absent": not os.path.lexists(
                str(metadata.get("path", "/run/udev/data/.absent"))
            ),
            "sysname_absent": not syspath.exists(),
            "mapping_absent": self.observations.get("details_withdrawn") is not None,
            "final_neutral": not self._active(self.final_reader),
            "same_final": self.compositor.valid()
            and self._final_receipt() == self.final_receipt,
        }
        if not all(self.cleanup.values()):
            message = "Keyboard cleanup absence or unchanged-final proof failed"
            raise DiagnosticError(message)

    def _withdraw_locked(self) -> None:
        if self.phase == "withdrawn":
            return
        if self.holder is None:
            self._close_channel()
            self.monitor = None
            return
        errors: list[Exception] = []
        holder = self.holder

        def attempt(action: Callable[[], object]) -> None:
            try:
                action()
            except Exception as error:  # noqa: BLE001 - teardown must attempt every owned resource, then aggregate failures.
                errors.append(error)

        attempt(lambda: self._neutralize(holder))
        if self.publisher is not None:
            publisher, self.publisher = self.publisher, None
            attempt(publisher.close)
            attempt(
                lambda: self.observations.update(
                    {"remove": self._wait_udev("remove", cleanup=True)}
                )
            )
        if self.node is not None:
            attempt(
                lambda: self.observations.update(
                    {
                        "details_withdrawn": self._wait_mapping(
                            present=False, cleanup=True
                        )
                    }
                )
            )

        attempt(lambda: self._stop_holder(holder))
        if self.node is not None:
            attempt(self.node.close)

        attempt(lambda: self._prove_absence(holder))
        self._close_observation_readers(errors)
        self.holder = None
        self.monitor = None
        if not errors:
            self.phase = "withdrawn"
        self.cleanup["errors"] = [type(error).__name__ for error in errors]
        attempt(self._publish)
        if errors:
            message = "Keyboard fixture cleanup failed"
            raise ExceptionGroup(message, errors)

    def close(self) -> None:
        """Withdraw before the caller stops daemon/final, releasing all pins."""
        if self.closed:
            return
        self.closed = True
        try:
            if self.control is not None:
                self.control.close()
            else:
                self.withdraw()
        finally:
            if self.frontend is not None:
                self.frontend.close()
            self.supervisor.close()


def _status(pid: int) -> dict[str, str]:
    fields = dict(
        line.split(":", 1)
        for line in Path(f"/proc/{pid}/status").read_text().splitlines()
        if ":" in line
    )
    keys = (
        "Uid",
        "Gid",
        "Groups",
        "CapInh",
        "CapPrm",
        "CapEff",
        "CapBnd",
        "CapAmb",
        "NoNewPrivs",
    )
    return {key: fields.get(key, "").strip() for key in keys}


@runtime_checkable
class BusReply(Protocol):
    """Selected dbus-fast reply fields, validated before reading body values."""

    body: list[object]
    message_type: object


@runtime_checkable
class BusConnection(Protocol):
    """Only the dbus-fast operations needed by the read-only details role."""

    async def connect(self) -> "BusConnection":
        """Connect only to the explicitly selected private bus."""
        ...

    async def call(self, message: object) -> BusReply:
        """Read one actual response to a fixed read-only request."""
        ...

    def disconnect(self) -> None:
        """Close the private observer connection on every handled exit."""
        ...


@runtime_checkable
class BusFactory(Protocol):
    """Construct one explicit private-system-bus client."""

    def __call__(self, *, bus_address: str) -> BusConnection:
        """Construct the installed private-bus client."""
        ...


@runtime_checkable
class MessageFactory(Protocol):
    """Construct a read-only D-Bus request with an explicit signature/body."""

    def __call__(  # noqa: PLR0913 - exact dbus-fast message fields, without an arbitrary command or dispatch interface.
        self,
        *,
        destination: str,
        path: str,
        interface: str,
        member: str,
        signature: str,
        body: list[object],
    ) -> object:
        """Build the actual fixed-signature read-only D-Bus message."""
        ...


@runtime_checkable
class BusVariant(Protocol):
    """Actual stock context values carry a dbus-fast Variant wrapper."""

    signature: str
    value: object


def _unpack(value: object) -> object:
    if isinstance(value, BusVariant):
        return _unpack(value.value)
    if isinstance(value, dict):
        return {str(key): _unpack(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_unpack(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    message = "Unsupported stock bus value"
    raise DiagnosticError(message)


async def read_stock_details(address: str) -> dict[str, object]:
    """Read the actual private bus owner and unchanged stock GetDetails response."""
    module = importlib.import_module("dbus_fast")
    factory: object = importlib.import_module("dbus_fast.aio").MessageBus
    message_factory: object = module.Message
    error_type: object = module.MessageType.ERROR
    if not isinstance(factory, BusFactory) or not isinstance(
        message_factory, MessageFactory
    ):
        message = "Stock private-bus API unavailable"
        raise DiagnosticError(message)
    connection = await factory(bus_address=address).connect()

    async def call(request: object) -> list[object]:
        reply = await connection.call(request)
        if reply.message_type == error_type:
            message = "Actual stock private-bus request failed"
            raise DiagnosticError(message)
        return reply.body

    try:
        owner_reply = await call(
            message_factory(
                destination="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus",
                member="GetNameOwner",
                signature="s",
                body=["org.batocera.Hotkeygen"],
            )
        )
        if len(owner_reply) != 1 or not isinstance(owner_reply[0], str):
            message = "Actual stock service owner missing"
            raise DiagnosticError(message)
        owner = owner_reply[0]
        identity = bus_connection_identity(
            {"DBUS_SYSTEM_BUS_ADDRESS": address, "PATH": os.defpath}, owner
        )
        if identity is None:
            message = "Actual stock service owner lost its private bus connection"
            raise DiagnosticError(message)
        common = importlib.import_module("hotkeygen.dbus.common")
        path: object = common.DBUS_PATH
        interface: object = common.HOTKEYGEN_INTERFACE
        if not isinstance(path, str) or not isinstance(interface, str):
            message = "Actual stock bus constants missing"
            raise DiagnosticError(message)
        details = await call(
            message_factory(
                destination=owner,
                path=path,
                interface=interface,
                member="GetDetails",
                signature="",
                body=[],
            )
        )
        unpacked = _unpack(details)
        if (
            not isinstance(unpacked, list)
            or len(unpacked) != 1
            or not isinstance(unpacked[0], list)
            or len(unpacked[0]) != PAIR_SIZE
        ):
            message = "Actual stock GetDetails shape differs"
            raise DiagnosticError(message)
        return {
            "owner": owner,
            "pid": identity[0],
            "uid": identity[1],
            "context": unpacked[0][0],
            "mappings": unpacked[0][1],
        }
    finally:
        connection.disconnect()


def _focus_observation() -> dict[str, object]:

    if os.getuid() == 0 or not active_frontend():
        message = "Actual native ES app-ID is not uniquely active"
        raise DiagnosticError(message)
    status = _object(
        json.loads(Path("/run/gow-full-x86-input-transport.json").read_bytes())
    )
    compositor = status.get("compositor_pid")
    if type(compositor) is not int:
        message = "Actual native compositor PID absent"
        raise DiagnosticError(message)
    frontend = _frontend_identity(compositor)
    flag = frontend_ready_flag(Path("/tmp/emulationstation.ready"), os.getuid())  # noqa: S108 - stock ES private-container ready flag.
    configuration = inspect_keyboard_configuration(
        user=USER_KEYBOARD, stock=STOCK_KEYBOARD
    )
    if flag is None:
        message = "Stock frontend readiness or keyboard policy differs"
        raise DiagnosticError(message)
    return {
        "pid": frontend["pid"],
        "process": frontend,
        "active_app_id": "emulationstation",
        "focus_identity_limit": (
            "foreign-toplevel app-ID activity is not a PID/window join"
        ),
        "ready_flag_identity": flag,
        "configuration": configuration,
    }


def main() -> None:
    """Run fixed internal holder/read-only observer roles, never a key CLI."""
    if sys.argv[1:] == ["details"]:
        value = asyncio.run(
            asyncio.wait_for(
                read_stock_details(os.environ["DBUS_SYSTEM_BUS_ADDRESS"]), timeout=2.5
            )
        )
        sys.stdout.write(json.dumps(value) + "\n")
    elif sys.argv[1:] == ["focus"]:
        sys.stdout.write(json.dumps(_focus_observation()) + "\n")
    elif (
        len(sys.argv) == HOLDER_ARGC
        and sys.argv[1] == "holder"
        and sys.argv[2].isdecimal()
    ):
        run_holder(int(sys.argv[2]))
    else:
        message = "Only fixed keyboard internal roles are supported"
        raise DiagnosticError(message)


if __name__ == "__main__":
    main()
