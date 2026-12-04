"""CPU-only original-stock completion regression; no real input or service opens.

Run with the qualified stock interpreter/uvloop and the candidate runtime package
on PYTHONPATH. Only platform construction, the evdev reader and final writer are
recording boundaries. Original action, pointer-reset, subprocess and cancellation
methods are neither copied nor replaced. Every row retains the three-second cap.
"""

import asyncio
import errno
import importlib
import json
import os
import shlex
import socket
import sys
import tempfile
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from batocera_gow.runtime.native_ordinary import Event, OwnedInput, StockCompletion

stock = importlib.import_module("hotkeygen.daemon")
utils = importlib.import_module("hotkeygen.utils")
uvloop = importlib.import_module("uvloop")


@dataclass
class Input:
    """The original stock loop consumes only these evdev event fields."""

    type: int
    code: int
    value: int


class Reader:
    """Control queue admission without replacing any stock event handler."""

    fd = -1
    path = "/dev/input/event-completion-recording-boundary"
    name = "evmapy"
    info = object()

    def __init__(self) -> None:
        """Allocate a real asynchronous queue for the controlled reader."""
        self.queue: asyncio.Queue[tuple[Input | OSError, asyncio.Event]] = (
            asyncio.Queue()
        )
        self.closed = 0

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Advertise one original stock-mapped KEY_EXIT."""
        del verbose, absinfo
        return {0: [0], 1: [174]}

    def put(self, event: Input | OSError) -> asyncio.Event:
        """The gate means the original handler returned, not merely keyup popped."""
        handled = asyncio.Event()
        self.queue.put_nowait((event, handled))
        return handled

    async def async_read_loop(self) -> AsyncIterator[Event]:
        """Preserve event ordering, including the producer's terminal frame."""
        while True:
            event, handled = await self.queue.get()
            if isinstance(event, OSError):
                raise event
            yield event
            handled.set()

    def close(self) -> None:
        """Record the original stock completion callback's reader ownership."""
        self.closed += 1


class Final:
    """Record original pointer reset and numeric output, never execute actions."""

    fd = -1

    def __init__(self) -> None:
        """Start an independent final-event transcript and held-key set."""
        self.events: list[tuple[int, int, int]] = []
        self.held: set[int] = set()
        self.relative: set[int] = set()
        self.reset_started = asyncio.Event()

    def write(self, etype: int, code: int, value: int) -> None:
        """Observe original numeric press/release and actual reset entry."""
        self.events.append((etype, code, value))
        if etype == 1:
            if value == 1:
                self.held.add(code)
            elif value == 0:
                self.held.discard(code)
        elif etype == 2 and value == -10000:
            self.relative.add(code)

    def syn(self) -> None:
        """Expose the original reset's pre-await SYN without replacing its sleep."""
        self.events.append((0, 0, 0))
        if self.relative == {0, 1}:
            self.relative.clear()
            self.reset_started.set()


