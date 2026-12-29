"""Exercise public lifecycle requests around modeled process/kernel boundaries.

Files, FD identities and independent receipt publication are real. Only the
external stock process table, input device and netlink operations are modeled;
these tests do not qualify a native route or execute a privileged notification.
"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar, override

import pytest

import batocera_gow.runtime.input.final_state as input_final_state
import batocera_gow.runtime.input.lifecycle as input_lifecycle
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import EventNode, Source
from batocera_gow.runtime.input.udev import OwnedRecord, UdevPublisher
from batocera_gow.runtime.selection import ImageSelection

V44 = ImageSelection("44", "v3", "stock-labwc")


class Process(OwnedProcess):
    """Model an independently observed kernel process table and pidfd lifetime."""

    parents: ClassVar[dict[int, int]] = {100: 1, 200: 100, 300: 200, 400: 200, 500: 1}
    alive: ClassVar[set[int]] = {100, 200, 300, 400, 500}
    executables: ClassVar[dict[int, str]] = {}
    closed: ClassVar[list[int]] = []
    starts: ClassVar[dict[int, int]] = {}

    # Real pidfds would bind host processes, not this process model.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, pid: int, parent: OwnedProcess | None = None
    ) -> None:
        """Bind one entry in the independent modeled process table."""
        self.pid, self.fd, self.start = pid, pid, self.starts.get(pid, pid * 10)
        self.parent = self.parents[pid]
        if parent is not None and parent.pid != self.parent:
            raise ProcessLookupError(pid)

    @override
    def valid(self) -> bool:
        return (
            self.pid in self.alive
            and self.starts.get(self.pid, self.pid * 10) == self.start
        )

    @override
    def close(self) -> None:
        self.closed.append(self.pid)


class Publisher(UdevPublisher):
    """Model classifier/notification effects while retaining actual record bytes."""

    # Adopt an ordinary file instead of publishing real udev state.
    def __init__(self, root: Path) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Own the fixture metadata file and modeled notifications."""
        record_path = root / "metadata"
        record_path.write_bytes(b"E:ID_INPUT=1\nE:ID_INPUT_KEY=1\n")
        self.record = object.__new__(OwnedRecord)
        self.record.fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        self.record.name = "metadata"
        self.record.content = record_path.read_bytes()
        info = record_path.stat()
        self.record.identity = info.st_dev, info.st_ino
        self.notifications: list[str] = []
        self.properties = {"ID_INPUT": "1", "ID_INPUT_KEY": "1"}
        self.refused = False

    @override
    def refresh(
        self, *, deadline: float, guard: Callable[[], None]
    ) -> dict[str, object]:
        del deadline
        if self.refused:
            msg = "modeled classifier refusal"
            raise PermissionError(msg)
        guard()
        self.notifications.append("change")
        return {"action": "change", "classifier_path": "/usr/bin/udevadm"}


class Final(Source):
    """Use real file identity to model the already-owned final event node."""

    # Base construction acquires devices; this fixture owns a regular file.
    def __init__(self, root: Path) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Create and pin an ordinary final-node identity for this model."""
        self.process = Process(500)
        self.number = 12
        self.node = object.__new__(EventNode)
        self.node.path = root / "event"
        self.node.path.write_bytes(b"owned final")
        info = self.node.path.stat()
        self.identity = info.st_dev, info.st_ino
        self.publisher = Publisher(root)
        self.udev = self.publisher

    @override
    def valid(self) -> bool:
        assert self.node is not None
        info = self.node.path.stat()
        return (info.st_dev, info.st_ino) == self.identity

    @override
    def summary(self) -> dict[str, object]:
        return {
            "name": "batocera hotkeys",
            "node": str(self.node.path) if self.node else None,
            "sysname": "input91",
            "source_pid": 500,
        }


class Monitor:
    """Expose the independent netlink observation, not the sender's return value."""

    def __init__(self, node: str) -> None:
        """Select the exact independently observed notification node."""
        self.node = node
        self.missing = False

    def poll(self, timeout: float | None = None) -> object:
        """Read the notification model without emitting an event."""
        del timeout
        return (
            None
            if self.missing
            else SimpleNamespace(action="change", device_node=self.node)
        )


def identity(process: OwnedProcess) -> dict[str, object]:
    """Return the external kernel's independent executable/start identity model."""
    return {
        "pid": process.pid,
        "parent": process.parent,
        "start": process.start,
        "pid_namespace_device": 1,
        "pid_namespace_inode": 7,
        "executable_device": 2,
        "executable_inode": process.pid + 500,
    }


