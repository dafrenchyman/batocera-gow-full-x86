"""Owned process, input-node and packet primitives for the input supervisor."""

import array
import ctypes
import errno
import fcntl
import json
import os
import re
import select
import signal
import socket
import stat
import subprocess
from collections.abc import Callable, Collection
from contextlib import ExitStack, suppress
from pathlib import Path
from typing import Protocol

from .integration_cases import emulator_probe_command
from .resources import RUNTIME_ROOT
from .udev_input import UdevPublisher

MAX_COMMAND_BYTES = 4096
MAX_PIDFILE_BYTES = 32
UID_LIMIT = 4294967295
MUTATE_IOCTL_BUFFER = True
INPUT_DEVICE_MAJOR = 13


STATUS = Path("/run/gow-full-x86-input-transport.json")
UI_GET_SYSNAME = 0x8080552C
LIBC = ctypes.CDLL(None, use_errno=True)
LIBC.syscall.restype = ctypes.c_long


class ProcessFactory(Protocol):
    """Configured process creation used for broker-owned children."""

    def __call__(
        self,
        command: list[str],
        *,
        pass_fds: tuple[int, ...] = (),
        preexec_fn: Callable[[], None] | None = None,
    ) -> subprocess.Popen[bytes]:
        """Start a child whose process lifetime transfers to the broker."""
        ...


def start_process(
    command: list[str],
    *,
    pass_fds: tuple[int, ...] = (),
    preexec_fn: Callable[[], None] | None = None,
) -> subprocess.Popen[bytes]:
    """Start an argv-only broker child with configured descriptor/privilege policy."""
    # The broker constructs fixed executables and passes arguments without a shell.
    return subprocess.Popen(  # noqa: S603 - argv is validated at broker admission.
        command,
        pass_fds=pass_fds,
        preexec_fn=preexec_fn,  # noqa: PLW1509 - single-threaded PID-one broker must set PR_SET_NO_NEW_PRIVS before exec.
    )


def live(pidfd: int) -> bool:
    """Report whether the pinned process has not exited."""
    return not select.select([pidfd], [], [], 0)[0]


def process_stat(pid: int) -> tuple[int, int]:
    """Read a live process's parent PID and immutable kernel start tick."""
    text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    fields = text[text.rindex(")") + 2 :].split()
    if fields[0] in ("Z", "X", "x"):
        raise ProcessLookupError(pid)
    return int(fields[1]), int(fields[19])


class OwnedProcess:
    """Own a pidfd and authorize operations only against its original process."""

    def __init__(self, pid: int, parent: "OwnedProcess | None" = None) -> None:
        """Pin a live process, optionally requiring an already admitted parent."""
        self.pid: int = pid
        self.fd: int = os.pidfd_open(pid)
        # Admission errors must unwind through the same pidfd cleanup.
        try:
            if not live(self.fd):
                raise ProcessLookupError(pid)  # noqa: TRY301
            self.parent: int
            self.start: int
            self.parent, self.start = process_stat(pid)
            if parent is not None and (not parent.valid() or self.parent != parent.pid):
                error_message = "unverified ancestry"
                raise ProcessLookupError(error_message)  # noqa: TRY301
            if not self.valid() or (parent is not None and not parent.valid()):
                error_message = "process identity changed"
                raise ProcessLookupError(error_message)  # noqa: TRY301
        except BaseException:
            os.close(self.fd)
            raise

    def valid(self) -> bool:
        """Require both the pinned pidfd and unchanged kernel start identity."""
        if not live(self.fd):
            return False
        try:
            _, start = process_stat(self.pid)
            return start == self.start and live(self.fd)
        except (FileNotFoundError, ProcessLookupError):
            return False

    def duplicate(self, number: int) -> int:
        """Duplicate a creator descriptor while retaining pinned process identity."""
        if not self.valid():
            error_message = self.pid
            raise ProcessLookupError(error_message)
        result: int = LIBC.syscall(438, self.fd, number, 0)
        if result < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        fcntl.fcntl(result, fcntl.F_SETFD, fcntl.FD_CLOEXEC)
        if not self.valid():
            os.close(result)
            error_message = self.pid
            raise ProcessLookupError(error_message)
        return result

    def send(self, number: int) -> None:
        """Signal only this still-live pidfd, never a reused numeric PID."""
        if live(self.fd):
            with suppress(ProcessLookupError):
                signal.pidfd_send_signal(self.fd, number)

    def close(self) -> None:
        """Release the owned pidfd."""
        os.close(self.fd)


