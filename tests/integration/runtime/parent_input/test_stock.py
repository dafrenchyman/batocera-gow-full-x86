"""Opt-in simultaneous installed parent and stock gamepad lifecycle."""

import json
import time

import pytest

from .disconnect import held_source_and_parent_teardown
from .receiver import Receiver, events, object_record


@pytest.mark.runtime
def test_parent_and_stock_gamepad_menu_exit_without_reflection(
    parent_receiver: Receiver,
) -> None:
    """Keep real stock gamepad/Guide actions alive alongside native parent input."""
    receiver = parent_receiver
    checkpoint = object_record(
        json.loads(
            (receiver.root / "stock-checkpoint.json").read_text(encoding="utf-8")
        )
    )
    assert checkpoint["status"] == "waiting"
    receiver.position()
    receiver.send("key 30 1")
    receiver.send("key 30 0")
    state = receiver.observed(lambda value: bool(events(value, 0x301)))
    assert len(events(state, 0x300)) == len(events(state, 0x301)) == 1
    receiver.send("relative 15 10")
    state = receiver.observed(lambda value: value.get("pointer") == [255, 210])
    receiver.quiet(state)
    observed = object_record(
        json.loads(
            (receiver.root / "final-observation.json").read_text(encoding="utf-8")
        )
    )
    assert observed["events"] == [], (
        "native parent input must not be mirrored into the final"
    )
    admission = object_record(
        json.loads(
            (receiver.root / "source-admission.json").read_text(encoding="utf-8")
        )
    )
    assert admission["input_fds"] == []
    assert admission["configured_evdev"] is False
    prefix = len(events(state, 0x400))
    (receiver.root / "final-motion").touch()
    state = receiver.observed(lambda value: len(events(value, 0x400)) > prefix)
    assert len(events(state, 0x400)) == prefix + 1
    pointer = state["pointer"]
    assert isinstance(pointer, list)
    # This path retains native libinput acceleration. Only parent-Wayland input
    # requires an exact unaccelerated delta; do not impose that on real evdev.
    assert pointer[0] > 255
    assert pointer[1] < 210
    receiver.quiet(state)
    final = object_record(
        json.loads(
            (receiver.root / "final-observation.json").read_text(encoding="utf-8")
        )
    )
    assert final["events"] == [[2, 0, 7], [2, 1, -4]]
    (receiver.root / "receiver-complete").touch()
    result_path = receiver.root / "stock-evidence/emulator-probe.json"
    receipt_path = receiver.root / "stock-evidence/stock-game-stop-receipt.json"
    deadline = time.monotonic() + 60
    while (
        not result_path.exists() or not receipt_path.exists()
    ) and time.monotonic() < deadline:
        time.sleep(0.02)
    result = object_record(json.loads(result_path.read_text(encoding="utf-8")))
    assert result["status"] == "passed", result
    assert object_record(result["parent_input_checkpoint"])["status"] == "passed"
    menus = result["menu_chords"]
    assert isinstance(menus, list)
    assert len(menus) == 2
    for raw in menus:
        menu = object_record(raw)
        assert menu["events"] == [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
        assert menu["shortcut_api_used"] is False
        assert menu["neutral"] is True
    transition = object_record(result["transition"])
    assert transition["same_emulator_exited"] is True
    assert transition["launcher_code"] == 0
    assert transition["forced_teardown"] is False
    source = held_source_and_parent_teardown(receiver)
    (receiver.root / "combined-outcome.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "status": "passed",
                "checkpoint": checkpoint,
                "parent_final_events": observed["events"],
                "producer_admission": admission,
                "final_pointer_events": final["events"],
                "stock_result": "stock-evidence/emulator-probe.json",
                "source_withdrawal": source,
                "terminal_parent_disconnect": True,
            }
        ),
        encoding="utf-8",
    )
