"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import os
import socket
import struct
import time
from collections.abc import Iterator

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
    native,
    native_pointer,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.process_pins import OwnedProcess
from tests.integration.local.runtime.diagnostics.input.receiver.fixtures import (
    TranscriptPad,
    TranscriptReceiver,
)

POINTER_CASE = "stock_context_pointer_button"


def set_x11_target(
    *,
    probe: native.NativeProbe,
    receiver: TranscriptReceiver,
    monkeypatch: pytest.MonkeyPatch,
    child: int | None,
) -> None:
    """Supply only the bounded X server's target reply or timeout."""
    receiver.window = 51
    desktop = object.__new__(Desktop)

    def pointer_child(*, deadline: float) -> int:
        assert 0 < deadline - time.monotonic() < 0.051
        if child is None:
            raise TimeoutError
        return child

    monkeypatch.setattr(desktop, "native_pointer_child", pointer_child)
    monkeypatch.setattr(desktop, "dimensions", lambda: (1200, 600))
    probe.desktop = desktop


@pytest.fixture
def native_pointer_probe(
    receiver_probe: tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad],
) -> Iterator[tuple[native.NativeProbe, TranscriptReceiver, TranscriptPad]]:
    """Provide a selected case with a real process pin and independent input I/O."""
    shared, receiver, pad = receiver_probe
    probe = native.NativeProbe()
    probe.selected_case = POINTER_CASE
    probe.receiver, probe.pad, probe.evdev = receiver, pad, shared.evdev
    probe.mode = ProducerMode(width=1200, height=600, refresh=60)
    pin = OwnedProcess(os.getpid())
    probe.compositor = pin
    try:
        yield probe, receiver, pad
    finally:
        pin.close()


def fixture_motion() -> evidence.MotionEvent:
    """Publish only the fixture's independently requested pointer movement."""
    return {"kind": "motion", "x": 800, "y": 300, "at_us": 13, "server_time_ms": 40}


def set_compositor_motion(
    receiver: TranscriptReceiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Supply the independent display observation in root/X11 failure controls."""

    def prepare(**_options: object) -> tuple[int, int]:
        receiver.pending.append(fixture_motion())
        return 800, 300

    monkeypatch.setattr(native_pointer, "prepare_labwc_pointer", prepare)


def read_wayland_requests(peer: socket.socket, size: int) -> bytes:
    """Decode the finite private fixture protocol requests in wire order."""
    data = bytearray()
    while len(data) < size:
        chunk = peer.recv(size - len(data))
        assert chunk, "Wayland client closed before sending the expected request"
        data.extend(chunk)
    return bytes(data)


def serve_pointer_preparation(
    listener: socket.socket, receiver: TranscriptReceiver, outcome: str
) -> None:
    """Serve only the private pointer-preparation fixture transaction."""
    connection = listener.accept()[0]
    with connection:
        connection.settimeout(0.5)
        if outcome == "wrong-peer":
            assert connection.recv(1) == b""
            return
        assert read_wayland_requests(connection, 24) == struct.pack(
            "=6I", 1, 0xC0001, 2, 1, 0xC0000, 3
        )
        done = struct.pack("=3I", 3, 0xC0000, 20)
        if outcome == "manager-missing":
            connection.sendall(done)
            assert connection.recv(1) == b""
            return
        interface = b"zwlr_virtual_pointer_manager_v1\x00"
        connection.sendall(
            struct.pack("=4I", 2, 0x340000, 31, len(interface))
            + interface
            + struct.pack("=I", 2)
            + done
        )
        connection.sendall(struct.pack("=3I", 1, 0xC0001, 3))  # delete_id
        packets = read_wayland_requests(connection, 144)
        assert packets[:72] == (
            struct.pack("=4I", 2, 0x380000, 31, len(interface))
            + interface
            + struct.pack("=6I", 1, 4, 4, 0x100000, 0, 5)
        )
        # Read the requests in wire order; there must be no button or scroll opcode.
        first = struct.unpack_from("=9I", packets, 72)
        second = struct.unpack_from("=9I", packets, 108)
        assert first[:2] == second[:2] == (5, 0x1C0001)
        assert first[3:] == (400, 300, 1200, 600, 5, 0x80004)
        assert second[3:] == (800, 300, 1200, 600, 5, 0x80004)
        tail = read_wayland_requests(connection, 28)
        assert tail == struct.pack("=7I", 5, 0x80008, 4, 0x80001, 1, 0xC0000, 6)
        if outcome == "motion-missing":
            receiver.pending.append({**fixture_motion(), "x": 400})
        else:
            receiver.pending.append(fixture_motion())
        if outcome == "unexpected-button":
            receiver.pending.append(
                {
                    "kind": "button",
                    "button": 1,
                    "action": "press",
                    "at_us": 14,
                    "server_time_ms": 41,
                }
            )
        if outcome != "sync-missing":
            connection.sendall(struct.pack("=3I", 6, 0xC0000, 21))
        assert connection.recv(1) == b""


def require_ready_pointer_case(row: evidence.CaseRow, pad: TranscriptPad) -> None:
    """Require the selected fixture case and its actual readiness observation."""
    assert pad.frames == [
        [(1, 316, 1), (1, 304, 1)],
        [(1, 304, 0), (1, 316, 0)],
    ]
    trace = evidence.object_record(row.get("pointer_observation"))
    assert evidence.object_record(trace["preparation"])["motion"] == fixture_motion()
    target = evidence.object_record(trace["x11_after_motion"])
    assert target["status"] == "owned-receiver"
    assert evidence.buttons(row["events"]) == [[1, "press"], [1, "release"]]
    assert not evidence.keys(row["events"])