class ProcessRoot(Protocol):
    """Identify the actual child whose ancestry the process tree pins."""

    @property
    def pid(self) -> int:
        """Read the root process identifier."""
        ...


class ProcessTree:
    """Own pidfds discovered through verified application ancestry."""

    def __init__(self, child: ProcessRoot) -> None:
        """Pin the borrowed child process without taking ownership of its Popen."""
        self._root: OwnedProcess = OwnedProcess(child.pid)
        self.records: dict[int, OwnedProcess] = {child.pid: self._root}

    def direct_child(self, process: OwnedProcess) -> bool:
        """Check the original parent against the still-owned session process."""
        root = self._root
        return (
            process.parent == root.pid
            and self.records.get(process.pid) is process
            and self.records.get(root.pid) is root
            and root.valid()
        )

    def scan(self, *, retained: Collection[OwnedProcess] = ()) -> None:
        """Retire exited pins and admit live descendants, including new sessions.

        Args:
            retained: Process pins still borrowed by input sources. Keep these
                open until the caller revokes those sources and stops retaining
                their pins, even when the creator has exited.
        """
        for pid, record in list(self.records.items()):
            if record not in retained and not live(record.fd):
                del self.records[pid]
                record.close()
        candidates: dict[int, tuple[int, int]] = {}
        for entry in Path("/proc").iterdir():
            if entry.name.isdecimal() and int(entry.name) not in self.records:
                with suppress(FileNotFoundError, ProcessLookupError, PermissionError):
                    candidates[int(entry.name)] = process_stat(int(entry.name))
        # A scan may see several generations before their first discovery.
        while candidates:
            added = False
            for pid, (ppid, start) in list(candidates.items()):
                parent = self.records.get(ppid)
                if parent is None:
                    continue
                del candidates[pid]
                with suppress(FileNotFoundError, ProcessLookupError):
                    record = OwnedProcess(pid, parent)
                    if record.start != start:
                        record.close()
                        continue
                    self.records[pid] = record
                    added = True
            if not added:
                break

    def close(self) -> None:
        """Release every admitted process handle even if one close fails."""
        records, self.records = self.records, {}
        with ExitStack() as cleanup:
            for record in records.values():
                cleanup.callback(record.close)


def sysname(fd: int) -> str:
    """Read the kernel identity of a created uinput device from its creator FD."""
    data = bytearray(128)
    fcntl.ioctl(fd, UI_GET_SYSNAME, data, MUTATE_IOCTL_BUFFER)
    name = data.split(b"\0", 1)[0].decode("ascii")
    if not re.fullmatch(r"input[0-9]+", name):
        error_message = "invalid kernel uinput sysname"
        raise RuntimeError(error_message)
    return name


def device_identity(name: str) -> tuple[str, int]:
    """Resolve one pinned sysfs input identity to its event name and device number."""
    if not re.fullmatch(r"input[0-9]+", name):
        error_message = "invalid kernel input identity"
        raise RuntimeError(error_message)
    parent = Path("/sys/devices/virtual/input") / name
    if parent.resolve(strict=True) != parent:
        error_message = "unexpected kernel input symlink"
        raise RuntimeError(error_message)
    events = [
        entry for entry in parent.iterdir() if re.fullmatch(r"event[0-9]+", entry.name)
    ]
    if len(events) != 1:
        error_message = "expected one kernel event device"
        raise RuntimeError(error_message)
    event = events[0]
    if event.resolve(strict=True) != event:
        error_message = "unexpected kernel event symlink"
        raise RuntimeError(error_message)
    value = (event / "dev").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+:[0-9]+", value):
        error_message = "invalid kernel character device number"
        raise RuntimeError(error_message)
    major, minor = map(int, value.split(":"))
    return event.name, os.makedev(major, minor)


