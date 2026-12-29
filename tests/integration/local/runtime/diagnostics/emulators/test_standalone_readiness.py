"""Test standalone readiness."""

from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .standalone_fixtures import standalone_launch


@pytest.mark.parametrize("case", ["psx-duckstation", "xbox-xemu"])
def test_standalone_launch_evidence_survives_live_child_shutdown(
    tmp_path: Path, case: str
) -> None:
    """Host FD/output transitions are not native rendering or gamepad proof."""
    observed = standalone_launch(tmp_path, case, "shutdown")
    transition = record(observed["transition"])
    display = record(transition["stock_launch_display"])
    assert observed["failure"] is None
    assert display["selected_disc_open"] is True
    assert display["render_window"] is True
    assert display["non_dialog"] is True
    latest_display = record(observed["latest_display"])
    assert latest_display["selected_disc_open"] is False
    assert latest_display["render_window"] is False
    stage = record(observed["stage"])
    assert stage["shutdown_live"] is True
    assert stage["pressed"] is True
    assert stage["released"] is True
    assert record(observed["chord"])["released"] is True
    assert transition["emulator"] == observed["identity"]
    assert transition["same_emulator_exited"] is True
    assert transition["launcher_code"] == 0
    assert observed["child_code"] == 0
    assert observed["forced"] is False
    # This successful host shortcut has no startup exception diagnostic. Its
    # absence cannot become another veto on the required transition evidence.
    assert observed["launch_failure_diagnostic"] is None
    assert (
        (tmp_path / "emulator-before-exit.png")
        .read_bytes()
        .startswith(b"\x89PNG\r\n\x1a\n")
    )


@pytest.mark.parametrize("case", ["psx-duckstation", "xbox-xemu"])
@pytest.mark.parametrize(
    "loss", ["interval-disc", "interval-window", "capture-disc", "capture-window"]
)
def test_standalone_prechord_readiness_loss_never_injects(
    tmp_path: Path, case: str, loss: str
) -> None:
    """Refuse native input when selected-disc or render-window readiness is lost."""
    observed = standalone_launch(tmp_path, case, loss)
    assert observed["transition"] is None
    assert observed["failure"] == "TransitionError"
    assert observed["chord"] is None
    assert observed["child_code"] is None
    assert observed["forced"] is False
    stage = record(observed["stage"])
    assert stage["lost"] is True
    assert stage["pressed"] is False
    readiness = record(observed["latest_readiness"])
    assert record(readiness["emulator"]) == observed["identity"]
    assert readiness["alive"] is True
    assert readiness["launcher_code"] is None
    assert readiness["core_loaded"] is False
    assert readiness["rendered_content"] is False
    assert readiness["transport_ready"] is True
    assert isinstance(readiness["observed_monotonic"], float)
