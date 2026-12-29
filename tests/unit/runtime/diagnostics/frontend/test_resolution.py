"""Preserve native frontend resolution contracts."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.reports.review_judgments import validate_case_judgments
from batocera_gow.runtime.diagnostics.frontend import native_observation
from batocera_gow.runtime.display.producer import ProducerMode, load_producer_mode
from batocera_gow.runtime.input.processes import process_identity
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import profile_selection
from tests.unit.runtime.diagnostics.frontend.display_fixtures import (
    stage_frontend_resolution,
)
from tests.unit.runtime.diagnostics.frontend.lifecycle_fixtures import FrontendLifecycle


@pytest.mark.parametrize("frame", ["menu", "returned-only"])
def test_display_observer_reviews_the_post_resolution_pre_consumer_frame(
    frontend_lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch, frame: str
) -> None:
    """Review the first retained frame, never a later successful return."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = frame
    loading = stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/display")
    monkeypatch.delenv("GOW_NATIVE_KEYBOARD", raising=False)
    directory = lifecycle.directory
    original = process_identity(lifecycle.app_pid)
    assert native_observation.observe_frontend(directory, timeout=5) == 0
    report = json.loads((directory / "frontend-probe.json").read_bytes())
    assert report["frontend"]["pid"] == lifecycle.app_pid
    assert report["frontend"]["start"] == original[1]
    assert report["frontend"] == report["returned_frontend"]
    assert [receipt["path"] for receipt in report["captures"]] == [
        "frontend-ready.png",
        "retroarch-wayland.png",
        "retroarch-x11.png",
        "frontend-returned.png",
    ]
    assert report["captures"][0]["visual_review"] == "pending"
    menu = lifecycle.pixels.getvalue()
    assert (directory / "frontend-returned.png").read_bytes() == menu
    ready = (directory / "frontend-ready.png").read_bytes()
    assert ready == (menu if frame == "menu" else loading)

    definition = get_case("frontend/display")
    selection = profile_selection("batocera-v44-v3")
    captures = {
        item.name
        for item in definition.evidence(selection)
        if item.name.endswith(".png")
    }
    menu_decision = {
        "accepted": True,
        "content": "frontend menu",
        "description": "Populated menu fixture frame.",
    }
    judgments = dict.fromkeys(
        ("frontend-returned.png", "retroarch-wayland.png", "retroarch-x11.png"),
        menu_decision,
    )
    if frame == "menu":
        validate_case_judgments(
            definition=definition,
            selection=selection,
            judgments={**judgments, "frontend-ready.png": menu_decision},
            captures=captures,
        )
    else:
        with pytest.raises(NativeError, match="expected-content"):
            validate_case_judgments(
                definition=definition,
                selection=selection,
                judgments={
                    **judgments,
                    "frontend-ready.png": {
                        "accepted": True,
                        "content": "Loading theme",
                        "description": "Red loading fixture frame.",
                    },
                },
                captures=captures,
            )
        with pytest.raises(NativeError, match="Every required capture"):
            validate_case_judgments(
                definition=definition,
                selection=selection,
                judgments={"frontend-returned.png": menu_decision},
                captures=captures,
            )


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("prepare-exit", "Expected exactly one live owned native frontend executable"),
        ("prepare-flag", "Native frontend/input identity changed during capture"),
        ("prepare-status", "Native frontend/input identity changed during capture"),
        ("prepare-revoke", "InterruptedError"),
        ("prepare-deadline", "Native frontend capture deadline expired"),
    ],
)
def test_observer_cannot_capture_ready_after_losing_the_initial_candidate(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    error: str,
) -> None:
    """Refuse identity, lease or deadline loss before capture or input."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = fault
    stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/full")
    monkeypatch.setenv("GOW_NATIVE_KEYBOARD", "key-menu-once")
    directory = lifecycle.directory
    assert native_observation.observe_frontend(directory, timeout=5) == 1
    report = json.loads((directory / "frontend-probe.json").read_bytes())
    assert report["frontend"]["pid"] == lifecycle.app_pid
    assert report["errors"] == [error]
    assert report["captures"] == []
    assert "keyboard_source" not in report
    assert not (directory / "frontend-ready.png").exists()
    assert not lifecycle.children


def test_integration_frontend_refuses_lost_producer_before_mode_operations(
    frontend_lifecycle: FrontendLifecycle, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ready pinned frontend cannot pass after required producer evidence is lost."""

    def load_then_remove(path: Path) -> ProducerMode:
        producer = load_producer_mode(path)
        path.unlink()
        return producer

    monkeypatch.setattr(native_observation, "load_producer_mode", load_then_remove)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/full@720p120")
    directory = frontend_lifecycle.directory
    assert native_observation.observe_frontend(directory, timeout=10) == 1
    report = json.loads((directory / "frontend-probe.json").read_bytes())
    resolution = json.loads((directory / "resolution-contract.json").read_bytes())
    assert report["status"] == "failed"
    assert report["frontend"]["pid"] == frontend_lifecycle.app_pid
    assert resolution["status"] == "failed"
    assert resolution["original_failure"]["class"] == "FileNotFoundError"
    assert resolution["command_observations"] == []
    assert report["captures"] == []
    assert not (directory / "frontend-ready.png").exists()
    assert not frontend_lifecycle.children
