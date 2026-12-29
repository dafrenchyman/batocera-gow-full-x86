"""Exercise narrow missing-node admission without masking real stock failures."""

from __future__ import annotations

import errno
import os
import socket
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

import batocera_gow.runtime.input.stock.hotkeys as input_stock_hotkeys
from batocera_gow.runtime.input.ordinary import StockCompletion
from batocera_gow.runtime.input.stock.hotkeys import InputDevice, admit_device

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from pathlib import Path

    from batocera_gow.runtime.input.ordinary import Event
from batocera_gow.runtime.input.ordinary import OwnedInput


@dataclass
class Device:
    """Only the kernel-advertised pyudev path involved in node admission."""

    device_node: str | None


def test_unexposed_event_node_is_the_only_ignored_open() -> None:
    """A shared sysfs device absent from the private /dev is not an owned input."""

    def missing(_daemon: object, device: InputDevice) -> None:
        raise FileNotFoundError(errno.ENOENT, "fixture absent node", device.device_node)

    admit_device(
        missing, object(), Device("/dev/input/event52"), final_node="/dev/input/event53"
    )
    with pytest.raises(FileNotFoundError):
        admit_device(
            missing,
            object(),
            Device("/dev/input/event53"),
            final_node="/dev/input/event53",
        )
    with pytest.raises(FileNotFoundError):
        admit_device(
            missing,
            object(),
            Device("/userdata/private"),
            final_node="/dev/input/event53",
        )
    with pytest.raises(FileNotFoundError):
        admit_device(missing, object(), Device(None), final_node="/dev/input/event53")


def test_existing_node_permissions_and_unrelated_missing_files_remain_fatal() -> None:
    """Namespace adaptation must not hide permission, policy or owned failures."""

    def permission(_daemon: object, device: InputDevice) -> None:
        raise PermissionError(
            errno.EACCES, "fixture protected node", device.device_node
        )

    def unrelated(_daemon: object, _device: InputDevice) -> None:
        raise FileNotFoundError(
            errno.ENOENT, "fixture missing policy", "/userdata/policy"
        )

    device = Device("/dev/input/event52")
    with pytest.raises(PermissionError):
        admit_device(permission, object(), device, final_node="/dev/input/event53")
    with pytest.raises(FileNotFoundError):
        admit_device(unrelated, object(), device, final_node="/dev/input/event53")


class Output:
    """Model one final and independently record constructor calls."""

    fd = 12

    def __init__(self) -> None:
        """Start an empty final-output transcript."""
        self.events: list[list[int]] = []

    def write(self, etype: int, code: int, value: int) -> None:
        """Record one emitted event."""
        self.events.append([etype, code, value])

    def syn(self) -> None:
        """Record one final frame boundary."""
        self.events.append([0, 0, 0])


