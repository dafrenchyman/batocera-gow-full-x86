"""Own creator descriptors, event nodes, readers and input classification."""

import array
import errno
import fcntl
import json
import os
import re
import stat
from contextlib import ExitStack, suppress
from pathlib import Path

from batocera_gow.runtime.input.udev import UdevPublisher
from batocera_gow.runtime.integration_cases import emulator_probe_command
from batocera_gow.runtime.resources import RUNTIME_ROOT

from .process_pins import OwnedProcess, process_command_matches

MUTATE_IOCTL_BUFFER = True
INPUT_DEVICE_MAJOR = 13
UI_GET_SYSNAME = 0x8080552C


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
