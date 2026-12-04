"""Exercise ordinary stream output while leaving mapped stock events untouched."""

import asyncio
import json
import socket
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest

from batocera_gow.runtime.native_ordinary import OwnedInput, StockCompletion


@dataclass
class Event:
    """Modeled kernel event at the evdev reader boundary."""

    type: int
    code: int
    value: int


class Reader:
    """Expose finite actual event order and observable reader closure."""

    fd = -1
    path = "/dev/input/event83"
    name = "evmapy"
    info = object()

    def __init__(self, events: list[Event]) -> None:
        """Retain an independent finite event sequence."""
        self.events = events
        self.closed = 0

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Expose the modeled kernel's fixed key and relative capabilities."""
        del verbose, absinfo
        return {0: [0], 1: [42, 59, 139], 2: [0, 1, 8]}

    async def async_read_loop(self) -> AsyncIterator[Event]:
        """Yield the supplied events in their original order."""
        for event in self.events:
            yield event

    def close(self) -> None:
        """Count closure of the original reader."""
        self.closed += 1


class Output:
    """Record writes to the borrowed sole final target, never create another."""

    fd = 12

    def __init__(self) -> None:
        """Start an empty final-output transcript."""
        self.events: list[list[int]] = []

    def write(self, etype: int, code: int, value: int) -> None:
        """Record one final event."""
        self.events.append([etype, code, value])

    def syn(self) -> None:
        """Record one synchronization boundary."""
        self.events.append([0, 0, 0])


async def consume(source: OwnedInput) -> list[list[int]]:
    """Collect exactly the events that unchanged stock DeviceLoop receives."""
    return [
        [event.type, event.code, event.value]
        async for event in source.async_read_loop()
    ]


def test_raw_frames_forward_once_and_mapped_events_reach_stock() -> None:
    """Raw SHIFT/F1 and pointer output coexist with unchanged shortcut processing."""
    reader = Reader(
        [
            Event(1, 42, 1),
            Event(1, 59, 1),
            Event(0, 0, 0),
            Event(1, 139, 1),
            Event(1, 139, 0),
            Event(2, 0, 7),
            Event(2, 8, -1),
            Event(0, 0, 0),
            Event(1, 42, 0),
            Event(1, 59, 0),
            Event(0, 0, 0),
        ]
    )
    target = Output()
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [42, 59, 139], "2": [0, 1, 8]},
        mappings=lambda: {139: "menu"},
        active=lambda _code: False,
    )
    delivered = asyncio.run(consume(source))
    assert [event for event in delivered if event[0] == 1] == [[1, 139, 1], [1, 139, 0]]
    assert target.events == [
        [1, 42, 1],
        [1, 59, 1],
        [0, 0, 0],
        [2, 0, 7],
        [2, 8, -1],
        [0, 0, 0],
        [1, 42, 0],
        [1, 59, 0],
        [0, 0, 0],
    ]
    source.close()
    source.close()
    assert reader.closed == 1
    assert target.events[-1] == [0, 0, 0]


def test_withdrawal_releases_only_raw_holds_in_original_press_order() -> None:
    """Stock owns mapped cancellation; this wrapper owns raw neutralization."""
    reader = Reader([Event(1, 42, 1), Event(1, 59, 1), Event(1, 139, 1)])
    target = Output()
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [42, 59, 139], "2": []},
        mappings=lambda: {139: "unavailable-current-action"},
        active=lambda _code: False,
    )
    assert asyncio.run(consume(source)) == [[1, 139, 1]]
    source.close()
    assert target.events == [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0], [0, 0, 0]]
    assert reader.closed == 1


def test_mapping_change_does_not_steal_an_existing_raw_release() -> None:
    """A new shortcut association cannot strand a key pressed as raw output."""
    reader = Reader([Event(1, 42, 1), Event(1, 42, 0)])
    target = Output()
    calls = 0

    def mappings() -> dict[int, str]:
        nonlocal calls
        calls += 1
        return {} if calls == 1 else {42: "menu"}

    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [42], "2": []},
        mappings=mappings,
        active=lambda _code: False,
    )
    assert asyncio.run(consume(source)) == []
    source.close()
    assert target.events == [[1, 42, 1], [1, 42, 0], [0, 0, 0]]


