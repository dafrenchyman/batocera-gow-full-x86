"""Run one fresh stock evmapy generation entirely as the application account.

The only constructor adaptation is a temporary, one-attempt UInput callable.
Neither stock event processing nor commands ever retain the directory grant.
"""

import argparse
import contextlib
import ctypes
import errno
import importlib
import json
import os
import re
import select
import signal
import socket
import stat
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, cast, runtime_checkable

from .input_transport import LIBC, device_identity, sysname
from .native_ordinary import COMPLETION_TIMEOUT, SYN_CONFIG
from .stock_hotkeys import confine_service

CONFIGURATION = Path("/var/run/evmapy")
MAX_PACKET = 65536
MAX_CONFIGURATION_BYTES = 1048576
MAX_CONFIGURATIONS = 256
STDERR_FILENO = 2


@runtime_checkable
class InputDevice(Protocol):
    """Retained actual evdev event reader."""

    fd: int
    path: str

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Read numeric kernel capabilities."""
        ...

    def active_keys(self) -> list[int]:
        """Read keys actually held by this kernel target."""
        ...

    def close(self) -> None:
        """Close the retained event descriptor."""
        ...


@runtime_checkable
class Target(Protocol):
    """Stock UInput result, not a replacement device."""

    fd: int
    device: InputDevice | None

    def write(self, etype: int, code: int, value: int, /) -> None:
        """Emit a release through stock evdev's positional-only wrapper."""
        ...

    def syn(self) -> None:
        """Finish the release frame."""
        ...

    def close(self) -> None:
        """Destroy the target and close its reader."""
        ...


@runtime_checkable
class Source(Protocol):
    """Actual stock source and its retained device."""

    device: dict[str, object]
    _device: InputDevice

    def getTargetKeys(self) -> dict[str, dict[str, bool]]:  # noqa: N802 - unchanged stock API.
        """Return the admitted mapping's output union."""
        ...


@runtime_checkable
class Controller(Protocol):
    """Stock controller socket ownership."""

    _socket: socket.socket

    def cleanup(self) -> None:
        """Close and unlink the stock control socket."""
        ...


@runtime_checkable
class Multiplexer(Protocol):
    """Inspected retained paths of the unchanged stock object."""

    _uinput: Target | None
    _controller: Controller
    _delayed: list[object]
    _mousePosition: dict[str, float]  # noqa: N815 - unchanged stock attribute.
    _fds: dict[int, object]

    @property
    def devices(self) -> list[Source]:
        """Return actual admitted sources."""
        ...

    def _run(self) -> None:
        """Run unchanged processing without stock's premature target close."""
        ...


@runtime_checkable
class TargetFactory(Protocol):
    """The actual packaged evdev constructor."""

    def __call__(
        self, *, events: dict[int, list[int]], name: str, devnode: str, max_effects: int
    ) -> Target:
        """Construct the real target using only the private alias."""
        ...


@runtime_checkable
class MultiplexerFactory(Protocol):
    """Fresh stock constructor."""

    def __call__(self) -> Multiplexer:
        """Construct one current-configuration generation."""
        ...


def _send(channel: socket.socket, message: dict[str, object]) -> None:
    packet = json.dumps(message, separators=(",", ":")).encode()
    if len(packet) > MAX_PACKET or channel.send(packet) != len(packet):
        error_message = "Shortcut child receipt exceeded packet bound"
        raise RuntimeError(error_message)


def _receive(channel: socket.socket) -> dict[str, object]:
    packet, _, flags, _ = cast(
        "tuple[bytes, list[tuple[int, int, bytes]], int, object]",
        channel.recvmsg(MAX_PACKET),
    )
    if not packet:
        message = "Shortcut parent closed its channel"
        raise EOFError(message)
    value = cast("object", json.loads(packet))
    if flags & socket.MSG_TRUNC or not isinstance(value, dict):
        message = "Invalid shortcut child command"
        raise ValueError(message)
    entries = cast("dict[object, object]", value)
    result: dict[str, object] = {}
    for key, item in entries.items():
        if not isinstance(key, str):
            message = "Invalid shortcut child command"
            raise TypeError(message)
        result[key] = item
    return result


def _descriptors() -> set[int]:
    result: set[int] = set()
    for entry in Path("/proc/self/fd").iterdir():
        number = int(entry.name)
        try:
            os.fstat(number)
        except OSError as error:
            if error.errno != errno.EBADF:
                raise
        else:
            result.add(number)
    return result


