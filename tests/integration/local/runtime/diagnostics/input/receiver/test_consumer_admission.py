"""Admit actual consumer credentials, hardware frames and process pins."""

import os
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    consumer_process,
    consumers,
    evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.selection import profile_selection

from .consumer_fixtures import (
    observe_credential_operands,
)


@pytest.mark.parametrize(
    ("profile", "role"),
    [
        ("batocera-v43.1-generic", "foreground"),
        ("batocera-v43.1-generic", "cover"),
        ("batocera-v44-v3", "x11"),
    ],
)
@pytest.mark.parametrize(
    "fault",
    ["none", "bounding-zero", "CapInh", "CapPrm", "CapEff", "CapAmb", "NoNewPrivs"],
)
def test_x11_consumer_privileges_follow_image_selection_not_window_backend(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    profile: str,
    role: str,
    fault: str,
) -> None:
    """Both43 roles admit only a ceiling;44 X11 still requires all capability sets0."""
    initial, _marker = external_consumer
    initial.close()
    operands = {"CapBnd": "00000000a80425fb"}
    if fault == "bounding-zero":
        operands["CapBnd"] = "0000000000000000"
    elif fault != "none":
        operands[fault] = "0" if fault == "NoNewPrivs" else "0000000000000001"
    observe_credential_operands(monkeypatch, operands)
    driver = consumers.ConsumerDiagnostic(
        owner=probe_owner.Probe(),
        mode=initial.mode,
        backend="x11" if profile == "batocera-v43.1-generic" else "wayland",
        selection=profile_selection(profile),
    )
    child = driver.new_consumer(role)
    try:
        if fault == "bounding-zero" or (
            fault == "none" and profile == "batocera-v43.1-generic"
        ):
            state = child.snapshot()
            process = evidence.object_record(state["process"])
            capabilities = evidence.object_record(process["capabilities"])
            assert capabilities["CapBnd"] == operands["CapBnd"]
            assert capabilities["CapInh"] == "0000000000000000"
            assert capabilities["CapPrm"] == "0000000000000000"
            assert capabilities["CapEff"] == "0000000000000000"
            assert capabilities["CapAmb"] == "0000000000000000"
            assert capabilities["NoNewPrivs"] == "1"
            assert process["ancestor"] == os.getpid()
            assert child.pin is not None
            assert process["start"] == child.pin.start
        else:
            with pytest.raises(DiagnosticError, match="ancestry not observed"):
                child.snapshot()
    finally:
        child.close()


@pytest.mark.parametrize(
    "fault",
    [
        "bad-window-geometry",
        "bad-drawable-geometry",
        "bad-producer",
        "gl-error",
        "bad-readback",
        "software",
        "no-frame",
        "boolean-frame",
        "frame-regressed",
    ],
)
def test_consumer_snapshot_requires_fresh_geometry_original_frame_and_hardware(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    fault: str,
) -> None:
    """An installed child cannot qualify ready using stale geometry or bad frames."""
    child, marker = external_consumer
    initial = child.snapshot()
    assert initial["frames_submitted"] == 2
    marker.with_name("fault").write_text(fault, encoding="ascii")
    with pytest.raises(evidence.ProbeError, match="SDL"):
        child.snapshot()
    assert child.latest is not None
    assert child.latest["pid"] == initial["pid"]
    assert child.frames_submitted == 2


@pytest.mark.parametrize("fault", ["rgb-boundary", "alpha-not-255"])
def test_consumer_snapshot_accepts_original_rgb_tolerance_without_alpha_guard(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    fault: str,
) -> None:
    """Keep the original RGB-only predicate rather than invent alpha255 acceptance."""
    child, marker = external_consumer
    marker.with_name("fault").write_text(fault, encoding="ascii")
    state = child.snapshot()
    assert state["status"] == "ready"
    assert state["readback_gl_error"] == 0
    assert state["frames_submitted"] == child.frames_submitted == 2
    if fault == "alpha-not-255":
        assert state["readback_rgba"] == [26, 179, 51, 17]
    else:
        assert state["readback_rgba"] == [29, 176, 54, 255]


@pytest.mark.parametrize("fault", ["wrong-backend", "stale-start"])
def test_consumer_snapshot_refuses_backend_echo_and_reused_process_identity(
    external_consumer: tuple[consumer_process.ConsumerProcess, Path],
    fault: str,
) -> None:
    """Neither requested backend nor a nearby process start qualifies actual SDL."""
    process, marker = external_consumer
    marker.with_name("fault").write_text(fault, encoding="ascii")
    with pytest.raises(evidence.ProbeError, match="SDL snapshot"):
        process.snapshot()
    exit_record = process.close()
    assert exit_record["returncode"] == 0
    assert exit_record["forced_kill"] is False
