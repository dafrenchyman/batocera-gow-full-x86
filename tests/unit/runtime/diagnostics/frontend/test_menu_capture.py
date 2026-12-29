"""Preserve native frontend menu capture contracts."""

import json
import stat
import time
from itertools import chain, repeat
from types import SimpleNamespace

import pytest

from batocera_gow.runtime.diagnostics.frontend import (
    keyboard_challenge,
    keyboard_client,
    native_capture,
    native_observation,
)
from batocera_gow.runtime.diagnostics.frontend import menu as frontend_menu
from tests.unit.runtime.diagnostics.frontend.display_fixtures import (
    stage_frontend_resolution,
)
from tests.unit.runtime.diagnostics.frontend.lifecycle_fixtures import (
    FrontendLifecycle,
    menu_frame,
)


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        ("none", None),
        ("persistent-flat", "Stock Wayland menu entry pane stayed flat until deadline"),
        ("menu-revoke", "InterruptedError"),
        ("menu-status", "Native consumer identity/display changed during capture"),
        ("menu-focus", "Native consumer identity/display changed during capture"),
    ],
)
def test_wayland_menu_capture_refuses_flat_pane_without_waiving_visual_review(
    frontend_lifecycle: FrontendLifecycle,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    error: str | None,
) -> None:
    """Observe original PNG bytes, lease and focus through the public producer."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = fault
    directory = lifecycle.directory
    incomplete = menu_frame(populated=False)
    populated = lifecycle.pixels.getvalue()
    lifecycle.x11_frame = incomplete
    lifecycle.wayland_frames = iter((incomplete, populated))
    if fault == "persistent-flat":
        # Distinct blank frames must not be mistaken for populated entries.
        later = menu_frame(populated=False, background="#252728")
        lifecycle.wayland_frames = chain((incomplete,), repeat(later))
        offset = 0.0

        def sleep(delay: float) -> None:
            nonlocal offset
            if lifecycle.wayland_attempts:
                offset += 2
            else:
                time.sleep(delay)

        monkeypatch.setattr(
            native_observation,
            "time",
            SimpleNamespace(monotonic=lambda: time.monotonic() + offset, sleep=sleep),
        )
        monkeypatch.setattr(
            native_capture,
            "time",
            SimpleNamespace(monotonic=lambda: time.monotonic() + offset, sleep=sleep),
        )
        monkeypatch.setattr(
            frontend_menu,
            "time",
            SimpleNamespace(monotonic=lambda: time.monotonic() + offset, sleep=sleep),
        )
        monkeypatch.setattr(
            keyboard_challenge,
            "time",
            SimpleNamespace(monotonic=lambda: time.monotonic() + offset, sleep=sleep),
        )
        monkeypatch.setattr(
            keyboard_client,
            "time",
            SimpleNamespace(monotonic=lambda: time.monotonic() + offset, sleep=sleep),
        )

    stage_frontend_resolution(lifecycle, monkeypatch)
    monkeypatch.setenv("GOW_INTEGRATION_CASE", "frontend/display")
    assert native_observation.observe_frontend(directory, timeout=5) == (
        0 if error is None else 1
    )
    report = json.loads((directory / "frontend-probe.json").read_text())
    assert report["errors"] == ([] if error is None else [error])
    if error is None:
        assert (directory / "retroarch-wayland.png").read_bytes() == populated
        assert (directory / "retroarch-x11.png").read_bytes() == incomplete
        assert not (directory / "frontend-failure.png").exists()
        assert [receipt["path"] for receipt in report["captures"]] == [
            "frontend-ready.png",
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
        ]
        assert report["captures"][1]["visual_review"] == "pending"
        lifecycle.assert_menus_closed()
    else:
        assert report["status"] == "failed"
        assert [receipt["path"] for receipt in report["captures"]] == [
            "frontend-ready.png",
        ]
        assert report["consumers"] == []
        assert not (directory / "retroarch-wayland.png").exists()
        assert not (directory / "retroarch-x11.png").exists()
        failure_capture = directory / "frontend-failure.png"
        assert failure_capture.read_bytes() == incomplete
        assert stat.S_IMODE(failure_capture.stat().st_mode) == 0o600
        assert len(lifecycle.children) == 1
        lifecycle.assert_started_menus_closed()
        menu_log = (directory / "retroarch-wayland.log").read_text()
        assert "[GL] Vendor: NVIDIA Corporation" in menu_log