async def observe(mode: str, counter: Path) -> dict[str, object]:  # noqa: PLR0915 - keep original stock's fixed schedules together.
    """Run two genuine held activations through original stock method bodies."""
    reader, final = Reader(), Final()
    receiver, sender = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    receiver.settimeout(0)
    sender.settimeout(3)
    completion = StockCompletion(sender, generation=7, token=9021)
    command = "printf 'command\\n' >> " + shlex.quote(str(counter))
    await asyncio.to_thread(counter.write_bytes, b"")
    daemon = object.__new__(stock.Daemon)
    daemon.debug, daemon.permanent = False, False
    daemon.target = final
    daemon.background_tasks, daemon.device_loops = set(), {}
    daemon.context = utils.get_hotkeys_context(
        {"name": "completion-command", "keys": {"exit": command}},
        include_common=False,
    )
    source = OwnedInput(
        reader=reader,
        target=final,
        events={"1": [174]},
        mappings=lambda: loop.mappings,
        active=lambda code: code in loop.active_hotkeys,
        completion=completion,
    )
    loop = stock.DeviceLoop(
        source, {174: "exit"}, daemon._Daemon__begin_hotkey, debug=False
    )
    daemon.device_loops[reader.path] = loop
    loop.start(daemon._Daemon__on_device_loop_complete)
    original_task = loop.task
    counts = [0]

    async def commands() -> None:
        """Reap the actual shell processes through stock's registered tasks."""
        results = await asyncio.gather(*tuple(daemon.background_tasks))
        assert all(result == 0 for result in results)

    async def remove() -> None:
        """Withdraw through the original stock udev-removal method."""
        await daemon._Daemon__handle_udev_remove(
            SimpleNamespace(device_node=reader.path)
        )

    try:
        await reader.put(Input(1, 174, 1)).wait()
        assert await asyncio.to_thread(counter.read_bytes) == b""
        await reader.put(Input(1, 174, 0)).wait()
        await commands()
        assert await asyncio.to_thread(counter.read_bytes) == b"command\n"
        counts.append(1)
        numeric = mode in {"numeric-release", "numeric-cancel"}
        if numeric:
            daemon.context = utils.get_hotkeys_context(
                {
                    "name": "completion-numeric",
                    "keys": {"exit": ["KEY_LEFTCTRL", "KEY_F12"]},
                },
                include_common=False,
            )
        await reader.put(Input(1, 174, 1)).wait()
        assert await asyncio.to_thread(counter.read_bytes) == b"command\n"
        assert 174 in loop.active_hotkeys
        if numeric:
            assert final.held == {29, 88}
        counts.append(1)
        final.reset_started.clear()
        if mode in {"queued-up", "pointer-reset", "numeric-release"}:
            # No yield between up and marker: the queued-up case is genuinely
            # pending when neutralization ends. The source stays alive for ACK.
            reader.put(Input(1, 174, 0))
            reader.put(Input(0, 1, 9021))
            reader.put(Input(0, 0, 0))
            if mode == "pointer-reset":
                await final.reset_started.wait()
                assert not loop.active_hotkeys
                assert not completion.sent
            acknowledgement = await asyncio.get_running_loop().sock_recv(receiver, 4096)
            assert json.loads(acknowledgement) == {
                "phase": "drained",
                "generation": 7,
                "token": 9021,
            }
            await remove()
        elif mode == "enodev":
            reader.put(OSError(errno.ENODEV, "Recording source removed"))
            # Original stock catches ENODEV and cancels holds before returning.
            await original_task
            assert original_task.done()
            assert not original_task.cancelled()
            assert original_task.exception() is None
            assert not loop.active_hotkeys
            assert not completion.sent
        elif mode == "queued-cancel":
            reader.put(Input(1, 174, 0))
            await remove()
        elif mode == "pointer-reset-cancel":
            reader.put(Input(1, 174, 0))
            await final.reset_started.wait()
            assert not loop.active_hotkeys
            await remove()
        else:
            assert mode == "numeric-cancel"
            await remove()
        await commands()
        expected = 2 if mode in {"queued-up", "pointer-reset"} else 1
        assert await asyncio.to_thread(counter.read_bytes) == b"command\n" * expected
        counts.append(expected)
        assert not final.held
        assert all(etype != 0 or code == 0 for etype, code, _value in final.events)
        return {"mode": mode, "counts": counts, "acknowledged": completion.sent}
    finally:
        await loop.stop()
        await commands()
        receiver.close()
        sender.close()
        assert original_task.done()
        assert not daemon.device_loops
        assert reader.closed == 1
        assert not final.held


async def run() -> list[dict[str, object]]:
    """Keep all successful and abnormal rows under their original fixed cap."""
    with tempfile.TemporaryDirectory(prefix="stock-completion-") as directory:
        # Each await finishes before the next original stock schedule starts.
        return [
            await asyncio.wait_for(observe(mode, Path(directory) / "counter"), 3)
            for mode in (
                "queued-up",
                "pointer-reset",
                "numeric-release",
                "enodev",
                "queued-cancel",
                "pointer-reset-cancel",
                "numeric-cancel",
            )
        ]


def main() -> None:
    """Require the qualified original stock sources and actual Wayland branch."""
    assert os.environ.get("WAYLAND_DISPLAY") == "completion-recording-boundary"
    stock_file, utils_file = stock.__file__, utils.__file__
    assert stock_file is not None
    assert utils_file is not None
    assert Path(stock_file).is_file()
    assert Path(utils_file).is_file()
    assert (
        stock.asyncio.create_subprocess_shell
        is asyncio.subprocess.create_subprocess_shell
    )
    sys.stdout.write(json.dumps({"rows": uvloop.run(run())}, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