def node_identity(info: os.stat_result) -> tuple[int, int, int]:
    """Return inode and device identity used to refuse foreign replacements."""
    return info.st_dev, info.st_ino, info.st_rdev


def final_input_descriptors(pid: int, expected: os.stat_result) -> list[int]:
    """Require every live compositor input descriptor to be the owned final node."""
    observed: list[int] = []
    for descriptor in Path(f"/proc/{pid}/fd").iterdir():
        try:
            info = descriptor.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISCHR(info.st_mode) and os.major(info.st_rdev) == INPUT_DEVICE_MAJOR:
            if node_identity(info) != node_identity(expected):
                message = (
                    "Compositor admitted input other than the owned final keyboard"
                )
                raise RuntimeError(message)
            observed.append(int(descriptor.name))
    return observed


class EventNode:
    """Own only an event node created by this adapter."""

    def __init__(self, path: Path, devt: int, gid: int) -> None:
        """Create or borrow the exact kernel device without adopting foreign nodes."""
        self.path: Path = path
        self.created: bool = False
        self.identity: tuple[int, int, int] | None = None
        parent = self.path.parent
        parent.mkdir(mode=0o755, exist_ok=True)
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            error_message = "input node directory must be root-controlled"
            raise RuntimeError(error_message)
        try:
            os.mknod(self.path, stat.S_IFCHR | 0o660, devt)
            self.created = True
            self.identity = node_identity(self.path.lstat())
            os.chown(self.path, 0, gid, follow_symlinks=False)
            self.path.chmod(0o660, follow_symlinks=False)
        except FileExistsError:
            pass
        except BaseException:
            self.close()
            raise
        info = self.path.lstat()
        if not stat.S_ISCHR(info.st_mode) or info.st_rdev != devt:
            self.close()
            error_message = "conflicting input node: " + str(self.path)
            raise RuntimeError(error_message)
        if self.identity is None:
            self.identity = node_identity(info)

    def open(self) -> int:
        """Open the exact pinned event inode without following replacements."""
        fd = os.open(
            self.path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW
        )
        if node_identity(os.fstat(fd)) != self.identity:
            os.close(fd)
            error_message = "input node changed during open"
            raise RuntimeError(error_message)
        return fd

    def close(self) -> None:
        """Unlink only a created inode whose full identity still matches."""
        if self.created and self.identity is not None:
            with suppress(FileNotFoundError):
                if node_identity(self.path.lstat()) == self.identity:
                    self.path.unlink()
            self.created = False


def process_command_matches(process: OwnedProcess, command: list[str]) -> bool:
    """Narrow metadata publication to the live, already admitted probe creator."""
    if not process.valid():
        return False
    try:
        with Path(f"/proc/{process.pid}/cmdline").open("rb") as stream:
            actual = stream.read(4097)
        expected = b"".join(os.fsencode(value) + b"\0" for value in command)
        return (
            len(actual) <= MAX_COMMAND_BYTES
            and actual == expected
            and Path(f"/proc/{process.pid}/exe").samefile(command[0])
            and process.valid()
        )
    except (FileNotFoundError, ProcessLookupError):
        return False


