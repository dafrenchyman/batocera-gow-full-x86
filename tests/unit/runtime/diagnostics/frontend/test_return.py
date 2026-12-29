"""Preserve native frontend return contracts."""

import json

import pytest

from batocera_gow.runtime.diagnostics.frontend import native_observation
from tests.unit.runtime.diagnostics.frontend.lifecycle_fixtures import FrontendLifecycle


@pytest.mark.parametrize(
    ("fault", "error", "captures", "consumers"),
    [
        ("none", None, 4, 2),
        ("return-focus-delayed", None, 4, 2),
        ("return-focus-revoke", "InterruptedError", 3, 2),
        ("second-client", "FileNotFoundError", 2, 1),
        (
            "before-exit",
            "Expected exactly one live owned native frontend executable",
            3,
            2,
        ),
        (
            "before-reparent",
            (
                "Native frontend is outside the owned compositor ancestry",
                "Native frontend identity differs from original candidate",
            ),
            3,
            2,
        ),
        ("before-flag", "Native frontend/input identity changed during capture", 3, 2),
        (
            "before-status",
            "Native frontend/input identity changed during capture",
            3,
            2,
        ),
        ("before-revoke", "InterruptedError", 3, 2),
        ("before-focus", "Native frontend return activation deadline expired", 3, 2),
        ("during-exit", "Native frontend/input identity changed during capture", 3, 2),
        (
            "during-reparent",
            (
                "Native frontend is outside the owned compositor ancestry",
                "Native frontend/input identity changed during capture",
            ),
            3,
            2,
        ),
        ("during-flag", "Native frontend/input identity changed during capture", 3, 2),
        (
            "during-status",
            "Native frontend/input identity changed during capture",
            3,
            2,
        ),
        ("during-revoke", "InterruptedError", 3, 2),
        ("during-focus", "Native frontend/input identity changed during capture", 3, 2),
        ("late-capture", "CalledProcessError", 3, 2),
        ("late-png", "Native screenshot has incorrect PNG geometry", 3, 2),
    ],
)
def test_observer_returns_to_original_candidate_only_after_both_menu_groups_close(
    frontend_lifecycle: FrontendLifecycle,
    fault: str,
    error: str | tuple[str, ...] | None,
    captures: int,
    consumers: int,
) -> None:
    """Retain earlier receipts when actual frontend or capture boundaries fail."""
    lifecycle = frontend_lifecycle
    lifecycle.fault = fault
    assert native_observation.observe_frontend(lifecycle.directory, timeout=10) == (
        0 if error is None else 1
    )
    report = json.loads((lifecycle.directory / "frontend-probe.json").read_text())
    assert report["status"] == ("passed" if error is None else "failed")
    expected_errors = (error,) if isinstance(error, str) else error
    if expected_errors is None:
        assert report["errors"] == []
    else:
        assert len(report["errors"]) == 1
        assert report["errors"][0] in expected_errors
    assert report["frontend"]["pid"] == lifecycle.app_pid
    assert report["frontend"]["capability_free"] is True
    assert report["frontend"]["initialization_candidate"] is True
    assert report["frontend"]["visual_review"] == "pending"
    assert "completed_initialization" not in report["frontend"]
    assert [receipt["path"] for receipt in report["captures"]] == [
        "frontend-ready.png",
        "retroarch-wayland.png",
        "retroarch-x11.png",
        "frontend-returned.png",
    ][:captures]
    assert [consumer["name"] for consumer in report["consumers"]] == [
        "retroarch-wayland",
        "retroarch-x11",
    ][:consumers]
    for child, consumer in zip(lifecycle.children, report["consumers"], strict=True):
        assert consumer["process"]["pid"] == child.pid
        assert consumer["cleanup"]["owned_group_terminated"] is True
        assert consumer["cleanup"]["returncode"] == child.returncode
    for receipt in report["captures"]:
        assert (lifecycle.directory / receipt["path"]).read_bytes() == (
            lifecycle.pixels.getvalue()
        )
    if error is None:
        assert report["returned_frontend"] == report["frontend"]
        assert lifecycle.captures == [
            "frontend-ready.png",
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
        ]
        if fault == "return-focus-delayed":
            assert lifecycle.return_focus_checks >= 3
    else:
        assert "returned_frontend" not in report
        if fault.startswith("before-"):
            assert lifecycle.captures == [
                "frontend-ready.png",
                "retroarch-wayland.png",
                "retroarch-x11.png",
            ]
    if consumers == 2:
        lifecycle.assert_menus_closed()
