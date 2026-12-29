"""Native fixtures."""

import fcntl
import json
import os
import shutil
import stat
import sys

import pytest

import batocera_gow.runtime.input.process_pins as input_process_pins
import batocera_gow.runtime.input.sources as input_sources
from batocera_gow.runtime.diagnostics.input.inspection import (
    keyboard,
    legacy,
    native,
    shortcut,
)
from batocera_gow.runtime.input import processes
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.runtime.input.inspection.proc_fixtures import RuntimeFiles


def prepare_native_runtime(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publish confined native roots and exact kernel-device observations."""
    package = runtime_files.path("/opt/gow-full-x86")
    package.mkdir(parents=True, exist_ok=True)
    (package / "image-selection.json").write_text(
        json.dumps(ImageSelection("44", "v3", "stock-labwc").record())
    )
    monkeypatch.setattr(legacy, "RUNTIME_ROOT", package)
    monkeypatch.setattr(native, "RUNTIME_ROOT", package)
    monkeypatch.setattr(shortcut, "RUNTIME_ROOT", package)
    monkeypatch.setattr(processes, "RUNTIME_ROOT", package)
    runtime_files.process(
        1,
        0,
        [0],
        "/opt/gow-full-x86/runtime.py",
        action="entrypoint",
        fields={"Uid": "0\t0\t0\t0", "Gid": "0\t0\t0\t0"},
    )
    init = runtime_files.root / "proc/1"
    (init / "ns").mkdir()
    (init / "ns/pid").symlink_to("/proc/self/ns/pid")
    (init / "exe").symlink_to(sys.executable)
    namespace, executable = (init / "ns/pid").stat(), (init / "exe").stat()
    runtime_files.init_identity = {
        "start_time_ticks": 100,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }
    shutil.rmtree(runtime_files.root / "proc/7")
    for pid, parent, command in (
        (22, 1, "/opt/gow-full-x86/stock_hotkeys.py"),
        (23, 1, "/usr/bin/labwc"),
        (24, 23, "/usr/bin/emulationstation"),
    ):
        runtime_files.process(pid, parent, [1000], command)
        (runtime_files.root / f"proc/{pid}/fd").mkdir()
    runtime_files.status.update(
        {
            "display_backend": "stock-labwc",
            "app_gid": 1000,
            "compositor_pid": 23,
            "compositor_start": 2300,
            "final_source_start": 2200,
            "ready": True,
            "worker_connected": False,
            "route": "stock-final-keyboard-to-LabWC-libinput",
            "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
            "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
            "input_fds": [64],
            "sources": [
                {
                    "role": "final",
                    "name": "batocera hotkeys",
                    "source_pid": 22,
                    "sysname": "input10",
                    "node": "/dev/input/event10",
                }
            ],
        }
    )
    event = runtime_files.root / "dev/input/event10"
    event.parent.mkdir(parents=True)
    event.touch()
    event_info = os.stat_result(
        (stat.S_IFCHR | 0o600, 8, 1, 1, 0, 0, 0, 0, 0, 0),
        {"st_rdev": os.makedev(13, 74)},
    )
    runtime_files.devices[event] = event_info
    (runtime_files.root / "proc/1/fd").mkdir()
    for path, info in (
        (
            runtime_files.root / "proc/1/fd/11",
            runtime_files.devices[runtime_files.root / "dev/uinput"],
        ),
        (
            runtime_files.root / "proc/22/fd/9",
            runtime_files.devices[runtime_files.root / "dev/uinput"],
        ),
        (runtime_files.root / "proc/23/fd/64", event_info),
    ):
        path.touch()
        runtime_files.devices[path] = info
    monkeypatch.setattr(input_sources, "Path", runtime_files.path)
    monkeypatch.setattr(input_process_pins, "Path", runtime_files.path)
    runtime_files.publish()

    def duplicate(actor: input_process_pins.OwnedProcess, number: int) -> int:
        return os.open(
            runtime_files.root / f"proc/{actor.pid}/fd/{number}", os.O_RDONLY
        )

    monkeypatch.setattr(input_process_pins.OwnedProcess, "duplicate", duplicate)
    for module in (keyboard, native, shortcut):
        monkeypatch.setattr(module, "sysname", lambda _descriptor: "input10")
    original_ioctl = fcntl.ioctl
    original_fstat = os.fstat
    event_inode = event.stat().st_dev, event.stat().st_ino

    def observed_fstat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) == event_inode:
            return event_info
        return info

    def ioctl(
        descriptor: int,
        request: int,
        data: bytearray,
        mutate: bool,  # noqa: FBT001 - external ioctl positional ABI.
    ) -> int:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) != event_inode:
            assert mutate is True
            result: object = original_ioctl(descriptor, request, data, mutate)
            assert isinstance(result, int)
            return result
        bits = {0x80604521: [30], 0x80084522: runtime_files.final_relative}[request]
        for bit in bits:
            data[bit // 8] |= 1 << (bit % 8)
        return 0

    monkeypatch.setattr(os, "fstat", observed_fstat)
    monkeypatch.setattr(fcntl, "ioctl", ioctl)