def _identity(info: os.stat_result) -> tuple[int, int, int]:
    return info.st_dev, info.st_ino, info.st_rdev


def _stable_file(info: os.stat_result) -> tuple[object, ...]:
    return (
        _identity(info),
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _credentials(*, uid: int, gid: int, groups: list[int]) -> dict[str, object]:
    fields = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":" in line
    )
    if (
        os.getresuid() != (uid,) * 3
        or os.getresgid() != (gid,) * 3
        or sorted(os.getgroups()) != sorted(groups)
    ):
        message = "Shortcut child identity changed"
        raise RuntimeError(message)
    if (
        fields["Uid"].split() != [str(uid)] * 4
        or fields["Gid"].split() != [str(gid)] * 4
    ):
        message = "Shortcut child identity changed"
        raise RuntimeError(message)
    if any(
        int(fields[key].strip(), 16)
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    ):
        message = "Shortcut child retained capabilities"
        raise RuntimeError(message)
    if fields["NoNewPrivs"].strip() != "1" or LIBC.prctl(3, 0, 0, 0, 0) != 0:
        message = "Shortcut child confinement changed"
        raise RuntimeError(message)
    return {
        "uid": uid,
        "gid": gid,
        "groups": sorted(groups),
        "capabilities": 0,
        "bounding": 0,
        "ambient": 0,
        "no_new_privs": 1,
        "dumpable": 0,
    }


def _record(directory: int, name: str) -> dict[str, object]:
    descriptor = os.open(
        name,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
        dir_fd=directory,
    )
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or before.st_size > MAX_CONFIGURATION_BYTES
        ):
            message = "Unsafe stock prepared configuration"
            raise RuntimeError(message)
        data = bytearray()
        while len(data) <= MAX_CONFIGURATION_BYTES:
            chunk = os.read(
                descriptor, min(MAX_PACKET, MAX_CONFIGURATION_BYTES + 1 - len(data))
            )
            if not chunk:
                break
            data.extend(chunk)
        after = os.fstat(descriptor)
        current = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (
            len(data) > MAX_CONFIGURATION_BYTES
            or _stable_file(before) != _stable_file(after)
            or _stable_file(current) != _stable_file(before)
        ):
            message = "Stock prepared configuration changed while reading"
            raise RuntimeError(message)
        return {
            "name": name,
            "device": before.st_dev,
            "inode": before.st_ino,
            "uid": before.st_uid,
            "gid": before.st_gid,
            "mode": before.st_mode,
            "size": len(data),
            "content": bytes(data).decode("utf-8"),
        }
    finally:
        os.close(descriptor)


