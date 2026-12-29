"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    native_pointer,
    pointer,
    polling,
    preparation,
    x11_receiver,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)
from tests.integration.local.runtime.diagnostics.input.receiver.fixtures import (
    TranscriptPad,
    TranscriptReceiver,
    configure_chord,
)


def test_chord_requires_order_duration_pointer_reset_and_complete_release(
    receiver_probe: tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad],
) -> None:
    """Accept a complete transcript and retain independent ordered input frames."""
    probe, _, pad = receiver_probe
    configure_chord(pad)
    row = probe.case(
        "fixture-chord",
        {"held_ms_minimum": 230},
        lambda value: probe.held_chord(value, ["Control_L", "F12"], pointer=True),
    )
    assert row is not None
    assert row["status"] == "passed"
    assert "held_duration_ms" in row
    assert "held_keys_during_hold" in row
    assert row["held_duration_ms"] == 250
    assert row["held_keys_during_hold"] == ["Control_L", "F12"]
    assert pad.frames == [
        [(1, 316, 1), (1, 315, 1)],
        [(1, 315, 0), (1, 316, 0)],
    ]


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("wrong-order", "unexpected chord press sequence"),
        ("missing-held", "X11 held key state differs"),
        ("leaked-button", "shortcut key leaked"),
        ("stuck-key", "X11 key remained held"),
        ("short-hold", "held action duration was shortened"),
        ("missing-reset", "pointer reset did not precede chord"),
        ("missing-release", "timeout waiting for receiver chord release"),
    ],
)
def test_incomplete_chord_fails_and_still_releases_owned_controls(
    receiver_probe: tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad],
    fault: str,
    message: str,
) -> None:
    """Reject plausible incomplete display evidence without leaving input held."""
    probe, _, pad = receiver_probe
    configure_chord(pad)
    if fault == "wrong-order":
        pad.presses[1], pad.presses[2] = pad.presses[2], pad.presses[1]
    elif fault == "missing-held":
        pad.held = ["Control_L"]
    elif fault == "leaked-button":
        pad.releases.append(
            {
                "at_us": 250000,
                "server_time_ms": 155,
                "kind": "button",
                "button": 1,
                "action": "press",
            }
        )
    elif fault == "stuck-key":
        pad.after_release = ["F12"]
    elif fault == "short-hold":
        pad.releases[0]["server_time_ms"] = 0
    elif fault == "missing-reset":
        pad.presses.pop(0)
    else:
        pad.releases.clear()
    row = probe.case(
        "fixture-chord",
        {},
        lambda value: probe.held_chord(value, ["Control_L", "F12"], pointer=True),
    )
    assert row is not None
    assert row["status"] == "failed"
    assert "error" in row
    assert message in row["error"]
    assert pad.frames[-1] == [(1, 315, 0), (1, 316, 0)]


@pytest.mark.parametrize("fault", ["none", "key-leak", "short-hold"])
def test_pointer_scenario_requires_one_click_without_key_leakage(
    receiver_probe: tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad],
    fault: str,
) -> None:
    """Keep pointer consumer evidence distinct from the shortcut controller key."""
    probe, _, pad = receiver_probe
    pad.presses = [
        {
            "at_us": 0,
            "kind": "button",
            "button": 1,
            "action": "press",
            "server_time_ms": 1000,
        },
    ]
    pad.releases = [
        {
            "at_us": 250000,
            "kind": "button",
            "button": 1,
            "action": "release",
            "server_time_ms": 1250,
        },
    ]
    if fault == "key-leak":
        pad.releases.append(
            {
                "at_us": 250000,
                "server_time_ms": 1250,
                "kind": "key",
                "key": "F12",
                "action": "press",
            }
        )
    elif fault == "short-hold":
        pad.releases[0]["server_time_ms"] = 1100
    row = probe.case("fixture-pointer", {}, probe.pointer_button)
    assert row is not None
    assert row["status"] == ("passed" if fault == "none" else "failed")
    assert pad.frames == [
        [(1, 316, 1), (1, 304, 1)],
        [(1, 304, 0), (1, 316, 0)],
    ]


def test_lost_focus_and_unselected_case_do_not_inject(
    receiver_probe: tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad],
) -> None:
    """Refuse input before a scenario when its consumer no longer owns focus."""
    probe, receiver, pad = receiver_probe
    probe.selected_case = "chosen"
    assert probe.case("other", {}, probe.pointer_button) is None
    assert probe.cases == []
    receiver.has_focus = False
    row = probe.case("chosen", {}, probe.pointer_button)
    assert row is not None
    assert row["status"] == "failed"
    assert "error" in row
    assert row["error"] == "receiver lost focus"
    assert pad.frames == []


def test_lease_revocation_during_hold_releases_input_and_propagates(
    receiver_probe: tuple[probe_owner.Probe, TranscriptReceiver, TranscriptPad],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cancellation cannot become a passing row or block the release frame."""
    probe, _, pad = receiver_probe
    configure_chord(pad)

    def permission() -> None:
        if pad.frames and len(pad.frames) == 1:
            message = "fixture lease revoked"
            raise InterruptedError(message)

    monkeypatch.setattr(probe_owner, "input_permitted", permission)
    monkeypatch.setattr(x11_receiver, "input_permitted", permission)
    monkeypatch.setattr(polling, "input_permitted", permission)
    monkeypatch.setattr(preparation, "input_permitted", permission)
    monkeypatch.setattr(native_pointer, "input_permitted", permission)
    monkeypatch.setattr(pointer, "input_permitted", permission)
    with pytest.raises(InterruptedError, match="lease revoked"):
        probe.case(
            "cancelled", {}, lambda row: probe.held_chord(row, ["Control_L", "F12"])
        )
    assert probe.cases[0]["status"] == "failed"
    assert pad.frames[-1] == [(1, 315, 0), (1, 316, 0)]
