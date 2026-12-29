"""Retain raw focus failures and one original acquisition or RPC budget."""

import json
import socket
import time
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace

import pytest

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.diagnostics.input.receiver import (
    consumer_focus,
    consumer_phases,
    consumer_process,
    consumer_terminal,
    consumers,
    control,
    evidence,
    native,
    native_pointer,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.selection import ImageSelection


@pytest.mark.parametrize("fault", ["none", "repeat", "stuck"])
def test_focus_wait_keeps_raw_dirty_snapshot_without_advancing_events(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    fault: str,
) -> None:
    """Focus readiness cannot discard keys or held state to manufacture neutrality."""
    child, marker = external_consumer
    marker.with_name("fault").write_text(fault, encoding="ascii")
    marker.write_bytes(b"ready")
    probe = native.NativeProbe()
    probe.consumer_diagnostic.consumers["wayland"] = child
    row: dict[str, object] = {"focus": []}
    with pytest.raises(evidence.ProbeError, match=r"held SPACE|unconsumed key events"):
        probe.consumer_diagnostic.wait_focus(
            row,
            "wayland",
            focused=True,
            budget_ns=10_000_000_000,
            before_ns=child.launched_ns,
        )
    stage = evidence.object_rows(row["focus"])[0]
    assert stage["status"] == "failed"
    assert stage["error"]
    assert stage["snapshot"] is child.latest
    snapshot = evidence.object_record(stage["snapshot"])
    assert snapshot["events"]
    assert snapshot["sequence_start"] == child.offset == 0
    assert int(str(snapshot["sequence_end"])) > 0
    assert (
        int(str(stage["before_ns"]))
        <= int(str(snapshot["sampled_ns"]))
        <= int(str(stage["after_ns"]))
    )


@pytest.mark.parametrize("failure", ["already-expired", "positive-reply-too-late"])
def test_focus_wait_uses_one_launch_deadline_and_retains_late_positive(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Model only the clock boundary; successful real RPC cannot reset acquisition."""
    child, _marker = external_consumer
    probe = native.NativeProbe()
    probe.consumer_diagnostic.consumers["wayland"] = child
    budget = 10_000_000_000
    skew = 0
    calls: list[float] = []
    actual_snapshot = child.snapshot

    def snapshot(*, timeout: float = 1) -> dict[str, object]:
        nonlocal skew
        calls.append(timeout)
        value = actual_snapshot(timeout=timeout)
        skew = budget + 1
        return value

    def now() -> int:
        if failure == "already-expired":
            return child.launched_ns + budget
        return time.monotonic_ns() + skew

    row: dict[str, object] = {"focus": []}
    with monkeypatch.context() as clock:
        clock.setattr(
            consumer_process,
            "time",
            SimpleNamespace(monotonic_ns=now, sleep=time.sleep),
        )
        clock.setattr(
            consumer_focus, "time", SimpleNamespace(monotonic_ns=now, sleep=time.sleep)
        )
        clock.setattr(
            consumer_phases, "time", SimpleNamespace(monotonic_ns=now, sleep=time.sleep)
        )
        clock.setattr(
            consumer_terminal,
            "time",
            SimpleNamespace(monotonic_ns=now, sleep=time.sleep),
        )
        clock.setattr(
            native_pointer, "time", SimpleNamespace(monotonic_ns=now, sleep=time.sleep)
        )
        clock.setattr(child, "snapshot", snapshot)
        with pytest.raises(evidence.ProbeError, match="original absolute deadline"):
            probe.consumer_diagnostic.wait_focus(
                row,
                "wayland",
                focused=True,
                budget_ns=budget,
                before_ns=child.launched_ns,
            )
    stage = evidence.object_rows(row["focus"])[0]
    assert stage["status"] == "failed"
    assert stage["before_ns"] == child.launched_ns
    assert int(str(stage["after_ns"])) - child.launched_ns >= budget
    assert child.offset == 0
    if failure == "already-expired":
        assert calls == []
        assert stage["snapshot"] is None
    else:
        assert len(calls) == 1
        assert 0 < calls[0] <= 5
        assert stage["snapshot"] is child.latest
        state = evidence.object_record(stage["snapshot"])
        assert state["focused"] is True
        assert state["events"] == []
        assert state["sequence_start"] == state["sequence_end"] == 0


def test_focus_acquisition_continues_one_pending_read_without_resending(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A five-second RPC ceiling cannot silently shorten original acquisition10."""
    child, _marker = external_consumer
    probe = native.NativeProbe()
    probe.consumer_diagnostic.consumers["wayland"] = child
    actual_packet, actual_send = (
        input_shortcut_protocol.packet,
        input_shortcut_protocol.send_packet,
    )
    skew = 0
    sent: list[Mapping[str, object]] = []
    read_timeouts: list[float | None] = []

    def send(channel: socket.socket, value: Mapping[str, object]) -> None:
        sent.append(dict(value))
        actual_send(channel, value)

    def receive(channel: socket.socket) -> dict[str, object]:
        nonlocal skew
        read_timeouts.append(channel.gettimeout())
        if len(read_timeouts) == 1:
            skew = 5_000_000_000
            message = "modeled first bounded receive"
            raise TimeoutError(message)
        return actual_packet(channel)

    row: dict[str, object] = {"focus": []}
    with monkeypatch.context() as boundary:
        boundary.setattr(
            consumer_process,
            "time",
            SimpleNamespace(
                monotonic_ns=lambda: time.monotonic_ns() + skew,
                sleep=time.sleep,
            ),
        )
        boundary.setattr(
            consumer_focus,
            "time",
            SimpleNamespace(
                monotonic_ns=lambda: time.monotonic_ns() + skew,
                sleep=time.sleep,
            ),
        )
        boundary.setattr(
            consumer_phases,
            "time",
            SimpleNamespace(
                monotonic_ns=lambda: time.monotonic_ns() + skew,
                sleep=time.sleep,
            ),
        )
        boundary.setattr(
            consumer_terminal,
            "time",
            SimpleNamespace(
                monotonic_ns=lambda: time.monotonic_ns() + skew,
                sleep=time.sleep,
            ),
        )
        boundary.setattr(
            native_pointer,
            "time",
            SimpleNamespace(
                monotonic_ns=lambda: time.monotonic_ns() + skew,
                sleep=time.sleep,
            ),
        )
        boundary.setattr(consumer_process, "send_packet", send)
        boundary.setattr(consumer_process, "packet", receive)
        probe.consumer_diagnostic.wait_focus(
            row,
            "wayland",
            focused=True,
            budget_ns=10_000_000_000,
            before_ns=child.launched_ns,
        )
    assert sent == [{"command": "snapshot"}]
    assert len(read_timeouts) == 2
    assert read_timeouts[0] == 5
    assert read_timeouts[1] is not None
    assert 0 < read_timeouts[1] < 5
    assert child.pending_snapshot_ns is None
    assert child.offset == 0
    stage = evidence.object_rows(row["focus"])[0]
    assert stage["status"] == "passed"
    assert stage["snapshot"] is child.latest
    assert stage["before_ns"] == child.launched_ns
    assert (
        5_000_000_000
        <= int(str(stage["after_ns"])) - child.launched_ns
        <= 10_000_000_000
    )


@pytest.mark.parametrize("failure", ["none", "send-exhausted-budget"])
def test_terminal_snapshot_keeps_send_and_receive_in_one_absolute_budget(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """A slow real send leaves only the remaining time for the same reply."""
    child, _marker = external_consumer
    # Child startup is outside this independently budgeted slow-send operation.
    assert child.snapshot()["status"] == "ready"
    started = time.monotonic_ns()
    elapsed = 0
    read_timeouts: list[float | None] = []
    send, receive = input_shortcut_protocol.send_packet, input_shortcut_protocol.packet

    def send_snapshot(channel: socket.socket, value: Mapping[str, object]) -> None:
        nonlocal elapsed
        send(channel, value)
        elapsed = 1_900_000_000 if failure == "none" else 2_000_000_001

    def read_snapshot(channel: socket.socket) -> dict[str, object]:
        read_timeouts.append(channel.gettimeout())
        return receive(channel)

    monkeypatch.setattr(
        consumer_process,
        "time",
        SimpleNamespace(monotonic_ns=lambda: started + elapsed),
    )
    monkeypatch.setattr(
        consumer_focus, "time", SimpleNamespace(monotonic_ns=lambda: started + elapsed)
    )
    monkeypatch.setattr(
        consumer_phases, "time", SimpleNamespace(monotonic_ns=lambda: started + elapsed)
    )
    monkeypatch.setattr(
        consumer_terminal,
        "time",
        SimpleNamespace(monotonic_ns=lambda: started + elapsed),
    )
    monkeypatch.setattr(
        native_pointer, "time", SimpleNamespace(monotonic_ns=lambda: started + elapsed)
    )
    monkeypatch.setattr(consumer_process, "send_packet", send_snapshot)
    monkeypatch.setattr(consumer_process, "packet", read_snapshot)
    if failure == "none":
        state = child.snapshot(timeout=2, deadline_ns=started + 2_000_000_000)
        assert state["status"] == "ready"
        assert read_timeouts == [0.1]
    else:
        with pytest.raises(evidence.ProbeError, match="deadline"):
            child.snapshot(timeout=2, deadline_ns=started + 2_000_000_000)
        assert read_timeouts == []


def test_failed_initial_focus_is_published_before_any_root_case(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An actor's real dirty snapshot survives refusal before diagnostic authority."""
    child, marker = external_consumer
    marker.write_bytes(b"ready")
    probe = native.NativeProbe()
    probe.mode = child.mode
    probe.consumer_diagnostic.mode = child.mode

    def launched(
        backend: str, *, mode: ProducerMode, selection: ImageSelection
    ) -> consumer_process.ConsumerProcess:
        assert backend == "wayland"
        assert mode == child.mode
        assert selection == probe.consumer_diagnostic.selection
        return child

    monkeypatch.setattr(consumers, "ConsumerProcess", launched)

    def root_forbidden(_value: Mapping[str, object]) -> dict[str, object]:
        pytest.fail("Root phase must not run after failed focus readiness")

    monkeypatch.setattr(control, "request", root_forbidden)
    with pytest.raises(evidence.ProbeError, match="unconsumed key events"):
        probe.consumer_diagnostic.consumer_phase("normal-native-initial")
    assert len(probe.consumer_diagnostic.consumer_cases) == 1
    row = probe.consumer_diagnostic.consumer_cases[0]
    assert row["status"] == "failed"
    assert "root_phase" not in row
    assert "phase_boundary" not in row
    probe.output = marker.parent / "transport-probe.json"
    probe.consumer_diagnostic.publish_consumers()
    receipt = evidence.object_record(
        json.loads(
            (marker.parent / "native-transport-consumers.json").read_bytes(),
        )
    )
    stored = evidence.object_rows(receipt["cases"])[0]
    stage = evidence.object_rows(stored["focus"])[0]
    assert stage["status"] == "failed"
    assert stage["error"]
    snapshot = evidence.object_record(stage["snapshot"])
    assert child.pin is not None
    assert snapshot["pid"] == child.pin.pid
    assert snapshot["start"] == child.pin.start
    assert snapshot["events"]
    assert snapshot["sequence_start"] == 0
    assert receipt["status"] == "failed"
    assert child.offset == 0
