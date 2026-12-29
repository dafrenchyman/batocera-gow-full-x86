"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import json
import os
import socket
from pathlib import Path
from queue import Queue
from threading import Thread

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    control,
    evidence,
    native,
)
from batocera_gow.runtime.input.process_pins import OwnedProcess
from tests.integration.local.runtime.diagnostics.input.receiver.fixtures import (
    TranscriptPad,
    TranscriptReceiver,
)

from .pointer_fixtures import (
    require_ready_pointer_case,
    serve_pointer_preparation,
    set_compositor_motion,
    set_x11_target,
)

POINTER_CASE = "stock_context_pointer_button"


@pytest.mark.parametrize(
    ("outcome", "status"),
    [
        ("ready", "owned-receiver-motion"),
        ("motion-missing", "motion-not-observed"),
        ("manager-missing", "unavailable"),
        ("wrong-peer", "unavailable"),
        ("sync-missing", "timeout"),
        ("unexpected-button", "unexpected-preparation-input"),
    ],
)
def test_selected_native_pointer_requires_motion_over_the_private_wayland_connection(
    native_pointer_probe: tuple[native.NativeProbe, TranscriptReceiver, TranscriptPad],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    outcome: str,
    status: str,
) -> None:
    """Only receiver motion, never an acknowledgment alone, precedes stock input."""
    probe, receiver, pad = native_pointer_probe

    def refuse_root_request(_value: object, **_options: object) -> dict[str, object]:
        pytest.fail("pointer preparation must not use the root control socket")

    monkeypatch.setattr(control, "native_request", refuse_root_request)
    monkeypatch.setattr(
        "batocera_gow.runtime.diagnostics.input.receiver.native_pointer.native_request",
        refuse_root_request,
    )
    set_x11_target(probe=probe, receiver=receiver, monkeypatch=monkeypatch, child=51)
    # A successful press/release can come only from the original controller frames.
    pad.presses = [
        {
            "kind": "button",
            "button": 1,
            "action": "press",
            "at_us": 20,
            "server_time_ms": 50,
        }
    ]
    pad.releases = [
        {
            "kind": "button",
            "button": 1,
            "action": "release",
            "at_us": 250020,
            "server_time_ms": 300,
        }
    ]
    tmp_path.chmod(0o700)
    monkeypatch.setenv("GOW_DEBUG", "0")
    monkeypatch.setenv("GOW_CHILD_RUNTIME", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.delenv("WAYLAND_SOCKET", raising=False)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(tmp_path / "wayland-0"))
        listener.listen(1)
        listener.settimeout(0.5)
        failure: Queue[AssertionError | OSError] = Queue()

        def serve() -> None:
            try:
                serve_pointer_preparation(listener, receiver, outcome)
            except (AssertionError, OSError) as error:
                failure.put(error)

        server = Thread(target=serve)
        if outcome == "wrong-peer":
            probe.compositor = OwnedProcess(os.getppid())
        server.start()
        try:
            row = probe.case(POINTER_CASE, {}, probe.pointer_button)
        finally:
            server.join(1)
            if outcome == "wrong-peer" and probe.compositor is not None:
                probe.compositor.close()
        assert not server.is_alive()
        if not failure.empty():
            raise failure.get_nowait()
    assert row is not None
    trace = evidence.object_record(row.get("pointer_observation"))
    assert evidence.object_record(trace.get("preparation"))["status"] == status
    assert row["status"] == ("passed" if outcome == "ready" else "failed")
    if outcome == "ready":
        require_ready_pointer_case(row, pad)
    else:
        assert not pad.frames


