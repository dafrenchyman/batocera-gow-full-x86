"""Exercise public lifecycle requests around modeled process/kernel boundaries.

Files, FD identities and independent receipt publication are real. Only the
external stock process table, input device and netlink operations are modeled;
these tests do not qualify a native route or execute a privileged notification.
"""

import errno
import json
import os
import select
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar, override

import pytest

from batocera_gow.runtime import native_stock_lifecycle as lifecycle
from batocera_gow.runtime import xenia_process
from batocera_gow.runtime.input_transport import EventNode, OwnedProcess, Source
from batocera_gow.runtime.native_stock_lifecycle import (
    command_line as proc_command_line,
)
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from batocera_gow.runtime.udev_input import OwnedRecord, UdevPublisher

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
    tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor]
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
    monkeypatch.setattr(lifecycle, "HOOK_PATH", hook)
    monkeypatch.setattr(lifecycle, "OwnedProcess", Process)
    monkeypatch.setattr(lifecycle, "process_receipt", identity)
    monkeypatch.setattr(
        lifecycle, "process_stat", lambda pid: (Process.parents[pid], pid * 10)
    )
    monkeypatch.setattr(lifecycle, "command_line", lambda pid: commands[pid])
    monkeypatch.setattr(
        lifecycle, "live", lambda descriptor: descriptor in Process.alive
    )
    monkeypatch.setattr(lifecycle, "verify_application", lambda **_kwargs: None)
    monkeypatch.setattr(lifecycle, "stock_details", lambda *_args, **_kwargs: context)
    monkeypatch.setattr(
        lifecycle,
        "persisted_context",
        lambda: {"name": "retroarch", "keys": {"exit": ["KEY_LEFTSHIFT", "KEY_ESC"]}},
    )
    monkeypatch.setattr(lifecycle, "default_context_name", lambda: "emulationstation")
    monkeypatch.setattr(lifecycle, "open_udev_monitor", lambda: monitor)
    monkeypatch.setattr(lifecycle, "read_ioctl_bits", lambda **_kwargs: [])
    monkeypatch.setattr(
        lifecycle, "final_input_descriptors", lambda *_args: [final_reader]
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
    owner = lifecycle.StockGameLifecycle(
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


@pytest.mark.parametrize("damage", ["core", "content", "unrelated-launcher"])
def test_mrboom_discovery_refuses_wrong_actor_independently_of_window_text(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    damage: str,
) -> None:
    """Generic or branded display text cannot authenticate a different emulator."""
    owner, final, commands, _monitor = service
    owner.event(Process(300), commands[300][2:])
    if damage == "core":
        commands[400][2] = "/usr/lib/libretro/other_libretro.so"
    elif damage == "content":
        commands[400][-1] = "/userdata/roms/other.libretro"
    else:
        Process.parents[400] = 1
    owner.tick()
    assert owner.emulator is None
    assert final.publisher.notifications == []


def start_and_pin(
    owner: lifecycle.StockGameLifecycle, commands: dict[int, list[str]]
) -> list[str]:
    """Use only public event/tick before changing the modeled emulator lifetime."""
    args = commands[300][2:]
    owner.event(Process(300), args)
    owner.tick()
    assert owner.emulator is not None
    stop = ["gameStop", *args[1:]]
    commands[300] = [*commands[300][:2], *stop]
    return stop


def test_actual_stop_requires_death_reset_and_same_fd_and_publishes_independent_receipt(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
) -> None:
    """Only the genuine post-exit stock callback can cause exactly one CHANGE."""
    owner, final, commands, _monitor = service
    args = start_and_pin(owner, commands)
    Process.alive.remove(400)
    receipt = owner.event(Process(300), args)
    assert receipt["status"] == "passed"
    assert receipt["emulator_exited"] is True
    assert receipt["default_context_reset"] is True
    assert receipt["baseline_context"] == ["emulationstation", {"exit": [1]}]
    assert receipt["reset_context"] == receipt["baseline_context"]
    assert receipt["device_before"] == receipt["device_after"]
    assert receipt["admission_before"] == receipt["admission_after"]
    assert receipt["metadata_change"] is True
    assert receipt["independent"] is True
    assert receipt["stock_dispatched"] is True
    duration = receipt["request_seconds"]
    assert isinstance(duration, float)
    assert 0 <= duration <= 4
    assert final.publisher.notifications == ["change"]
    recorded = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert recorded == receipt
    owner.state()
    owner.state()
    assert final.publisher.notifications == ["change"]
    with pytest.raises(PermissionError, match="already consumed"):
        owner.event(Process(300), args)
    assert final.publisher.notifications == ["change"]


def test_production_start_tick_stop_needs_no_probe_or_observer_registration(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real hook establishes baseline and ordinary service tick pins the child."""
    owner, final, commands, _monitor = service
    arguments = commands[300][2:]
    owner.event(Process(300), arguments)
    assert owner.emulator is None
    original = Path.iterdir

    def processes(path: Path) -> Iterator[Path]:
        if path == Path("/proc"):
            return iter([Path("/proc/400")])
        return original(path)

    monkeypatch.setattr(Path, "iterdir", processes)
    owner.tick()
    assert owner.emulator_identity is not None
    assert owner.emulator_identity["pid"] == 400
    Process.alive.remove(400)
    arguments = ["gameStop", *arguments[1:]]
    commands[300] = [*commands[300][:2], *arguments]
    receipt = owner.event(Process(300), arguments)
    assert receipt["status"] == "passed"
    assert receipt["emulator_exited"] is True
    assert receipt["default_context_reset"] is True
    assert final.publisher.notifications == ["change"]


@pytest.mark.parametrize("read_number", [1, 2])
@pytest.mark.parametrize(
    "lifetime", ["live", "departed", "reused", "exiting", "exiting-wrong-start"]
)
def test_discovery_distinguishes_teardown_from_live_malformed_arguments(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
    read_number: int,
    lifetime: str,
) -> None:
    """A malformed nonempty argv skips only an exited actor."""
    owner, final, commands, _monitor = service
    owner.event(Process(300), commands[300][2:])
    malformed = owner.root / "malformed-cmdline"
    malformed.write_bytes(b"unterminated")
    stat_file = owner.root / "candidate-stat"
    fields = ["R", *(["0"] * 19)]
    fields[6] = "4" if lifetime.startswith("exiting") else "0"
    fields[19] = "9999" if lifetime == "exiting-wrong-start" else "4000"
    stat_file.write_text("400 (fixture ) actor) " + " ".join(fields), encoding="utf-8")
    reads = 0

    def proc_path(path: str) -> Path:
        if path == "/proc/400/cmdline":
            return malformed
        if path == "/proc/400/stat":
            return stat_file
        return Path(path)

    def arguments(pid: int) -> list[str]:
        nonlocal reads
        if pid != 400:
            return commands[pid]
        reads += 1
        if reads == read_number:
            if lifetime == "departed":
                Process.alive.remove(pid)
            elif lifetime == "reused":
                Process.starts[pid] = 9999
            return proc_command_line(pid)
        return commands[pid]

    monkeypatch.setattr(lifecycle, "Path", proc_path)
    monkeypatch.setattr(lifecycle, "command_line", arguments)
    if lifetime in ("departed", "reused", "exiting"):
        owner.tick()
        assert owner.pin_refusal is None
    else:
        with pytest.raises(ValueError, match="Missing or oversized process arguments"):
            owner.tick()
    assert reads == read_number
    assert owner.emulator is None
    assert owner.emulator_identity is None
    assert Process.closed.count(400) == 1
    assert final.publisher.notifications == []


@pytest.mark.parametrize("read_number", [1, 2])
def test_discovery_waits_for_args_after_executable_becomes_visible(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
    read_number: int,
) -> None:
    """An unfinished exec cannot kill the tick or qualify an unverified actor."""
    owner, _, commands, _ = service
    owner.event(Process(300), commands[300][2:])
    empty = owner.root / "empty-cmdline"
    empty.write_bytes(b"")
    reads = 0

    def proc_path(path: str) -> Path:
        return empty if path == "/proc/400/cmdline" else Path(path)

    def arguments(pid: int) -> list[str]:
        nonlocal reads
        if pid == 400:
            reads += 1
            if reads == read_number:
                return proc_command_line(pid)
        return commands[pid]

    monkeypatch.setattr(lifecycle, "Path", proc_path)
    monkeypatch.setattr(lifecycle, "command_line", arguments)
    owner.tick()
    assert owner.emulator is None
    assert owner.pin_refusal is None
    owner.tick()
    assert owner.emulator is not None
    assert owner.emulator.pid == 400
    assert owner.emulator.start == 4000


@pytest.mark.parametrize("read_number", [1, 2])
def test_discovery_never_adopts_a_real_zombie_during_argument_admission(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
    read_number: int,
) -> None:
    """Actual empty zombie cmdline and pidfd death cannot abort the service tick."""
    owner, final, commands, _monitor = service
    owner.event(Process(300), commands[300][2:])
    helper = Path(__file__).parent / "input_executable_fixtures/sleeper.py"
    command = [
        sys.executable,
        "-I",
        "-S",
        str(helper),
        "-L",
        "/usr/lib/libretro/mrboom_libretro.so",
        commands[300][-1],
    ]
    with subprocess.Popen(  # noqa: S603 - fixed maintained stdlib child with fixture-only backend arguments.
        command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as child:
        witness = os.pidfd_open(child.pid)
        try:
            assert child.stdout is not None
            assert select.select([child.stdout], [], [], 5)[0]
            assert child.stdout.readline() == b"ready\n"
            assert owner.launcher is not None
            owner.launcher.close()
            owner.launcher = OwnedProcess(os.getpid())
            Process.parents[child.pid] = os.getpid()
            Process.executables[child.pid] = "/usr/bin/retroarch"
            commands[child.pid] = command
            Process.executables.pop(400)
            reads = 0
            pins: list[OwnedProcess] = []

            def pin(pid: int) -> OwnedProcess:
                accepted = OwnedProcess(pid)
                pins.append(accepted)
                return accepted

            def arguments(pid: int) -> list[str]:
                nonlocal reads
                assert pid == child.pid
                reads += 1
                if reads == read_number:
                    child.terminate()
                    assert select.select([witness], [], [], 5)[0]
                    exited = os.waitid(
                        os.P_PID, child.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG
                    )
                    assert exited is not None
                    assert exited.si_pid == child.pid
                    assert Path(f"/proc/{child.pid}/cmdline").read_bytes() == b""
                return proc_command_line(pid)

            monkeypatch.setattr(lifecycle, "OwnedProcess", pin)
            monkeypatch.setattr(lifecycle, "command_line", arguments)
            owner.tick()
            assert reads == read_number
            assert owner.emulator is None
            assert owner.pin_refusal is None
            assert len(pins) == 1
            with pytest.raises(OSError, match="Bad file descriptor"):
                os.fstat(pins[0].fd)
            assert final.publisher.notifications == []
        finally:
            os.close(witness)
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)


@pytest.mark.parametrize("read_number", [1, 2])
@pytest.mark.parametrize("departed", [False, True])
def test_wine_discovery_refuses_live_malformed_environment_but_skips_teardown(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
    read_number: int,
    *,
    departed: bool,
) -> None:
    """Wine's additional procfs environment decode obeys the same pinned lifetime."""
    owner, final, commands, _monitor = service
    rom = "/userdata/roms/xbox360/private.iso"
    arguments = ["gameStart", "xbox360", "xenia-canary", "xenia-canary", rom]
    commands[200] = [
        "/usr/bin/python3",
        "/usr/bin/batocera-launch",
        "-system",
        "xbox360",
        "-rom",
        rom,
    ]
    commands[300] = [*commands[300][:2], *arguments]
    commands[400] = [str(xenia_process.CANARY), rom]
    Process.executables[400] = StockContract(V44).wine_preloader
    Process.parents[400] = 1
    owner.event(Process(300), arguments)
    empty = owner.root / "empty-environment"
    empty.write_bytes(b"")
    reads = 0

    def proc_path(path: str) -> Path:
        return empty if path == "/proc/400/environ" else Path(path)

    def selected(
        pid: int, selected_rom: str, *, selection: ImageSelection, uid: int
    ) -> bool:
        nonlocal reads
        assert (pid, selected_rom, selection, uid) == (400, rom, V44, 1000)
        reads += 1
        if reads == read_number:
            if departed:
                Process.alive.remove(pid)
            xenia_process.process_environment(pid)
        return True

    monkeypatch.setattr(xenia_process, "Path", proc_path)
    monkeypatch.setattr(xenia_process, "selected_process", selected)
    if departed:
        owner.tick()
        assert owner.pin_refusal is None
    else:
        with pytest.raises(ValueError, match="Missing or oversized generated Xenia"):
            owner.tick()
    assert reads == read_number
    assert owner.emulator is None
    assert owner.emulator_identity is None
    assert Process.closed.count(400) == 1
    assert final.publisher.notifications == []


def test_discovery_never_swallows_non_read_errors_after_candidate_exit(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A validation bug is not a recoverable procfs decode even if its actor exits."""
    owner, final, commands, _monitor = service
    owner.event(Process(300), commands[300][2:])

    def validation_failure(**_kwargs: object) -> None:
        Process.alive.remove(400)
        message = "Independent validation failure"
        raise ValueError(message)

    monkeypatch.setattr(lifecycle, "verify_application", validation_failure)
    with pytest.raises(ValueError, match="Independent validation failure"):
        owner.tick()
    assert owner.emulator is None
    assert Process.closed.count(400) == 1
    assert final.publisher.notifications == []


@pytest.mark.parametrize("backend", ["duckstation", "xenia-canary", "xemu"])
def test_production_selected_backend_discovers_and_completes_without_registration(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
) -> None:
    """Ordinary gameStart and tick must discover native and server-parented Wine."""
    owner, final, commands, _monitor = service
    system = {"duckstation": "psx", "xenia-canary": "xbox360", "xemu": "xbox"}[backend]
    rom = f"/userdata/roms/{system}/private-media"
    arguments = ["gameStart", system, backend, backend, rom]
    commands[200] = [
        "/usr/bin/python3",
        "/usr/bin/batocera-launch",
        "-system",
        system,
        "-rom",
        rom,
    ]
    commands[300] = [*commands[300][:2], *arguments]
    executable = "/usr/bin/duckstation-qt"
    commands[400] = [executable, "-batch", "-nogui", "--", rom]
    if backend == "xenia-canary":
        Process.parents[400] = 1
        executable = StockContract(V44).wine_preloader
        commands[400] = [str(xenia_process.CANARY), rom]
    elif backend == "xemu":
        executable = "/usr/bin/xemu"
        commands[400] = [
            executable,
            "-config_path",
            "/userdata/system/configs/xemu/xemu.toml",
        ]
    Process.executables[400] = executable
    monkeypatch.setattr(
        xenia_process,
        "selected_process",
        lambda pid, selected, *, selection, uid: (
            pid == 400 and selected == rom and selection == V44 and uid == 1000
        ),
    )
    assert owner.event(Process(300), arguments)["accepted"] is True
    owner.tick()
    assert owner.emulator_identity is not None
    assert owner.emulator_identity["pid"] == 400
    assert owner.emulator_identity["argv"] == commands[400]
    pinned = owner.emulator
    owner.tick()
    assert owner.emulator is pinned
    Process.alive.remove(400)
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    receipt = owner.event(Process(300), arguments)
    assert receipt["status"] == "passed"
    assert receipt["emulator_exited"] is True
    assert receipt["default_context_reset"] is True
    assert final.publisher.notifications == ["change"]


@pytest.mark.parametrize("fault", ["ambiguous", "stale", "wrong-account"])
def test_production_discovery_refuses_ambiguous_or_unowned_exact_wine_actors(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """No exact-prefix scan may choose the first match or adopt prelaunch state."""
    owner, final, commands, _monitor = service
    rom = "/userdata/roms/xbox360/private.iso"
    arguments = ["gameStart", "xbox360", "xenia-canary", "xenia-canary", rom]
    commands[200] = [
        "/usr/bin/python3",
        "/usr/bin/batocera-launch",
        "-system",
        "xbox360",
        "-rom",
        rom,
    ]
    commands[300] = [*commands[300][:2], *arguments]
    commands[400] = [str(xenia_process.CANARY), rom]
    Process.parents[400] = 1
    Process.executables[400] = StockContract(V44).wine_preloader
    if fault == "ambiguous":
        commands[401] = list(commands[400])
        Process.parents[401] = 1
        Process.executables[401] = Process.executables[400]
        Process.alive.add(401)
    elif fault == "stale":
        Process.starts[400] = 1000
    monkeypatch.setattr(
        xenia_process,
        "selected_process",
        lambda pid, selected, *, selection, uid: (
            pid in (400, 401) and selected == rom and selection == V44 and uid == 1000
        ),
    )
    owner.event(Process(300), arguments)
    if fault == "wrong-account":

        def refuse_account(**_kwargs: object) -> None:
            message = "Application account changed"
            raise PermissionError(message)

        monkeypatch.setattr(lifecycle, "verify_application", refuse_account)
    owner.tick()
    assert owner.emulator is None
    assert owner.pin_refusal is not None
    assert 400 in Process.closed
    if fault == "ambiguous":
        assert 401 in Process.closed
        del commands[401]
    owner.tick()
    assert owner.emulator is None
    Process.alive.discard(400)
    Process.alive.discard(401)
    monkeypatch.setattr(lifecycle, "verify_application", lambda **_kwargs: None)
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    with pytest.raises(PermissionError, match="pinned emulator death"):
        owner.event(Process(300), arguments)
    assert final.publisher.notifications == []


@pytest.mark.parametrize("altered", [False, True])
def test_duckstation_hook_pins_only_the_exact_stock_native_command(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    *,
    altered: bool,
) -> None:
    """A PSX hook cannot wake another emulator or an altered generated command."""
    owner, final, commands, _monitor = service
    arguments = [
        "gameStart",
        "psx",
        "duckstation",
        "duckstation",
        "/userdata/roms/psx/private.chd",
    ]
    commands[200] = [
        "/usr/bin/python",
        "/usr/bin/batocera-launch",
        "-system",
        "psx",
        "-rom",
        arguments[-1],
    ]
    commands[300] = [*commands[300][:2], *arguments]
    commands[400] = [
        "/usr/bin/duckstation-qt",
        "-batch",
        "-nogui",
        "--",
        arguments[-1],
    ]
    Process.executables[400] = "/usr/bin/duckstation-qt"
    if altered:
        commands[400].insert(1, "-visual")
    assert owner.event(Process(300), arguments)["accepted"] is True
    owner.tick()
    if altered:
        assert owner.emulator is None
        assert final.publisher.notifications == []
        return
    assert owner.emulator is not None
    Process.alive.remove(400)
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    receipt = owner.event(Process(300), arguments)
    assert receipt["status"] == "passed"
    assert receipt["arguments"] == arguments
    assert receipt["emulator_exited"] is True
    assert receipt["neutral"] is True
    assert final.publisher.notifications == ["change"]


@pytest.mark.parametrize(
    "failure",
    [
        "live-emulator",
        "changed-device",
        "refused-request",
        "wrong-arguments",
        "missing-admission",
        "wrong-launcher",
        "context-not-reset",
        "changed-fd",
    ],
)
def test_refused_lifecycle_never_emits_success_or_wakes_from_observation(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    failure: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stock ignoring a callback's error cannot manufacture a successful receipt."""
    owner, final, commands, _monitor = service
    args = start_and_pin(owner, commands)
    if failure != "live-emulator":
        Process.alive.remove(400)
    if failure == "changed-device":
        owner.device = {"foreign": True}
    elif failure == "refused-request":
        final.publisher.refused = True
    elif failure == "wrong-arguments":
        args[-1] = "/unowned.libretro"
    elif failure == "missing-admission":
        owner.hook["effective_executable"] = False
    elif failure == "wrong-launcher":
        commands[200][-1] = "/another.libretro"
    elif failure == "context-not-reset":
        monkeypatch.setattr(
            lifecycle,
            "stock_details",
            lambda *_args, **_kwargs: {"context": ["retroarch", {"exit": [42, 1]}]},
        )
    elif failure == "changed-fd":
        owner.admission = [{"fd": 999, "node_identity": [1, 2, 3]}]
    with pytest.raises((PermissionError, RuntimeError, ValueError)):
        owner.event(Process(300), args)
    assert final.publisher.notifications == []
    recorded = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert recorded["status"] != "passed"


def test_later_state_reads_reject_final_node_replacement(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
) -> None:
    """Earlier readiness never masks later device loss or changed input admission."""
    owner, final, commands, _monitor = service
    start_and_pin(owner, commands)
    assert owner.state()["device"]
    assert final.node is not None
    replacement = owner.root / "replacement"
    replacement.write_bytes(b"foreign final")
    replacement.replace(final.node.path)
    with pytest.raises(RuntimeError, match="same final"):
        owner.state()
    assert final.publisher.notifications == []


def test_missing_independent_change_observation_fails_even_after_sender_success(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A successful sender is not an independently observed metadata callback."""
    owner, final, commands, monitor = service
    args = start_and_pin(owner, commands)
    Process.alive.remove(400)
    monitor.missing = True
    ticks = iter(index / 10 for index in range(1000))
    monkeypatch.setattr(time, "monotonic", lambda: next(ticks))
    with pytest.raises(TimeoutError, match="CHANGE observation missing"):
        owner.event(Process(300), args)
    assert final.publisher.notifications == ["change"]
    receipt = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert receipt["status"] == "failed"
    assert receipt["metadata_change"] is False


def test_held_final_keyboard_refuses_metadata_change_within_existing_bound(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The callback waits for real neutral input rather than manufacturing release."""
    owner, final, commands, _monitor = service
    args = start_and_pin(owner, commands)
    Process.alive.remove(400)
    ticks = iter(index / 10 for index in range(1000))
    monkeypatch.setattr(time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(lifecycle, "_bits", lambda *_args: [42])
    with pytest.raises(TimeoutError, match="remained held"):
        owner.event(Process(300), args)
    assert final.publisher.notifications == []
    receipt = json.loads((owner.root / "stock-game-stop.json").read_bytes())
    assert receipt["status"] == "failed"
    assert receipt["metadata_change"] is False


@pytest.mark.parametrize(
    "scenario",
    [
        "complete",
        "replaced-directory",
        "symlink-directory",
        "wrong-owner",
        "writable-directory",
        "occupied-file",
        "symlink-file",
    ],
)
def test_root_callback_receipt_survives_runtime_without_replacing_other_files(
    scenario: str,
) -> None:
    """Actual root-owned publication survives exit and refuses path substitution."""
    helper = Path(__file__).parent / "native_executable_fixtures/stock_game_receipt.py"
    sudo = shutil.which("sudo")
    assert sudo is not None
    completed = subprocess.run(  # noqa: S603 - resolved sudo executes only the maintained fixture and closed scenario.
        [sudo, "-n", sys.executable, str(helper), scenario],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert result["refused"] is (scenario != "complete")
    if scenario == "complete":
        assert result["receipt"] == {
            "status": "passed",
            "event": "gameStop",
            "caller": {"pid": 42},
        }
        assert (result["uid"], result["mode"], result["nlink"]) == (0, 0o600, 1)
        assert result["repeat_refused"] is True
        assert result["original_retained"] is True
    elif scenario == "occupied-file":
        assert result["other_retained"] is True
    elif scenario == "symlink-file":
        assert result["outside_retained"] is True


@pytest.mark.parametrize(
    "scenario", ["collect-complete", "collect-missing", "collect-wrong-owner"]
)
@pytest.mark.parametrize(
    ("case", "canonical_id"),
    [
        ("mrboom-mrboom", "mrboom/wayland"),
        ("mrboom-mrboom", "mrboom/wayland/refusal/launcher-error"),
        ("xbox-xemu", "xemu/stock"),
    ],
)
@pytest.mark.parametrize("display_backend", ["stock-labwc", "xwayland-openbox"])
def test_independent_root_collection_outlives_container_without_app_authority(
    scenario: str,
    case: str,
    canonical_id: str,
    display_backend: str,
) -> None:
    """A vanished runtime needs root evidence, never an application receipt copy."""
    helper = Path(__file__).parent / "native_executable_fixtures/stock_game_receipt.py"
    sudo = shutil.which("sudo")
    assert sudo is not None
    completed = subprocess.run(  # noqa: S603 - resolved sudo executes only the maintained fixture and closed scenario.
        [
            sudo,
            "-n",
            sys.executable,
            str(helper),
            scenario,
            case,
            display_backend,
            canonical_id,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert "emulator-probe.json" in result["files"]
    if display_backend == "xwayland-openbox" or (
        canonical_id.endswith("/launcher-error") and scenario == "collect-missing"
    ):
        assert "stock_game_stop_receipt" not in result
        assert "stock_game_stop_receipt_failure" not in result
    elif scenario == "collect-complete":
        assert result["stock_game_stop_receipt"] == {
            "status": "passed",
            "event": "gameStop",
            "caller": {"pid": 42},
        }
        assert "stock_game_stop_receipt_failure" not in result
    else:
        error = result["stock_game_stop_receipt_failure"]
        assert error["operation"] == "read-stock-game-stop-receipt"
        assert (error["class"], error["errno"]) == (
            ("FileNotFoundError", errno.ENOENT)
            if scenario == "collect-missing"
            else ("NativeError", None)
        )
        assert "stock_game_stop_receipt" not in result


@pytest.mark.parametrize(
    ("scenario", "case", "canonical_id", "received", "failure"),
    [
        (
            "collect-missing",
            "psx-duckstation",
            "duckstation/opengl/refusal/pre-chord-death",
            False,
            None,
        ),
        (
            "collect-complete",
            "psx-duckstation",
            "duckstation/opengl/refusal/pre-chord-death",
            True,
            None,
        ),
        (
            "collect-malformed",
            "psx-duckstation",
            "duckstation/opengl/refusal/pre-chord-death",
            False,
            "JSONDecodeError",
        ),
        (
            "collect-terminal-missing",
            "psx-duckstation",
            "duckstation/opengl",
            False,
            "FileNotFoundError",
        ),
        (
            "collect-complete",
            "xbox360-xenia-canary",
            "xenia/canary/refusal/pre-chord-death",
            True,
            None,
        ),
        (
            "collect-complete",
            "xbox360-xenia-canary",
            "xenia/canary",
            True,
            "FileNotFoundError",
        ),
    ],
    ids=[
        "refused-before-chord",
        "unexpected-receipt",
        "malformed-receipt",
        "normal-exit-then-failed",
        "refused-canary-partial-receipt",
        "passed-canary-missing-cold",
    ],
)
def test_root_game_stop_collection_requires_only_reached_terminal_receipts(
    scenario: str,
    case: str,
    canonical_id: str,
    *,
    received: bool,
    failure: str | None,
) -> None:
    """Real root evidence survives or fails independently of the final probe."""
    helper = Path(__file__).parent / "native_executable_fixtures/stock_game_receipt.py"
    sudo = shutil.which("sudo")
    assert sudo is not None
    completed = subprocess.run(  # noqa: S603 - resolved sudo runs the maintained fixture with closed inputs.
        [
            sudo,
            "-n",
            sys.executable,
            str(helper),
            scenario,
            case,
            "stock-labwc",
            canonical_id,
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    result = json.loads(completed.stdout)
    assert "emulator-probe.json" in result["files"]
    receipt = result.get("stock_game_stop_receipt")
    if received:
        expected = {"status": "passed", "event": "gameStop", "caller": {"pid": 42}}
        assert receipt == (
            {"fresh": expected} if case == "xbox360-xenia-canary" else expected
        )
    else:
        assert receipt is None
    if failure is None:
        assert "stock_game_stop_receipt_failure" not in result
    else:
        assert result["stock_game_stop_receipt_failure"]["class"] == failure


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "metadata",
        "alternate-config",
        "extra-argument",
        "foreign-launcher",
        "replaced",
    ],
)
def test_xemu_stock_hook_refuses_metadata_or_changed_launch_actor(
    service: tuple[lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor],
    fault: str,
) -> None:
    """Only the exact stock game actor can earn an independent completion receipt."""
    owner, final, commands, _monitor = service
    arguments = ["gameStart", "xbox", "xemu", "xemu", "/userdata/roms/xbox/private.iso"]
    commands[200] = [
        "/usr/bin/python3",
        "/usr/bin/batocera-launch",
        "-system",
        "xbox",
        "-rom",
        arguments[-1],
    ]
    commands[300] = [*commands[300][:2], *arguments]
    commands[400] = [
        "/usr/bin/xemu",
        "-config_path",
        "/userdata/system/configs/xemu/xemu.toml",
    ]
    Process.executables[400] = "/usr/bin/xemu"
    if fault == "metadata":
        commands[400] = ["/usr/bin/xemu", "-version"]
    elif fault == "alternate-config":
        commands[400][-1] = "/userdata/system/configs/xemu/other.toml"
    elif fault == "extra-argument":
        commands[400].append("-version")
    elif fault == "foreign-launcher":
        Process.parents[400] = 1
    assert owner.event(Process(300), arguments)["accepted"] is True
    owner.tick()
    if fault in ("metadata", "alternate-config", "extra-argument", "foreign-launcher"):
        assert owner.emulator is None
        assert final.publisher.notifications == []
        return
    assert owner.emulator is not None
    arguments[0] = "gameStop"
    commands[300] = [*commands[300][:2], *arguments]
    if fault == "replaced":
        Process.starts[400] = 4001
        owner.tick()
        with pytest.raises(PermissionError):
            owner.event(Process(300), arguments)
        assert final.publisher.notifications == []
    else:
        Process.alive.remove(400)
        receipt = owner.event(Process(300), arguments)
        assert receipt["status"] == "passed"
        assert receipt["arguments"] == arguments
        assert receipt["emulator_exited"] is True
        assert receipt["default_context_reset"] is True
        assert final.publisher.notifications == ["change"]