def test_mapped_noop_is_never_reinterpreted_as_ordinary_keyboard_output() -> None:
    """Association membership, not current action availability, controls routing."""
    reader = Reader([Event(1, 139, 1), Event(1, 139, 0)])
    target = Output()
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [139], "2": []},
        mappings=lambda: {139: "menu"},
        active=lambda _code: False,
    )
    assert asyncio.run(consume(source)) == [[1, 139, 1], [1, 139, 0]]
    source.close()
    assert target.events == []


def test_unconfigured_relative_event_fails_closed_and_releases_raw_holds() -> None:
    """A root route cannot authorize capabilities absent from its actual union."""
    reader = Reader([Event(1, 42, 1), Event(2, 8, 1)])
    target = Output()
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [42], "2": [0, 1]},
        mappings=dict,
        active=lambda _code: False,
    )
    with pytest.raises(OSError, match="Unconfigured ordinary relative output"):
        asyncio.run(consume(source))
    source.close()
    assert target.events == [[1, 42, 1], [1, 42, 0], [0, 0, 0]]


def test_source_recreation_retains_final_and_neutralizes_each_generation() -> None:
    """A new shortcut source cannot inherit the old wrapper's raw hold ownership."""
    target = Output()
    first = OwnedInput(
        reader=Reader([Event(1, 42, 1)]),
        target=target,
        events={"1": [42], "2": []},
        mappings=dict,
        active=lambda _code: False,
    )
    assert asyncio.run(consume(first)) == []
    first.close()
    second = OwnedInput(
        reader=Reader([Event(1, 42, 1), Event(1, 42, 0), Event(0, 0, 0)]),
        target=target,
        events={"1": [42], "2": []},
        mappings=dict,
        active=lambda _code: False,
    )
    assert asyncio.run(consume(second)) == [[0, 0, 0]]
    second.close()
    assert first.target is second.target is target
    assert target.fd == 12
    assert target.events == [
        [1, 42, 1],
        [1, 42, 0],
        [0, 0, 0],
        [1, 42, 1],
        [1, 42, 0],
        [0, 0, 0],
    ]


def test_syn_dropped_releases_raw_holds_before_stock_cancel() -> None:
    """Lost source synchronization cannot strand a raw final key."""
    target = Output()
    source = OwnedInput(
        reader=Reader([Event(1, 42, 1), Event(0, 3, 0)]),
        target=target,
        events={"1": [42], "2": []},
        mappings=dict,
        active=lambda _code: False,
    )
    with pytest.raises(OSError, match="lost synchronization"):
        asyncio.run(consume(source))
    source.close()
    assert target.events == [[1, 42, 1], [1, 42, 0], [0, 0, 0]]


def test_mapping_removal_retains_original_stock_activation_release() -> None:
    """An active stock action, not a new mapping, owns repeat and release."""
    reader = Reader([Event(1, 139, 1), Event(1, 139, 2), Event(1, 139, 0)])
    target = Output()
    mappings = {139: "menu"}
    active: set[int] = set()
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [139], "2": []},
        mappings=lambda: mappings,
        active=lambda code: code in active,
    )

    async def consume_with_context_change() -> list[list[int]]:
        received: list[list[int]] = []
        async for event in source.async_read_loop():
            received.append([event.type, event.code, event.value])
            if event.value == 1:
                active.add(event.code)
                mappings.clear()
            elif event.value == 0:
                active.remove(event.code)
        return received

    assert asyncio.run(consume_with_context_change()) == [
        [1, 139, 1],
        [1, 139, 2],
        [1, 139, 0],
    ]
    source.close()
    assert active == set()
    assert target.events == []
    assert reader.closed == 1