def _configuration() -> list[dict[str, object]]:
    directory = os.open(
        CONFIGURATION, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        names: list[str] = []
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.endswith(".json"):
                    names.append(entry.name)
                    if len(names) > MAX_CONFIGURATIONS:
                        message = "Too many stock prepared configurations"
                        raise RuntimeError(message)
        records: list[dict[str, object]] = []
        total = 0
        for name in sorted(names):
            record = _record(directory, name)
            size = record["size"]
            if not isinstance(size, int):
                message = "Invalid stock configuration byte count"
                raise TypeError(message)
            total += size
            if total > MAX_CONFIGURATION_BYTES:
                message = "Stock prepared configurations exceed byte bound"
                raise RuntimeError(message)
            records.append(record)
        return records
    finally:
        os.close(directory)


def clear_prepared(records: list[object]) -> None:
    """Remove only unchanged, app-owned prepared files from a stopped generation.

    Unknown, replaced and changed files are preserved. Empty ownership is a no-op.
    This must be called only after permanent application confinement.
    """
    if not records:
        return
    if len(records) > MAX_CONFIGURATIONS:
        message = "Invalid prepared configuration ownership"
        raise ValueError(message)
    directory = os.open(
        CONFIGURATION, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        for record in records:
            if not isinstance(record, dict):
                message = "Invalid prepared configuration receipt"
                raise TypeError(message)
            name = cast("dict[object, object]", record).get("name")
            if (
                not isinstance(name, str)
                or re.fullmatch(r"[^/\x00]+\.json", name) is None
                or name.startswith(".")
            ):
                message = "Invalid prepared configuration name"
                raise ValueError(message)
            try:
                current = _record(directory, name)
            except RuntimeError:
                continue
            except OSError as error:
                if error.errno in (errno.ENOENT, errno.ELOOP, errno.EACCES):
                    continue
                raise
            if current == record:
                os.unlink(name, dir_fd=directory)
    finally:
        os.close(directory)


def _seal_grant(directory: int, identity: tuple[int, int, int]) -> None:
    """Unlink the exact grant and close every retained copy of its directory."""
    directory_identity = _identity(os.fstat(directory))
    try:
        current = os.stat("uinput", dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        if _identity(current) != identity:
            message = "Shortcut private grant changed"
            raise RuntimeError(message)
        os.unlink("uinput", dir_fd=directory)
    for number in _descriptors():
        if _identity(os.fstat(number)) == directory_identity:
            os.close(number)
    for number in _descriptors():
        if _identity(os.fstat(number)) == directory_identity:
            message = "Shortcut directory grant remained open"
            raise RuntimeError(message)
        if number > STDERR_FILENO:
            os.set_inheritable(number, False)  # noqa: FBT003 - positional-only OS API.
            if os.get_inheritable(number):
                message = "Shortcut descriptor remained inheritable"
                raise RuntimeError(message)


def _events(events: dict[int, list[int]]) -> dict[str, list[int]]:
    if set(events) != {1, 2} or any(
        type(code) is not int or code < 0 for codes in events.values() for code in codes
    ):
        message = "Unexpected stock shortcut output types"
        raise RuntimeError(message)
    return {str(kind): sorted(set(codes)) for kind, codes in events.items()}


class StockLifecycle:
    """Own construction, output validation, neutralization and stock cleanup.

    Dependencies are the actual imported modules in production. Behavioral tests
    provide modeled stock objects; they never create a kernel input device.
    """

    def __init__(
        self, *, channel: socket.socket, directory: int, evdev: object, stock: object
    ) -> None:
        """Borrow the channel and transfer stock-created resources to this owner."""
        self.channel: socket.socket = channel
        self.directory: int = directory
        self.evdev: object = evdev
        self.stock: object = stock
        self.mux: Multiplexer | None = None
        self.target: Target | None = None
        self.target_admitted: bool = False
        self.requested: dict[str, list[int]] | None = None
        self.attempts: int = 0
        self.socket_identity: tuple[int, int, int] | None = None
        self.initial_descriptors: set[int] = _descriptors()

    def construct(self) -> None:
        """Temporarily adapt only UInput while calling a fresh stock constructor."""
        original: object = getattr(self.evdev, "UInput", None)
        factory: object = getattr(self.stock, "Multiplexer", None)
        if not isinstance(original, TargetFactory) or not isinstance(
            factory, MultiplexerFactory
        ):
            message = "Missing actual stock constructor interfaces"
            raise TypeError(message)
        path = CONFIGURATION / "evmapy.socket"
        if path.exists() or path.is_symlink():
            message = "Refusing preexisting stock shortcut control socket"
            raise RuntimeError(message)

        def create(*, events: dict[int, list[int]], name: str) -> Target:
            self.attempts += 1
            if self.attempts != 1 or name != "evmapy":
                message = "Unexpected repeated stock shortcut target request"
                raise RuntimeError(message)
            self.requested = _events(events)
            _send(
                self.channel,
                {"phase": "creating", "events": self.requested, "name": name},
            )
            target = original(
                events=events,
                name=name,
                devnode=f"/proc/self/fd/{self.directory}/uinput",
                # Key/relative targets must not inherit evdev's implicit EV_FF.
                max_effects=0,
            )
            self.target = target
            return target

        vars(self.evdev)["UInput"] = create
        try:
            self.mux = factory()
        finally:
            vars(self.evdev)["UInput"] = original
            self._retain_socket_identity()

    def _retain_socket_identity(self) -> None:
        """Pin only a newly bound socket belonging to this generation."""
        path = CONFIGURATION / "evmapy.socket"
        for number in _descriptors() - self.initial_descriptors:
            if not stat.S_ISSOCK(os.fstat(number).st_mode):
                continue
            with socket.socket(fileno=os.dup(number)) as retained:
                if (
                    retained.family != socket.AF_UNIX
                    or retained.type != socket.SOCK_DGRAM
                    or retained.getsockname() != str(path)
                ):
                    continue
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISSOCK(info.st_mode) and info.st_uid == os.geteuid():
                self.socket_identity = _identity(info)
                break

    def _source_union(
        self, mux: Multiplexer
    ) -> tuple[list[dict[str, object]], dict[str, list[int]]]:
        """Read numeric output unions from the admitted stock sources."""
        codes: object = getattr(self.evdev, "ecodes", None)
        ecodes: object = getattr(codes, "ecodes", None)
        if not isinstance(ecodes, dict):
            message = "Missing stock event code table"
            raise TypeError(message)
        event_codes = cast("dict[str, object]", ecodes)
        union: dict[int, list[int]] = {1: [], 2: []}
        sources: list[dict[str, object]] = []
        for source in mux.devices:
            events: dict[int, list[int]] = {1: [], 2: []}
            keys = source.getTargetKeys()
            for label, kind in (("key", 1), ("rel", 2)):
                for key in keys[label]:
                    code = event_codes[key]
                    if type(code) is not int:
                        message = "Non-numeric stock target code"
                        raise TypeError(message)
                    events[kind].append(code)
                union[kind].extend(events[kind])
            sources.append({"path": source.device["path"], "events": _events(events)})
        return sources, _events(union)

    def receipt(self, grant: tuple[int, int, int]) -> dict[str, object]:
        """Refuse WARN-ready, changed unions and same-name foreign fallbacks."""
        mux = self.mux
        if (
            mux is None
            or self.attempts != 1
            or self.requested is None
            # The stock target has no public accessor.
            or mux._uinput is not self.target  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        ):
            message = "Incomplete stock shortcut construction"
            raise RuntimeError(message)
        sources, union = self._source_union(mux)
        if union != self.requested:
            message = "Admitted stock source union changed"
            raise RuntimeError(message)
        result: dict[str, object] = {
            "creator": None,
            "sysname": None,
            "node": None,
            "devt": None,
            "events": self.requested,
            "sources": sources,
        }
        configured = any(self.requested.values())
        target = self.target
        if target is None:
            if configured:
                message = "Stock warned without a required shortcut target"
                raise RuntimeError(message)
            result["output"] = "action-only" if sources else "inactive-no-output"
            return result
        creator = os.fstat(target.fd)
        if (
            not stat.S_ISCHR(creator.st_mode)
            or creator.st_rdev != os.makedev(10, 223)
            or _identity(creator) != grant
            or creator.st_nlink != 0
        ):
            message = "Stock target did not retain the deleted private grant"
            raise RuntimeError(message)
        actual_sysname = sysname(target.fd)
        event, devt = device_identity(actual_sysname)
        device = target.device
        if device is None or device.path != "/dev/input/" + event:
            message = "Stock target discovery returned a foreign or missing device"
            raise RuntimeError(message)
        node = os.fstat(device.fd)
        path_node = os.stat(device.path, follow_symlinks=False)  # noqa: PTH116 - descriptor/path identity syscall is modeled independently in tests.
        if (
            not stat.S_ISCHR(node.st_mode)
            or node.st_rdev != devt
            or _identity(node) != _identity(path_node)
        ):
            message = "Stock target reader does not match its kernel event node"
            raise RuntimeError(message)
        caps = device.capabilities(verbose=False, absinfo=False)
        if (
            set(caps) - {0, 1, 2}
            or _events({kind: caps.get(kind, []) for kind in (1, 2)}) != self.requested
        ):
            message = "Stock target capabilities disagree with admitted mappings"
            raise RuntimeError(message)
        self.target_admitted = True
        result.update(
            creator=target.fd,
            sysname=actual_sysname,
            node=device.path,
            devt=devt,
            output="usable"
            if configured
            else ("action-only" if sources else "inactive-no-output"),
        )
        return result

    def close(  # noqa: C901, PLR0912, PLR0915 - ordered best-effort teardown must attempt every independently owned resource.
        self, *, drain: Callable[[Target], None] | None = None
    ) -> None:
        """Neutralize, await an authorized consumer barrier, then close all.

        A failed barrier is not completion. Cleanup still destroys every owned
        resource, then reports the failure instead of hanging or retrying input.
        """
        failures: list[Exception] = []
        mux = self.mux
        target = self.target
        self.mux = None
        self.target = None
        if mux is not None:
            # Stock exposes cancellation state only through these retained fields.
            mux._delayed.clear()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
            mux._mousePosition["x"] = 0  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
            mux._mousePosition["y"] = 0  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        if target is not None and self.target_admitted:
            try:
                if target.device is not None:
                    for code in target.device.active_keys():
                        target.write(1, code, 0)
                    target.syn()
                    if drain is not None:
                        drain(target)
            except Exception as error:  # noqa: BLE001 - a release failure must not skip descriptor cleanup.
                failures.append(error)
        if mux is not None:
            try:
                # Stock cleanup unlinks blindly. Pin the generation's socket first.
                path = CONFIGURATION / "evmapy.socket"
                if (
                    self.socket_identity is not None
                    and _identity(path.lstat()) == self.socket_identity
                ):
                    mux._controller.cleanup()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
                else:
                    mux._controller._socket.close()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
            except Exception as error:  # noqa: BLE001 - stock cleanup errors must not skip sources or target.
                mux._controller._socket.close()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
                failures.append(error)
            for source in mux.devices:
                try:
                    source._device.close()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
                except Exception as error:  # noqa: BLE001 - continue closing other retained sources.
                    failures.append(error)
            mux._fds.clear()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
        if target is not None:
            try:
                target.close()
            except Exception as error:  # noqa: BLE001 - still reclaim descriptors after third-party target close fails.
                failures.append(error)
        if self.socket_identity is not None:
            path = CONFIGURATION / "evmapy.socket"
            try:
                if _identity(path.lstat()) == self.socket_identity:
                    path.unlink()
            except FileNotFoundError:
                pass
        self.socket_identity = None
        for number in _descriptors() - self.initial_descriptors:
            if number > STDERR_FILENO:
                try:
                    os.close(number)
                except OSError as error:
                    failures.append(error)
        if failures:
            message = "Shortcut neutralization or cleanup failed"
            raise ExceptionGroup(message, failures)


def drain_target(*, channel: socket.socket, target: Target, token: int) -> None:
    """Emit a private terminal frame and await the root's authenticated ACK."""
    target.write(0, SYN_CONFIG, token)
    target.syn()
    _send(channel, {"phase": "draining", "token": token})
    if not select.select([channel], [], [], COMPLETION_TIMEOUT)[0]:
        message = "Stock consumer did not acknowledge neutralization"
        raise TimeoutError(message)
    if _receive(channel) != {"command": "retire", "token": token}:
        message = "Stock source retirement was not authorized"
        raise RuntimeError(message)


def _arm_parent(parent: int) -> None:
    if LIBC.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != parent:
        raise OSError(ctypes.get_errno(), "Shortcut parent lifetime changed")


def run_child(  # noqa: C901, PLR0912, PLR0915 - one ordered confinement/construction/authorization/teardown protocol.
    *, channel: socket.socket, directory: int, uid: int, gid: int, groups: list[int]
) -> None:
    """Confine before imports/construction, attest, await authorization and run.

    Handled parent EOF/TERM neutralizes before closing. Fatal namespace death
    cannot promise Python cleanup or an observed neutral event.
    """
    if uid <= 0 or gid <= 0 or 0 in groups:
        message = "Shortcut child requires a non-root application identity"
        raise ValueError(message)
    parent = os.getppid()

    def terminate(number: int, frame: object) -> None:
        del number, frame
        message = "Shortcut child lifetime ended"
        raise InterruptedError(message)

    previous = signal.signal(signal.SIGTERM, terminate)
    lifecycle: StockLifecycle | None = None
    grant: tuple[int, int, int] | None = None
    baseline = _descriptors()
    stopping = threading.Event()
    watcher: threading.Thread | None = None
    completion_token: int | None = None
    try:
        _arm_parent(parent)
        confine_service(uid=uid, gid=gid, groups=groups)
        _arm_parent(parent)  # setuid clears the kernel's parent-death signal.
        _credentials(uid=uid, gid=gid, groups=groups)
        grant_info = os.stat("uinput", dir_fd=directory, follow_symlinks=False)
        grant = _identity(grant_info)
        if (
            not stat.S_ISCHR(grant_info.st_mode)
            or grant_info.st_rdev != os.makedev(10, 223)
            or grant_info.st_uid != uid
            or grant_info.st_nlink != 1
        ):
            message = "Invalid private shortcut UInput grant"
            raise RuntimeError(message)
        socket_path = CONFIGURATION / "evmapy.socket"
        if socket_path.exists() or socket_path.is_symlink():
            message = "Refusing preexisting stock shortcut control socket"
            raise RuntimeError(message)
        configuration = _configuration()
        _send(channel, {"phase": "constructing"})
        # Stock imports must not precede permanent confinement.
        evdev = importlib.import_module("evdev")
        stock = importlib.import_module("evmapy.multiplexer")
        lifecycle = StockLifecycle(
            channel=channel, directory=directory, evdev=evdev, stock=stock
        )
        lifecycle.construct()
        _seal_grant(directory, grant)
        directory = -1
        receipt = lifecycle.receipt(grant)
        if _configuration() != configuration:
            message = "Stock prepared configuration mutated during construction"
            raise RuntimeError(message)
        receipt.update(
            phase="constructed",
            credentials=_credentials(uid=uid, gid=gid, groups=groups),
            grant_absent=True,
            all_cloexec=True,
            configuration=configuration,
        )
        _send(channel, receipt)
        if _receive(channel) != {"command": "run"}:
            message = "Expected shortcut run authorization"
            raise ValueError(message)
        mux = lifecycle.mux
        if mux is None:
            message = "Missing constructed stock multiplexer"
            raise RuntimeError(message)
        ended: object = stock.SIGTERMReceivedException
        if not isinstance(ended, type) or not issubclass(ended, Exception):
            message = "Missing stock termination exception"
            raise TypeError(message)

        def watch_parent() -> None:
            nonlocal completion_token
            try:
                while not stopping.is_set():
                    if not select.select([channel], [], [], 0.05)[0]:
                        continue
                    request = _receive(channel)
                    if request.get("command") != "stop":
                        message = "Unexpected shortcut parent command"
                        raise ValueError(message)  # noqa: TRY301 - invalid parent commands share the disconnect cancellation path.
                    token = request.get("token")
                    if token is not None:
                        if type(token) is not int or not 0 < token < 2**31:
                            message = "Invalid shortcut completion token"
                            raise ValueError(message)  # noqa: TRY301 - invalid tokens share the disconnect cancellation path.
                        completion_token = token
                    break
            except (EOFError, OSError, ValueError):
                pass
            finally:
                if not stopping.is_set():
                    os.kill(os.getpid(), signal.SIGTERM)

        watcher = threading.Thread(
            target=watch_parent, name="shortcut-parent", daemon=True
        )
        watcher.start()
        _send(channel, {"phase": "running"})
        with contextlib.suppress(ended):
            # The unchanged loop is private; public run closes the target too early.
            mux._run()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
    except InterruptedError:
        pass
    finally:
        # Prevent a second handled TERM from interrupting release/close.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        stopping.set()
        if watcher is not None:
            # Stop the watcher before reusing the same owned channel for ACK.
            watcher.join(timeout=1)
        try:
            try:
                if directory >= 0 and grant is not None:
                    _seal_grant(directory, grant)
            finally:
                if lifecycle is not None:
                    token = completion_token
                    lifecycle.close(
                        drain=(
                            lambda target: drain_target(
                                channel=channel, target=target, token=token
                            )
                        )
                        if token is not None
                        else None
                    )
        finally:
            for number in _descriptors() - baseline:
                if number > STDERR_FILENO:
                    os.close(number)
            signal.signal(signal.SIGTERM, previous)
    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
        _send(channel, {"phase": "stopped"})


class Arguments(argparse.Namespace):
    """Fixed child descriptor and numeric identity arguments."""

    values: list[str]  # pyright: ignore[reportUninitializedInstanceVariable]


def main() -> None:
    """Run only the fixed generation child or confined owned clear operation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("values", nargs="+")
    args = Arguments()
    parser.parse_args(namespace=args)
    clear = args.values[0] == "clear"
    values = args.values[1:] if clear else args.values
    if len(values) != (4 if clear else 5):
        parser.error("expected channelFD [directoryFD] uid gid commaGroups")
    channel_fd = int(values[0])
    offset = 1 if clear else 2
    uid, gid = int(values[offset]), int(values[offset + 1])
    groups = [int(value) for value in values[offset + 2].split(",") if value]
    with socket.socket(fileno=channel_fd) as channel:
        if clear:
            if uid <= 0 or gid <= 0 or 0 in groups:
                message = "Clear requires a non-root application identity"
                raise ValueError(message)
            confine_service(uid=uid, gid=gid, groups=groups)
            _credentials(uid=uid, gid=gid, groups=groups)
            request = _receive(channel)
            records = request.get("configuration")
            if (
                set(request) != {"command", "configuration"}
                or request.get("command") != "clear"
                or not isinstance(records, list)
            ):
                message = "Invalid owned clear request"
                raise ValueError(message)
            clear_prepared(cast("list[object]", records))
            _send(channel, {"phase": "cleared"})
        else:
            run_child(
                channel=channel,
                directory=int(values[1]),
                uid=uid,
                gid=gid,
                groups=groups,
            )


if __name__ == "__main__":
    main()
