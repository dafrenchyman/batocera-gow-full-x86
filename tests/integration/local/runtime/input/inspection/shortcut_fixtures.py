"""Shortcut fixtures."""

import fcntl
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import batocera_gow.runtime.input.process_pins as input_process_pins
import batocera_gow.runtime.input.sources as input_sources
from batocera_gow.common.records import record
from batocera_gow.runtime.diagnostics.input.inspection import (
    devices,
    keyboard,
    native,
    shortcut,
)
from batocera_gow.runtime.input.worker import stock
from tests.integration.local.runtime.input.inspection.proc_fixtures import RuntimeFiles
from tests.integration.local.runtime.input.shortcut.executable_fixtures import (
    descriptor as descriptor_fixture,
)


def prepare_shortcut_runtime(  # noqa: C901, PLR0915 - independent kernel observations and fault variants stay explicit in this one fixture.
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, damage: str
) -> dict[str, object]:
    """Model kernel ioctls only; retain a real deleted FD and child pidfd."""
    runtime_files.keyboard_lock(monkeypatch)
    runtime = runtime_files.root / "run/gow-full-x86-native"
    lock = runtime / "shortcut-inspection.lock"
    lock.touch(mode=0o600)
    grant = runtime / "shortcut-grant-owned/inner/uinput"
    grant.parent.mkdir(parents=True)
    child = subprocess.Popen(  # noqa: S603 - checked ordinary-file fixture, no devices.
        [
            sys.executable,
            "-B",
            str(Path(descriptor_fixture.__file__)),
            str(grant),
            damage,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    runtime_files.children[42] = child
    if child.stdout is None:
        message = "Fixture child handshake missing"
        raise RuntimeError(message)
    number = record(json.loads(child.stdout.readline()))["fd"]
    if not isinstance(number, int):
        message = "Fixture descriptor number missing"
        raise TypeError(message)
    runtime_files.process(42, 1, [1000], "shortcut")
    process = runtime_files.root / "proc/42"
    descriptors = process / "fd"
    descriptors.mkdir()
    (process / "fdinfo").mkdir()
    (process / "ns").mkdir()
    (process / "ns/pid").symlink_to("/proc/self/ns/pid")
    (process / "exe").symlink_to(sys.executable)
    (process / "cmdline").write_bytes(
        b"\0".join(
            [
                sys.executable.encode(),
                b"-E",
                b"-s",
                b"-B",
                b"/opt/gow-full-x86/stock_shortcut_worker.py",
                b"5",
                b"6",
                b"1000",
                b"1000",
                b"1000",
                b"",
            ]
        )
    )
    live_fd = Path(f"/proc/{child.pid}/fd/{number}")
    retained = live_fd.stat()
    creator = os.stat_result(
        (
            stat.S_IFCHR | 0o600,
            retained.st_ino,
            retained.st_dev,
            retained.st_nlink,
            1000,
            1000,
            0,
            0,
            0,
            0,
        ),
        {"st_rdev": os.makedev(10, 223)},
    )
    alias = descriptors / str(number)
    alias.symlink_to(str(grant) + ("" if damage == "linked" else " (deleted)"))
    runtime_files.devices[alias] = creator
    (process / f"fdinfo/{number}").write_bytes(
        Path(f"/proc/{child.pid}/fdinfo/{number}").read_bytes()
    )
    target = runtime_files.root / "dev/input/event20"
    target.touch()
    target_info = os.stat_result(
        (stat.S_IFCHR | 0o640, 20, 1, 1, 0, 1000, 0, 0, 0, 0),
        {"st_rdev": os.makedev(13, 84)},
    )
    runtime_files.devices[target] = target_info
    module = runtime_files.path(stock.__file__)
    module.parent.mkdir(parents=True)
    module.write_bytes(b"root-owned modeled installed module\n")
    launcher = runtime_files.root / "opt/gow-full-x86/stock_shortcut_worker.py"
    launcher.write_bytes(b"root-owned modeled installed launcher\n")
    init = record(runtime_files.init_identity)
    state: dict[str, object] = {
        "schema": 1,
        "generation": 1,
        "phase": "running",
        "uid": 1000,
        "gid": 1000,
        "child": {
            "pid": 42,
            "parent": 1,
            "start": 4200,
            **{key: value for key, value in init.items() if key != "start_time_ticks"},
        },
        "creator": number,
        "grant_identity": list(input_sources.node_identity(creator)),
        "grant_path": str(grant),
        "sysname": "input20",
        "event": str(target),
        "devt": target_info.st_rdev,
        "node_identity": list(input_sources.node_identity(target_info)),
        "events": {"1": [] if damage.startswith("empty-") else [30], "2": []},
        "output": damage.removeprefix("empty-")
        if damage.startswith("empty-")
        else "usable",
    }
    route = runtime / "shortcut-ordinary.json"
    if not damage.startswith("empty-"):
        daemon = runtime_files.root / "proc/22"
        (daemon / "ns").mkdir()
        (daemon / "ns/pid").symlink_to("/proc/self/ns/pid")
        (daemon / "exe").symlink_to(sys.executable)
        final_info = runtime_files.devices[runtime_files.root / "dev/input/event10"]
        route_value: dict[str, object] = {
            "schema": 1,
            "generation": 1,
            "phase": "running",
            "uid": 1000,
            "child": state["child"],
            "node": str(target),
            "name": "evmapy",
            "node_identity": list(input_sources.node_identity(target_info)),
            "sysname": "input20",
            "events": {"1": [30], "2": []},
            "bus_address": "unix:path=/owned-fixture/bus",
            "final": {
                "node": "/dev/input/event10",
                "node_identity": list(input_sources.node_identity(final_info)),
                "sysname": "input10",
                "creator_fd": 9,
                "process": {
                    "pid": 22,
                    "parent": 1,
                    "start": 2200,
                    **{
                        key: value
                        for key, value in init.items()
                        if key != "start_time_ticks"
                    },
                },
                "events": {"1": [30], "2": [0, 1, 8]},
            },
        }
        if damage == "route-generation":
            route_value["generation"] = 2
        elif damage == "route-final-identity":
            route_value["final"] = dict(
                record(route_value["final"]), node_identity=[1, 99, 1]
            )
        if damage != "route-missing":
            route.write_text(json.dumps(route_value), encoding="utf-8")
        sysfs = runtime_files.root / "sys/class/input/input20/event20"
        sysfs.mkdir(parents=True)
    original_fstat = os.fstat
    trusted = {path.stat().st_ino for path in (lock, module, launcher)}
    if route.exists():
        trusted.add(route.stat().st_ino)
    publication = runtime / "shortcut-state.json"
    publication.write_text(json.dumps(state), encoding="utf-8")
    trusted.add(publication.stat().st_ino)
    published_values = list(publication.stat())
    published_values[4] = published_values[5] = 0
    runtime_files.devices[publication] = os.stat_result(published_values)

    def observed_fstat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) == (retained.st_dev, retained.st_ino):
            return creator
        if info.st_ino == target.stat().st_ino and info.st_dev == target.stat().st_dev:
            return target_info
        if info.st_ino in trusted:
            values = list(info)
            values[4] = values[5] = 0
            return os.stat_result(values)
        return info

    def duplicate(actor: input_process_pins.OwnedProcess, fd: int) -> int:
        return os.open(
            live_fd
            if actor.pid == 42
            else runtime_files.root / f"proc/{actor.pid}/fd/{fd}",
            os.O_RDONLY | os.O_CLOEXEC,
        )

    def kernel_name(descriptor: int) -> str:
        if os.fstat(descriptor).st_ino == retained.st_ino:
            if damage == "creator-growth-during-inspection":
                unexpected = runtime_files.root / "proc/1/fd/78"
                unexpected.touch()
                runtime_files.devices[unexpected] = runtime_files.devices[
                    runtime_files.root / "dev/uinput"
                ]
            return "input20"
        return "input10"

    original_ioctl = fcntl.ioctl

    def ioctl(
        descriptor: int,
        request: int,
        data: bytearray,
        mutate: bool,  # noqa: FBT001 - external ioctl positional ABI.
    ) -> int:
        if os.fstat(descriptor).st_rdev != target_info.st_rdev:
            if damage == "final-capability-loss" and request == 0x80604521:
                return 0
            assert mutate is True
            result: object = original_ioctl(descriptor, request, data, mutate)
            assert isinstance(result, int)
            return result
        if request == 0x81004506:
            data[:7] = b"evmapy\0"
        else:
            bits = {
                0x80084520: [0] if damage.startswith("empty-") else [0, 1],
                0x80604521: [] if damage.startswith("empty-") else [30],
                0x80084522: [],
            }[request]
            if damage == "capability-growth" and request == 0x80604521:
                bits = [30, 31]
            for bit in bits:
                data[bit // 8] |= 1 << (bit % 8)
        return 0

    def stock_details(  # noqa: PLR0913 - models the exact subprocess.run boundary, not an application API.
        args: list[str],
        *,
        env: dict[str, str],
        cwd: Path,
        capture_output: bool,
        check: bool,
        timeout: int,
    ) -> subprocess.CompletedProcess[bytes]:
        del cwd
        assert args == [
            sys.executable,
            "-E",
            "-s",
            "-B",
            "-m",
            "batocera_gow.runtime.input.bus",
            "details",
        ]
        assert env["DBUS_SYSTEM_BUS_ADDRESS"] == "unix:path=/owned-fixture/bus"
        assert capture_output is True
        assert check is True
        assert timeout == 3
        details: dict[str, object] = {
            "pid": 99 if damage == "stock-wrong-daemon" else 22,
            "uid": 1000,
            "context": ["emulationstation", {"menu": 57}],
            "mappings": []
            if damage == "stock-missing-source"
            else [
                [
                    [str(target), "evmapy", "event20.json", "/owned-fixture"],
                    [
                        {"30": "menu"},
                        {} if damage == "stock-active-diff" else {"30": "menu"},
                    ],
                ]
            ],
        }
        return subprocess.CompletedProcess(
            args=args, returncode=0, stdout=json.dumps(details).encode()
        )

    monkeypatch.setattr(subprocess, "run", stock_details)

    monkeypatch.setattr(os, "fstat", observed_fstat)
    monkeypatch.setattr(input_process_pins.OwnedProcess, "duplicate", duplicate)
    for observer in (keyboard, native, shortcut):
        monkeypatch.setattr(observer, "sysname", kernel_name)
    for observer in (devices, shortcut):
        monkeypatch.setattr(
            observer,
            "device_identity",
            lambda _name: ("event20", target_info.st_rdev),
        )
    monkeypatch.setattr(fcntl, "ioctl", ioctl)
    return state