class Reader:
    """Use a real pinned file descriptor at the modeled evdev boundary."""

    path = "/dev/input/event83"
    name = "evmapy"
    info = object()

    def __init__(self, fd: int) -> None:
        """Own the supplied real descriptor until close."""
        self.fd = fd
        self.closed = False

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Expose only the independently specified source capability union."""
        del verbose, absinfo
        return {0: [0], 1: [42, 59], 2: [8]}

    async def async_read_loop(self) -> AsyncIterator[Event]:
        """Expose an empty source without manufacturing final output."""
        events: tuple[Event, ...] = ()
        for event in events:
            yield event

    def close(self) -> None:
        """Close the original source descriptor once."""
        if not self.closed:
            os.close(self.fd)
            self.closed = True


class Loop:
    """Observe admission through the supplied unchanged loop factory."""

    def __init__(
        self,
        device: OwnedInput,
        mappings: dict[int, str],
        begin: Callable[[str], Awaitable[object]],
        *,
        debug: bool,
    ) -> None:
        """Record constructor inputs without substituting stock processing."""
        self.device = device
        self.mappings = mappings
        self.active_hotkeys: dict[int, object] = {}
        self.begin = begin
        self.debug = debug
        self.started = False

    def start(self, complete: Callable[[input_stock_hotkeys.StockLoop], None]) -> Loop:
        """Record admission of the original supplied loop."""
        del complete
        self.started = True
        return self


def test_owned_association_empty_admission_retains_original_loop_and_sole_final(  # noqa: PLR0915 - retain the complete admission, rejection and sole-final ownership assertions together.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Empty mappings need no dummy action; other devices retain stock admission."""
    calls: list[dict[int, list[int]]] = []
    unrelated: list[str | None] = []
    output = Output()
    source = tmp_path / "source"
    source.touch()
    reader = Reader(os.open(source, os.O_RDONLY))

    def target_factory(*, name: str, events: dict[int, list[int]]) -> Output:
        assert name == "batocera hotkeys"
        calls.append(events)
        return output

    evdev = SimpleNamespace(UInput=target_factory, InputDevice=lambda _node: reader)
    api = SimpleNamespace(
        evdev=evdev, DeviceLoop=Loop, get_device_mapping=lambda _reader, _debug: {}
    )

    class Daemon:
        def __init__(self, *, permanent: bool, debug: bool) -> None:
            assert permanent
            self.debug = debug
            self.device_loops: dict[str, input_stock_hotkeys.StockLoop] = {}
            self.target = evdev.UInput(
                name="batocera hotkeys",
                events={1: [1, 42, 57, 59, 139, 174, 272], 2: [0, 1]},
            )

        def __add_udev_device(self, device: Device) -> None:
            unrelated.append(device.device_node)

        async def __begin_hotkey(self, _action: str) -> object:
            return None

        def __on_device_loop_complete(
            self, _loop: input_stock_hotkeys.StockLoop
        ) -> None:
            return

        async def run(self) -> None:
            return

    info = os.fstat(reader.fd)
    route = {
        "node": reader.path,
        "name": "evmapy",
        "node_identity": [info.st_dev, info.st_ino, info.st_rdev],
        "events": {"1": [42, 59], "2": [8]},
        "final": {
            "process": {"pid": os.getpid(), "start": 10},
            "creator_fd": 12,
            "sysname": "input77",
        },
    }
    monkeypatch.setattr(input_stock_hotkeys, "process_stat", lambda _pid: (1, 10))
    monkeypatch.setattr(input_stock_hotkeys, "sysname", lambda _fd: "input77")
    monkeypatch.setattr(
        input_stock_hotkeys, "device_identity", lambda _name: ("event77", 13)
    )
    monkeypatch.setattr(
        input_stock_hotkeys,
        "load_route",
        lambda node: route if node == reader.path else None,
    )
    completion_root, completion_stock = socket.socketpair(
        socket.AF_UNIX, socket.SOCK_SEQPACKET
    )
    completion = StockCompletion(completion_stock, generation=7, token=9021)
    monkeypatch.setattr(
        input_stock_hotkeys, "connect_completion", lambda _route: completion
    )
    try:
        daemon = input_stock_hotkeys.construct_daemon(Daemon, api)
        assert evdev.UInput is target_factory
        assert api.DeviceLoop is Loop
        assert daemon.target is output
        assert calls == [{1: [1, 42, 57, 59, 139, 174, 272], 2: [0, 1, 8]}]
        # This exact stock-private seam is the approved admission boundary.
        handler = getattr(daemon, "_Daemon__add_udev_device")  # noqa: B009 - the runtime subclass supplies this inspected stock-private seam.
        handler(Device("/dev/input/event90"))
        assert unrelated == ["/dev/input/event90"]
        handler(Device(reader.path))
        handler(Device(reader.path))
        assert isinstance(daemon, input_stock_hotkeys.OwnedDaemon)
        assert list(daemon.device_loops) == [reader.path]
        loop = daemon.device_loops[reader.path]
        assert isinstance(loop, Loop)
        assert loop.started
        assert loop.mappings == {}
        assert loop.device.target is output
        wrong = {
            **route,
            "final": {
                "process": {"pid": os.getpid(), "start": 10},
                "creator_fd": 13,
                "sysname": "input77",
            },
        }
        assert isinstance(api, input_stock_hotkeys.StockAPI)
        with pytest.raises(RuntimeError, match="different stock final creator"):
            input_stock_hotkeys.admit_owned(api, daemon, wrong)
        loop.device.close()
        assert reader.closed
    finally:
        reader.close()
        completion_stock.close()
        completion_root.close()


def test_final_constructor_factory_is_restored_on_bootstrap_failure() -> None:
    """A failed inspected constructor cannot leak its narrow factory adaptation."""

    def target_factory(*, name: str, events: dict[int, list[int]]) -> Output:
        del name, events
        msg = "modeled failed uinput creation"
        raise OSError(msg)

    evdev = SimpleNamespace(UInput=target_factory, InputDevice=lambda _node: None)
    api = SimpleNamespace(
        evdev=evdev, DeviceLoop=Loop, get_device_mapping=lambda _reader, _debug: {}
    )

    class Daemon:
        def __init__(self, *, permanent: bool, debug: bool) -> None:
            del permanent, debug
            evdev.UInput(name="batocera hotkeys", events={1: [1], 2: [0, 1]})

        def __add_udev_device(self, _device: Device) -> None:
            return

    with pytest.raises(OSError, match="failed uinput"):
        input_stock_hotkeys.construct_daemon(Daemon, api)
    assert evdev.UInput is target_factory