@pytest.mark.parametrize("finish_lost", [False, True])
def test_selected_native_pointer_retains_press_failure_and_passive_frames(
    native_pointer_probe: tuple[native.NativeProbe, TranscriptReceiver, TranscriptPad],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    finish_lost: bool,
) -> None:
    """Keep the original click failure and evidence after successful preparation."""
    probe, receiver, raw_pad = native_pointer_probe
    probe.pad = None
    set_compositor_motion(receiver, monkeypatch)
    probe.output = tmp_path / "transport-probe.json"
    set_x11_target(probe=probe, receiver=receiver, monkeypatch=monkeypatch, child=51)
    sent: list[dict[str, object]] = []
    press = {
        "pad": {
            "coverage": "drained",
            "frames": [{"syn_us": 50, "keys": [[316, 1], [304, 1]]}],
        },
        "shortcut": {"coverage": "drained", "frames": []},
        "final": {"coverage": "drained", "frames": []},
    }

    def wire(
        value: dict[str, object], *, timeout: float | None = None
    ) -> dict[str, object]:
        sent.append(dict(value))
        match value["operation"]:
            case "create":
                return {"source": {"node": "/dev/input/event99"}}
            case "edge":
                values = tuple(value[key] for key in ("type", "code", "value"))
                assert all(type(item) is int for item in values)
                raw_pad.write(*(int(str(item)) for item in values))
                if values == (1, 304, 0):
                    return {"pointer_before_release": press, "pointer_armed": {}}
            case "syn":
                raw_pad.syn()
            case "pointer-finish":
                assert timeout == 0.25
                if finish_lost:
                    message = "private unrelated exception text"
                    raise TimeoutError(message)
                return {"status": "collected", "after_action": {"pad": {}}}
        return {}

    monkeypatch.setattr(control, "native_request", wire)
    monkeypatch.setattr(
        "batocera_gow.runtime.diagnostics.input.receiver.native_pointer.native_request",
        wire,
    )
    monkeypatch.setattr(probe, "write_pad_configuration", lambda _name: None)
    probe.new_pad()
    row = probe.case(POINTER_CASE, {}, probe.pointer_button)
    assert row is not None
    assert raw_pad.frames == [
        [(1, 316, 1), (1, 304, 1)],
        [(1, 304, 0), (1, 316, 0)],
    ]
    assert sent[1] == {
        "command": "suite-pad",
        "operation": "edge",
        "type": 1,
        "code": 316,
        "value": 1,
        "observe_pointer": True,
    }
    assert "observe_pointer" not in sent[2]
    assert probe.publish()
    raw = probe.output.read_bytes()
    assert b"private unrelated exception text" not in raw
    assert probe.output.stat().st_mode & 0o077 == 0
    retained = json.loads(raw)["cases"][0]
    assert retained["status"] == "failed"
    assert (
        retained["error"] == "timeout waiting for receiver stock context button press"
    )
    trace = retained["pointer_observation"]
    assert trace["preparation"]["status"] == "owned-receiver-motion"
    assert trace["x11_after_motion"]["status"] == "owned-receiver"
    assert trace["before_release"] == press
    assert trace["status"] == ("finish-unavailable" if finish_lost else "collected")
    assert ("after_action" in trace) is not finish_lost


@pytest.mark.parametrize(
    ("child", "status"),
    [(52, "other-x11-window"), (0, "root-or-other-screen"), (None, "timeout")],
)
def test_selected_native_pointer_refuses_unknown_or_foreign_target_before_guide(
    native_pointer_probe: tuple[native.NativeProbe, TranscriptReceiver, TranscriptPad],
    monkeypatch: pytest.MonkeyPatch,
    child: int | None,
    status: str,
) -> None:
    """Keyboard focus never substitutes for a positively owned pointer target."""
    probe, receiver, pad = native_pointer_probe
    set_compositor_motion(receiver, monkeypatch)
    set_x11_target(probe=probe, receiver=receiver, monkeypatch=monkeypatch, child=child)
    row = probe.case(POINTER_CASE, {}, probe.pointer_button)
    assert row is not None
    assert row["status"] == "failed"
    assert (
        row.get("error") == "X11 pointer target was not proven to be the owned receiver"
    )
    trace = evidence.object_record(row.get("pointer_observation"))
    assert evidence.object_record(trace["x11_after_motion"])["status"] == status
    assert trace["status"] == "not-armed"
    assert pad.frames == []