@pytest.fixture
def service(  # noqa: PLR0915 - assemble independent process, FD, metadata, argv and notification boundaries explicitly.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[
    tuple[input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor]
]:
    """Assemble one actual public service over explicit external boundary models."""
    root = tmp_path / "root"
    root.mkdir()
    hook = root / "hook"
    hook.write_bytes(b"#!/usr/bin/python3\n")
    hook.chmod(0o755)
    info = hook.stat()
    final = Final(root)
    assert final.node is not None
    final_reader = os.open(final.node.path, os.O_RDONLY)
    final.reader = final_reader
    Process.alive = {100, 200, 300, 400, 500}
    Process.parents = {100: 1, 200: 100, 300: 200, 400: 200, 500: 1}
    Process.executables = {
        200: "/usr/bin/python3",
        300: "/usr/bin/python3",
        400: "/usr/bin/retroarch",
    }
    Process.closed = []
    Process.starts = {}
    args = [
        "gameStart",
        "mrboom",
        "libretro",
        "mrboom",
        "/userdata/roms/mrboom/MrBoom.libretro",
    ]
    commands = {
        200: [
            "/usr/bin/python",
            "/usr/bin/batocera-launch",
            "-system",
            "mrboom",
            "-rom",
            args[-1],
        ],
        300: ["/usr/bin/python3", str(hook), *args],
        400: [
            "/usr/bin/retroarch",
            "-L",
            "/usr/lib/libretro/mrboom_libretro.so",
            args[-1],
        ],
    }
    context: dict[str, object] = {
        "context": ["emulationstation", {"exit": [1]}],
        "mappings": [],
    }
    monitor = Monitor(str(final.node.path))
    monkeypatch.setattr(input_lifecycle, "HOOK_PATH", hook)
    monkeypatch.setattr(input_lifecycle, "OwnedProcess", Process)
    monkeypatch.setattr(input_lifecycle, "process_receipt", identity)
    monkeypatch.setattr(input_final_state, "process_receipt", identity)
    monkeypatch.setattr(
        input_lifecycle, "process_stat", lambda pid: (Process.parents[pid], pid * 10)
    )
    monkeypatch.setattr(input_lifecycle, "command_line", lambda pid: commands[pid])
    monkeypatch.setattr(
        input_lifecycle, "live", lambda descriptor: descriptor in Process.alive
    )
    monkeypatch.setattr(input_lifecycle, "verify_application", lambda **_kwargs: None)
    monkeypatch.setattr(
        input_lifecycle, "stock_details", lambda *_args, **_kwargs: context
    )
    monkeypatch.setattr(
        input_lifecycle,
        "persisted_context",
        lambda: {"name": "retroarch", "keys": {"exit": ["KEY_LEFTSHIFT", "KEY_ESC"]}},
    )
    monkeypatch.setattr(
        input_lifecycle, "default_context_name", lambda: "emulationstation"
    )
    monkeypatch.setattr(input_lifecycle, "open_udev_monitor", lambda: monitor)
    monkeypatch.setattr(input_lifecycle, "read_ioctl_bits", lambda **_kwargs: [])
    monkeypatch.setattr(
        input_final_state, "final_input_descriptors", lambda *_args: [final_reader]
    )
    real_stat = os.fstat
    metadata_inode = final.publisher.record.identity if final.publisher.record else None

    def observed_stat(descriptor: int) -> os.stat_result:
        result = real_stat(descriptor)
        if (result.st_dev, result.st_ino) == metadata_inode:
            fields = list(result)
            fields[4] = 0
            return os.stat_result(fields)
        return result

    monkeypatch.setattr(os, "fstat", observed_stat)
    real_path_stat = Path.stat
    real_samefile = Path.samefile

    def path_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if str(path) == f"/proc/100/fd/{final_reader}":
            return real_stat(final_reader)
        return real_path_stat(path, follow_symlinks=follow_symlinks)

    def samefile(path: Path, other: str | os.PathLike[str]) -> bool:
        if str(path).startswith("/proc/") and path.name == "exe":
            return Process.executables.get(int(path.parent.name)) == str(other)
        return real_samefile(path, other)

    real_iterdir = Path.iterdir

    def processes(path: Path) -> Iterator[Path]:
        if path == Path("/proc"):
            return iter(Path("/proc") / str(pid) for pid in commands)
        return real_iterdir(path)

    monkeypatch.setattr(Path, "iterdir", processes)

    monkeypatch.setattr(Path, "stat", path_stat)
    monkeypatch.setattr(Path, "samefile", samefile)
    owner = input_lifecycle.StockGameLifecycle(
        root=root,
        uid=1000,
        gid=1000,
        env={},
        final=final,
        compositor=Process(100),
        check=lambda: None,
    )
    owner.hook = {
        "effective_executable": True,
        "inode": [info.st_dev, info.st_ino],
        "content": hook.read_text(encoding="utf-8"),
    }
    try:
        yield owner, final, commands, monitor
    finally:
        owner.close()
        os.close(final_reader)
        if final.publisher.record and final.publisher.record.fd is not None:
            os.close(final.publisher.record.fd)


def start_and_pin(
    owner: input_lifecycle.StockGameLifecycle, commands: dict[int, list[str]]
) -> list[str]:
    """Use only public event/tick before changing the modeled emulator lifetime."""
    args = commands[300][2:]
    owner.event(Process(300), args)
    owner.tick()
    assert owner.emulator is not None
    stop = ["gameStop", *args[1:]]
    commands[300] = [*commands[300][:2], *stop]
    return stop