def test_raw_repeats_stay_owned_until_release_after_real_mapping_change() -> None:
    """Changing context after a raw press must not swallow its repeat/release."""
    mappings: dict[int, str] = {}

    class ChangingReader(Reader):
        async def async_read_loop(self) -> AsyncIterator[Event]:
            yield Event(1, 42, 1)
            mappings[42] = "menu"
            yield Event(1, 42, 2)
            yield Event(1, 42, 0)
            yield Event(0, 0, 0)

    reader = ChangingReader([])
    target = Output()
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [42], "2": []},
        mappings=lambda: mappings,
        active=lambda _code: False,
    )
    assert asyncio.run(consume(source)) == [[0, 0, 0]]
    source.close()
    assert target.events == [[1, 42, 1], [1, 42, 2], [1, 42, 0], [0, 0, 0]]
    assert reader.closed == 1


def test_close_before_first_iteration_releases_reader_without_output() -> None:
    """Original stock cancellation can close a task before the wrapper is entered."""
    reader = Reader([Event(1, 42, 1)])
    target = Output()
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [42], "2": []},
        mappings=dict,
        active=lambda _code: False,
    )
    source.close()
    source.close()
    assert reader.closed == 1
    assert target.events == []


@pytest.mark.parametrize("queued", [True, False])
def test_completion_waits_for_consumed_release_handler_not_empty_active_state(
    *, queued: bool
) -> None:
    """A private marker cannot acknowledge queued or suspended stock handling."""

    async def observe() -> None:
        """Observe queue admission and a real suspended consumer separately."""
        entered, finish = asyncio.Event(), asyncio.Event()
        parent, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        parent.settimeout(0)
        target = Output()
        reader = Reader([Event(1, 139, 0), Event(0, 1, 9021), Event(0, 0, 0)])
        source = OwnedInput(
            reader=reader,
            target=target,
            events={"1": [139], "2": []},
            mappings=lambda: {139: "exit"},
            active=lambda _code: False,
            completion=StockCompletion(channel=peer, generation=7, token=9021),
        )
        handled: list[int] = []

        async def stock_consumer() -> None:
            """Hold a consumed keyup until its handler is explicitly completed."""
            async for event in source.async_read_loop():
                handled.append(event.value)
                entered.set()
                await finish.wait()

        task = asyncio.create_task(stock_consumer())
        try:
            if not queued:
                await entered.wait()
            with pytest.raises(BlockingIOError):
                parent.recv(1024)
            finish.set()
            await task
            assert json.loads(parent.recv(1024)) == {
                "phase": "drained",
                "generation": 7,
                "token": 9021,
            }
            assert handled == [0]
            assert target.events == []
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            source.close()
            parent.close()
        assert reader.closed == 1
        assert peer.fileno() == -1

    asyncio.run(asyncio.wait_for(observe(), 3))


@pytest.mark.parametrize("failure", ["wrong-token", "duplicate", "dead", "syn-dropped"])
def test_completion_failure_never_leaks_marker_or_bypasses_loss(
    failure: str,
) -> None:
    """Only one matching terminal frame may ACK; loss still fails closed."""
    parent, peer = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    peer.settimeout(1)
    target = Output()
    completion = StockCompletion(peer, generation=7, token=9021)
    events = [Event(1, 42, 1), Event(0, 1, 9020 if failure == "wrong-token" else 9021)]
    if failure == "duplicate":
        events.append(Event(0, 1, 9021))
    elif failure == "syn-dropped":
        events.append(Event(0, 3, 0))
    reader = Reader(events)
    source = OwnedInput(
        reader=reader,
        target=target,
        events={"1": [42], "2": []},
        mappings=dict,
        active=lambda _code: False,
        completion=completion,
    )
    try:
        if failure == "dead":
            parent.close()
        with pytest.raises(
            OSError,
            match={
                "dead": "Broken pipe",
                "syn-dropped": "lost synchronization",
                "wrong-token": "Unexpected stock completion marker",
                "duplicate": "Unexpected stock completion marker",
            }[failure],
        ):
            asyncio.run(consume(source))
    finally:
        source.close()
        parent.close()
        peer.close()
    assert reader.closed == 1
    assert target.events == [[1, 42, 1], [1, 42, 0], [0, 0, 0]]