class Source:
    """Own one creator descriptor, event node, reader and optional publication."""

    # acquire initializes these under __init__ cleanup before publishing the source.
    devt: int  # pyright: ignore[reportUninitializedInstanceVariable]
    name: str  # pyright: ignore[reportUninitializedInstanceVariable]
    final: bool  # pyright: ignore[reportUninitializedInstanceVariable]

    def __init__(  # noqa: PLR0913 - creator/process ownership, access group and admitted suite/session provenance remain explicit.
        self,
        process: OwnedProcess,
        creator: tuple[int, int],
        name: str,
        gid: int,
        *,
        publish_shortcuts: bool,
        suite: bool = False,
        session_owned: bool = False,
    ) -> None:
        """Take ownership of creator even if initialization subsequently fails."""
        self.process: OwnedProcess = process
        self.number: int
        self.number, creator_fd = creator
        self.creator: int | None = creator_fd
        self.sysname: str = name
        self.suite_command: list[str] | None = (
            emulator_probe_command(RUNTIME_ROOT)
            if suite and not session_owned
            else None
        )
        self.node: EventNode | None = None
        self.reader: int | None = None
        self.sent: bool = False
        self.udev: UdevPublisher | None = None
        try:
            self.acquire(gid, suite=suite, publish_shortcuts=publish_shortcuts)
        except BaseException:
            self.close()
            raise

    def acquire(self, gid: int, *, suite: bool, publish_shortcuts: bool) -> None:
        """Acquire the event reader and optional metadata under creator ownership."""
        creator = self.creator
        if creator is None:
            message = "source creator was already closed"
            raise RuntimeError(message)
        name = self.sysname
        process = self.process
        event, self.devt = device_identity(name)
        self.node = EventNode(Path("/dev/input") / event, self.devt, gid)
        self.reader = self.node.open()
        # No event may be consumed or handed off before final live checks.
        if sysname(creator) != name or device_identity(name) != (event, self.devt):
            error_message = "kernel input changed during acquisition"
            raise RuntimeError(error_message)
        if not process.valid():
            raise ProcessLookupError(process.pid)
        data = bytearray(256)
        fcntl.ioctl(
            self.reader, 0x81004506, data, MUTATE_IOCTL_BUFFER
        )  # EVIOCGNAME(256)
        self.name = data.split(b"\0", 1)[0].decode("utf-8", "replace")
        self.final = self.name == "batocera hotkeys"
        suite_pad = False
        if suite:
            definition = json.loads(
                (RUNTIME_ROOT / "suite-gamepad.json").read_text(encoding="utf-8")
            )
            identity = array.array("H", [0, 0, 0, 0])
            fcntl.ioctl(
                self.reader, 0x80084502, identity, MUTATE_IOCTL_BUFFER
            )  # EVIOCGID
            suite_pad = self.name == definition["name"] and list(identity) == [
                definition[key] for key in ("bus", "vendor", "product", "version")
            ]
        shortcut = False
        if publish_shortcuts and not self.final and not suite_pad:
            keys = bytearray(32)
            # EVIOCGBIT(EV_KEY, 32): genuine keys below BTN_MISC, not pad buttons.
            fcntl.ioctl(self.reader, 0x80204521, keys, MUTATE_IOCTL_BUFFER)
            keys[0] &= 0xFE  # KEY_RESERVED is not a usable keyboard key.
            shortcut = any(keys)
        if self.final or suite_pad or shortcut:
            if not self.node.created:
                error_message = "cannot publish metadata for a preexisting input node"
                raise RuntimeError(error_message)
            self.udev = UdevPublisher(
                Path("/sys/devices/virtual/input") / name / event,
                self.node.path,
                self.devt,
                self.valid,
                required_class="ID_INPUT_KEY"
                if self.final or shortcut
                else "ID_INPUT_JOYSTICK",
            )

    def valid(self) -> bool:
        """Require live process, creator descriptor and kernel device agreement."""
        if self.node is None or self.creator is None:
            return False
        if not self.process.valid():
            return False
        if self.suite_command is not None and not process_command_matches(
            self.process, self.suite_command
        ):
            return False
        try:
            current = self.process.duplicate(self.number)
            try:
                info = os.fstat(current)
                return (
                    stat.S_ISCHR(info.st_mode)
                    and info.st_rdev == Path("/dev/uinput").stat().st_rdev
                    and sysname(current) == self.sysname
                    and sysname(self.creator) == self.sysname
                    and device_identity(self.sysname)
                    == (self.node.path.name, self.devt)
                )
            finally:
                os.close(current)
        except ProcessLookupError:
            return False
        except OSError as error:
            if error.errno in (
                errno.ENOENT,
                errno.ENODEV,
                errno.EBADF,
                errno.ESRCH,
                errno.EINVAL,
            ):
                return False
            raise

    def close(self) -> None:
        """Withdraw metadata and release all owned pins despite teardown errors."""
        # Revoke classification before unlinking the node or dropping its pins.
        creator, self.creator = self.creator, None
        reader, self.reader = self.reader, None
        publisher, self.udev = self.udev, None
        with ExitStack() as cleanup:
            if creator is not None:
                cleanup.callback(os.close, creator)
            if reader is not None:
                cleanup.callback(os.close, reader)
            if self.node is not None:
                cleanup.callback(self.node.close)
            if publisher is not None:
                cleanup.callback(publisher.close)

    def summary(self) -> dict[str, object]:
        """Return public device metadata without leaking creator descriptors."""
        if self.node is None:
            message = "source is not initialized"
            raise RuntimeError(message)
        value: dict[str, object] = {
            "sysname": self.sysname,
            "name": self.name,
            "node": str(self.node.path),
            "source_pid": self.process.pid,
            "role": "final" if self.final else "shortcut",
        }
        if self.udev is not None:
            value["udev_properties"] = self.udev.properties
            value["udev_classifier_path"] = self.udev.classifier_path
        return value


