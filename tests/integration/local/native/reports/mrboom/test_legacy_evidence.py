"""Legacy MrBoom forwarding, stock completion and private-review admission."""

import copy
import os
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.projection import selected_probe_evidence
from batocera_gow.host.native.reports.review_admission import consume_native_review
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.mrboom.legacy_fixtures import (
    validate_legacy_mrboom as _validate_legacy_mrboom,
)
from tests.integration.local.native.reports.mrboom.observation_fixtures import V44
from tests.integration.local.native.reports.mrboom.publication_fixtures import (
    published_legacy_mrboom_files,
)

from .model_fixtures import legacy_mrboom_probe, mutable_receipt


@pytest.mark.parametrize("damage", ["none", "release"])
def test_selected43_mrboom_requires_truthful_forwarding_and_post_return_reset(
    damage: str,
) -> None:
    """Selected43 accepts synchronous stock truth, never copied44 proof."""
    probe = legacy_mrboom_probe()
    selection = (
        V44
        if damage == "release"
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    if damage == "none":
        assert len(_validate_legacy_mrboom(probe, selection)) == 4
        completion = mutable_receipt(probe["legacy_stock_completion"])
        probe["legacy_reset_helper"] = copy.deepcopy(completion["helper"])
        retained = selected_probe_evidence(probe)
        assert retained["legacy_stock_completion"] == completion
        assert retained["legacy_default_context"] == probe["legacy_default_context"]
        assert retained["legacy_reset_helper"] == completion["helper"]
    else:
        with pytest.raises(NativeError):
            _validate_legacy_mrboom(probe, selection)


def test_failed43_live_default_observation_survives_private_retention() -> None:
    """Retain incomplete causal operands without exporting arbitrary environment."""
    probe = legacy_mrboom_probe()
    partial = {
        "status": "incomplete",
        "events": [[1, 57, 1]],
        "expected_events": [[1, 57, 1], [1, 57, 0]],
        "helper_returncode": 0,
        "helper_source": {"source_pid": 99, "role": "shortcut"},
        "final_removed": False,
        "started_monotonic": 1.0,
        "last_observed_monotonic": 3.0,
    }
    probe["status"] = "failed"
    probe["legacy_live_default_observation"] = partial
    probe["environment"] = {"PRIVATE_FIXTURE_VALUE": "never-public"}
    retained = selected_probe_evidence(probe)
    assert retained["status"] == "failed"
    assert retained["legacy_live_default_observation"] == partial
    assert "environment" not in retained


@pytest.mark.parametrize(
    "damage", ["hook", "backend", "capture-mechanism", "catalog-release"]
)
def test_selected43_mrboom_refuses_changed_display_and_stock_evidence(
    damage: str,
) -> None:
    """Native44 hooks, display observations and catalogs cannot qualify43."""
    probe = legacy_mrboom_probe()
    transition = mutable_receipt(probe["transition"])
    if damage == "hook":
        mutable_receipt(transition["interaction"])["hook_receipt"] = {
            "status": "passed"
        }
    elif damage == "backend":
        mutable_receipt(transition["stock_launch_display"])["observed_gl_context"] = (
            "wayland"
        )
    elif damage == "capture-mechanism":
        captures = sequence(transition["captures"])
        mutable_receipt(captures[0])["mechanism"] = "stock grim/wlr-screencopy"
    elif damage == "catalog-release":
        mutable_receipt(probe["media"])["catalog_id"] = "44:v3:stock-catalog"
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


@pytest.mark.parametrize(
    "damage",
    ["missing-chord", "duplicate", "held", "final", "reader", "non-input-reader"],
)
def test_selected43_mrboom_refuses_changed_forwarding_evidence(damage: str) -> None:
    """Chords need exact neutral events from the original Linux input device."""
    probe = legacy_mrboom_probe()
    completion = mutable_receipt(probe["legacy_stock_completion"])
    chord = mutable_receipt(mutable_receipt(probe["chord"])["ordinary_forwarding"])
    if damage == "missing-chord":
        probe["menu_chords"] = sequence(probe["menu_chords"])[:1]
    elif damage == "duplicate":
        chord["events"] = sequence(chord["events"]) * 2
    elif damage == "held":
        chord["neutral"] = False
    elif damage == "final":
        chord["device"] = [81, 912, "input78", "/dev/input/event78", os.makedev(13, 78)]
    elif damage == "reader":
        mutable_receipt(chord["event_reader"])["node_identity"] = [4, 51, 0]
    elif damage == "non-input-reader":
        devt = os.makedev(1, 3)
        for value in [chord, *sequence(probe["menu_chords"])]:
            forwarding = mutable_receipt(value)
            sequence_device = sequence(forwarding["device"])
            sequence_device[-1] = devt
            forwarding["device"] = sequence_device
            mutable_receipt(forwarding["event_reader"])["node_identity"] = [4, 50, devt]
        completion["device_before"] = [81, 912, "input77", "/dev/input/event77", devt]
        completion["device_after"] = copy.deepcopy(completion["device_before"])
        mutable_receipt(completion["event_reader"])["node_identity"] = [4, 50, devt]
        mutable_receipt(probe["native_device_consumption"])["final_device"] = [1, 3]
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


@pytest.mark.parametrize(
    "damage",
    [
        "helper",
        "helper-argv",
        "env-python3",
        "defaults",
        "early-check",
        "original-window",
    ],
)
def test_selected43_mrboom_refuses_changed_live_default_check(damage: str) -> None:
    """A real helper must check full defaults after the original window exits."""
    probe = legacy_mrboom_probe()
    completion = mutable_receipt(probe["legacy_stock_completion"])
    if damage == "helper":
        mutable_receipt(completion["helper_source"])["source_pid"] = 98
    elif damage == "helper-argv":
        mutable_receipt(completion["helper"])["observed_argv"] = ["/usr/bin/other"]
    elif damage == "env-python3":
        mutable_receipt(completion["helper"])["observed_argv"] = [
            "python3",
            "/usr/bin/hotkeygen",
            "--send",
            "menu",
        ]
    elif damage == "defaults":
        completion["reset_context"] = {"name": "default", "keys": {"menu": 57}}
    elif damage == "early-check":
        completion["started_monotonic"] = 10.15
    elif damage == "original-window":
        completion["window"] = 88
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


@pytest.mark.parametrize(
    "damage", ["actor", "helper-executable", "helper-parent", "launcher-source"]
)
def test_selected43_mrboom_refuses_changed_completion_actors(damage: str) -> None:
    """Completion pins the original process, helper executable and parent."""
    probe = legacy_mrboom_probe()
    completion = mutable_receipt(probe["legacy_stock_completion"])
    if damage == "actor":
        mutable_receipt(completion["emulator"])["start"] = 932
    elif damage == "helper-executable":
        mutable_receipt(completion["helper"])["executable_inode"] = 0
    elif damage == "helper-parent":
        mutable_receipt(completion["helper"])["parent"] = 88
    elif damage == "launcher-source":
        mutable_receipt(probe["termination_observation"])["launcher_source"] = (
            "/usr/bin/other"
        )
    with pytest.raises(NativeError):
        _validate_legacy_mrboom(
            probe, ImageSelection("43.1", "generic", "xwayland-openbox")
        )


def test_selected43_mrboom_private_review_and_replay_without_native_callback(
    tmp_path: Path,
) -> None:
    """Retained live defaults survive private publication and independent replay."""
    raw, stock, reviewed = published_legacy_mrboom_files(tmp_path)
    consumed = consume_native_review(
        raw, reviewed, stock, read_current=validate_saved_run
    )
    assert consumed["acceptance_complete"] is True
    assert record(consumed["visual_acceptance"])["reviewer"] == "legacy-operator"


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "missing-top",
        "wrong-top",
        "wrong-launch",
        "unauthenticated",
    ],
)
def test_legacy_mrboom_uses_actual_protocol_and_authenticated_window(
    damage: str,
) -> None:
    """Native-only fields cannot replace the actual legacy display proof."""
    probe = legacy_mrboom_probe()
    display = mutable_receipt(
        mutable_receipt(probe["transition"])["stock_launch_display"]
    )
    if damage == "missing-top":
        probe.pop("display_protocol")
    elif damage == "wrong-top":
        probe["display_protocol"] = "wayland"
    elif damage == "wrong-launch":
        display["protocol"] = "wayland"
    elif damage == "unauthenticated":
        mutable_receipt(display["window"])["listener"] = {}
    selection = ImageSelection("43.1", "generic", "xwayland-openbox")
    if damage == "none":
        assert len(_validate_legacy_mrboom(probe, selection)) == 4
    else:
        with pytest.raises(NativeError):
            _validate_legacy_mrboom(probe, selection)
