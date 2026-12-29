"""Exercise public lifecycle requests around modeled process/kernel boundaries.

Files, FD identities and independent receipt publication are real. Only the
external stock process table, input device and netlink operations are modeled;
these tests do not qualify a native route or execute a privileged notification.
"""

import os
import select
import subprocess
import sys
from pathlib import Path

import pytest

import batocera_gow.runtime.input.lifecycle as input_lifecycle
import batocera_gow.runtime.input.processes as input_processes
from batocera_gow.runtime.emulators.xenia import process as xenia_process
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import command_line as proc_command_line
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.runtime.input.lifecycle.fixtures import (
    Final,
    Monitor,
    Process,
)

V44 = ImageSelection("44", "v3", "stock-labwc")


@pytest.mark.parametrize("damage", ["core", "content", "unrelated-launcher"])
def test_mrboom_discovery_refuses_wrong_actor_independently_of_window_text(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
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


@pytest.mark.parametrize("read_number", [1, 2])
@pytest.mark.parametrize(
    "lifetime", ["live", "departed", "reused", "exiting", "exiting-wrong-start"]
)
def test_discovery_distinguishes_teardown_from_live_malformed_arguments(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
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

    monkeypatch.setattr(input_lifecycle, "Path", proc_path)
    monkeypatch.setattr(input_processes, "Path", proc_path)
    monkeypatch.setattr(input_lifecycle, "command_line", arguments)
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
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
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

    monkeypatch.setattr(input_lifecycle, "Path", proc_path)
    monkeypatch.setattr(input_processes, "Path", proc_path)
    monkeypatch.setattr(input_lifecycle, "command_line", arguments)
    owner.tick()
    assert owner.emulator is None
    assert owner.pin_refusal is None
    owner.tick()
    assert owner.emulator is not None
    assert owner.emulator.pid == 400
    assert owner.emulator.start == 4000


@pytest.mark.parametrize("read_number", [1, 2])
def test_discovery_never_adopts_a_real_zombie_during_argument_admission(
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    monkeypatch: pytest.MonkeyPatch,
    read_number: int,
) -> None:
    """Actual empty zombie cmdline and pidfd death cannot abort the service tick."""
    owner, final, commands, _monitor = service
    owner.event(Process(300), commands[300][2:])
    helper = Path(__file__).parents[2] / "processes/sleeper.py"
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

            monkeypatch.setattr(input_lifecycle, "OwnedProcess", pin)
            monkeypatch.setattr(input_lifecycle, "command_line", arguments)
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
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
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
    service: tuple[
        input_lifecycle.StockGameLifecycle, Final, dict[int, list[str]], Monitor
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A validation bug is not a recoverable procfs decode even if its actor exits."""
    owner, final, commands, _monitor = service
    owner.event(Process(300), commands[300][2:])

    def validation_failure(**_kwargs: object) -> None:
        Process.alive.remove(400)
        message = "Independent validation failure"
        raise ValueError(message)

    monkeypatch.setattr(input_lifecycle, "verify_application", validation_failure)
    with pytest.raises(ValueError, match="Independent validation failure"):
        owner.tick()
    assert owner.emulator is None
    assert Process.closed.count(400) == 1
    assert final.publisher.notifications == []