def send_message(
    connection: socket.socket, value: dict[str, object], fd: int | None = None
) -> None:
    """Send one broker message and optionally transfer a duplicate descriptor."""
    ancillary = (
        []
        if fd is None
        else [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))]
    )
    connection.sendmsg([json.dumps(value).encode()], ancillary)


def write_status(value: dict[str, object]) -> None:
    """Atomically replace the adapter's public status record."""
    temporary = STATUS.with_suffix(".partial")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write("\n")
        temporary.replace(STATUS)
    finally:
        temporary.unlink(missing_ok=True)


def no_new_privileges() -> None:
    """Prevent a child from gaining privileges through a later executable."""
    if LIBC.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
        raise OSError(ctypes.get_errno(), "cannot confine child privilege gains")


def verify_application(process: OwnedProcess, uid: int, gid: int) -> None:
    """Require a live capability-free creator using only the application identity."""
    status = dict(
        line.split(":", 1)
        for line in Path(f"/proc/{process.pid}/status")
        .read_text(encoding="utf-8")
        .splitlines()
        if ":" in line
    )
    if (
        any(int(value) != uid for value in status["Uid"].split())
        or any(int(value) != gid for value in status["Gid"].split())
        or any(
            int(status[name], 16) for name in ("CapEff", "CapPrm", "CapAmb", "CapInh")
        )
        or int(status["NoNewPrivs"]) != 1
        or not process.valid()
    ):
        error_message = "input creator is not the capability-free app identity"
        raise RuntimeError(error_message)


def read_pidfile(path: str | Path, uid: int) -> int | None:
    """Read an owned stock PID record; an unflushed empty file is not a PID."""
    path = Path(path)
    directory = os.open(
        path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        info = os.fstat(directory)
        if info.st_uid not in (0, uid) or info.st_mode & 0o022:
            error_message = "unsafe stock pidfile directory"
            raise RuntimeError(error_message)
        fd = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=directory,
        )
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != uid
                or info.st_nlink != 1
                or info.st_mode & 0o022
                or info.st_size > MAX_PIDFILE_BYTES
            ):
                error_message = "unsafe stock hotkeygen pidfile"
                raise RuntimeError(error_message)
            data = os.read(fd, 33)
            if not data:
                return None  # The stock writer has created but not flushed it yet.
            if len(data) > MAX_PIDFILE_BYTES or not re.fullmatch(
                rb"[1-9][0-9]*\n?", data
            ):
                error_message = "invalid stock hotkeygen pidfile"
                raise RuntimeError(error_message)
            return int(data)
        finally:
            os.close(fd)
    finally:
        os.close(directory)
