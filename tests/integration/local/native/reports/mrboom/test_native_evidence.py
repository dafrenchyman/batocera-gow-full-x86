"""Fail-closed native MrBoom input, timing and display admission."""

import copy
import os

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.matrix_contracts import MRBOOM_CAPTURES
from batocera_gow.host.native.reports.qualification_identity import case_identity
from batocera_gow.host.native.validation.mrboom_evidence import validate_mrboom_evidence
from batocera_gow.host.native.validation.stock_completion import (
    validate_native_final_route,
)
from tests.integration.local.native.reports.mrboom.observation_fixtures import (
    V44,
    observe_x11_backend,
)

from .model_fixtures import STOCK_CONTENT, mrboom_probe, mutable_receipt


@pytest.mark.parametrize(
    "failure",
    [
        "skipped-hook",
        "nonexecutable-hook",
        "refused-request",
        "missing-receipt",
        "observer-after-ready",
        "stale-pass",
        "forced-cleanup",
        "late-exit",
        "launcher-pending",
        "window-retained",
        "context-retained",
        "device-replaced",
        "admission-changed",
        "private-content",
        "private-media-identity",
        "self-reviewed",
        "missing-menu",
        "wrong-emulator-pin",
        "wrong-launcher-pin",
        "notification-missing",
        "notification-wrong-node",
        "request-late",
    ],
)
def test_mrboom_later_failures_cannot_reuse_initial_readiness(failure: str) -> None:  # noqa: C901, PLR0912, PLR0915 - independently mutate every required later observation.
    """Every required later observation vetoes an otherwise ready/passing report."""
    probe, receipt = mrboom_probe()
    transition = record(probe["transition"])
    interaction = record(transition["interaction"])
    probe["transition"], transition["interaction"] = transition, interaction
    if failure == "skipped-hook":
        receipt["stock_dispatched"] = False
    elif failure == "nonexecutable-hook":
        receipt["effective_executable"] = False
    elif failure == "refused-request":
        receipt["request_accepted"] = False
    elif failure == "missing-receipt":
        receipt = {}
    elif failure == "observer-after-ready":
        interaction["observer_error"] = "later toplevel query failed"
    elif failure == "stale-pass":
        interaction["passed"] = False
    elif failure == "forced-cleanup":
        transition["forced_teardown"] = True
    elif failure == "late-exit":
        interaction["exit_seconds"] = 10.001
    elif failure == "launcher-pending":
        transition["launcher_code"] = None
    elif failure == "window-retained":
        interaction["window_absent"] = False
    elif failure == "context-retained":
        interaction["default_context_reset"] = False
    elif failure == "device-replaced":
        receipt["device_after"] = {"devt": os.makedev(13, 78)}
    elif failure == "admission-changed":
        receipt["admission_after"] = [{"fd": 18}]
    elif failure == "private-content":
        media = record(probe["media"])
        media["origin"] = "mounted-library"
        probe["media"] = media
    elif failure == "private-media-identity":
        media = record(probe["media"])
        media["identity"] = "mrboom/private-title.libretro"
        probe["media"] = media
    elif failure == "self-reviewed":
        interaction["visual_acceptance"] = "accepted"
    elif failure == "missing-menu":
        interaction["menu_open"] = {"delivered": True, "captures": []}
    elif failure == "wrong-emulator-pin":
        receipt["emulator"] = {"pid": 91, "start": 932}
    elif failure == "wrong-launcher-pin":
        receipt["launcher"] = {"pid": 90, "start": 933}
    elif failure == "notification-missing":
        receipt["notification_observed"] = {}
    elif failure == "notification-wrong-node":
        receipt["notification_observed"] = {
            "action": "change",
            "node": "/dev/input/event78",
            "monotonic_ns": 4123,
        }
    elif failure == "request-late":
        receipt["request_seconds"] = 4.001
    # Receipt equality alone must not turn a bad root outcome into success.
    interaction["hook_receipt"] = copy.deepcopy(receipt)
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
        )


def test_stock_command_context_survives_independent_mrboom_reduction() -> None:
    """Stock defaults mix command strings with final-keyboard key mappings."""
    probe, receipt = mrboom_probe()
    context = [
        "emulationstation",
        {"menu": 57, "bezels": [54, 131], "screenshot": "batocera-screenshot"},
    ]
    receipt["baseline_context"] = context
    receipt["reset_context"] = copy.deepcopy(context)
    interaction = record(record(probe["transition"])["interaction"])
    interaction["hook_receipt"] = copy.deepcopy(receipt)
    transition = record(probe["transition"])
    transition["interaction"] = interaction
    probe["transition"] = transition
    assert (
        len(
            validate_mrboom_evidence(
                probe=probe,
                receipt=receipt,
                stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
                geometry=(1, 1),
            )
        )
        == 4
    )


def test_identical_rasters_are_not_human_menu_acceptance() -> None:
    """Machine transitions never supply independent human content judgments."""
    probe, receipt = mrboom_probe()
    captures = validate_mrboom_evidence(
        probe,
        receipt,
        stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
        geometry=(1, 1),
    )
    assert len(captures) == 4
    assert [item["path"] for item in captures] == list(MRBOOM_CAPTURES)
    assert (
        record(record(probe["transition"])["interaction"])["visual_acceptance"]
        == "unreviewed"
    )
    validate_native_final_route(record(probe["native_device_consumption"]))


@pytest.mark.parametrize("damage", ["wrong-device", "foreign-fd", "empty", "duplicate"])
def test_wayland_keyboard_requires_real_same_final_labwc_admission(damage: str) -> None:
    """A pad open or a claimed route cannot replace final keyboard FD evidence."""
    probe, _ = mrboom_probe()
    consumption = record(probe["native_device_consumption"])
    route = record(consumption["final_route"])
    consumption["final_route"] = route
    if damage == "wrong-device":
        consumption["final_device"] = [13, 78]
    elif damage == "foreign-fd":
        route["admission"] = [{"fd": 17, "node_identity": [4, 51, os.makedev(13, 78)]}]
    elif damage == "empty":
        route["admission"] = []
    else:
        route["admission"] = sequence(route["admission"]) * 2
    with pytest.raises(NativeError):
        validate_native_final_route(consumption)


@pytest.mark.parametrize(
    "failure",
    [
        "old-mode",
        "wrong-geometry",
        "missing-config",
        "disagrees",
        "problems",
        "config-refresh",
        "wrong-display",
    ],
)
def test_mrboom_requires_fresh_producer_and_actual_selected_timing(
    failure: str,
) -> None:
    """Readiness or requested environment cannot stand in for actual output timing."""
    probe, receipt = mrboom_probe()
    timing = record(probe["session_timing"])
    producer = record(timing["producer"])
    inspection = record(timing["inspection"])
    probe["session_timing"], timing["producer"], timing["inspection"] = (
        timing,
        producer,
        inspection,
    )
    if failure == "old-mode":
        producer["refresh"] = 50
    elif failure == "wrong-geometry":
        producer["width"] = 1280
    elif failure == "missing-config":
        inspection["generated_config_selected"] = False
    elif failure == "disagrees":
        inspection["agrees"] = False
    elif failure == "problems":
        inspection["problems"] = ["later appendconfig could not be read"]
    elif failure == "config-refresh":
        inspection["configured_refresh"] = "59.94"
    else:
        consumption = record(probe["native_device_consumption"])
        consumption["display_protocol"] = "x11"
        probe["native_device_consumption"] = consumption
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
            refresh=60,
            display="wayland",
        )


def test_actual_stock_x11_route_has_separate_reusable_identity() -> None:
    """A stock Xwayland observation cannot qualify native Wayland, or vice versa."""
    probe, receipt = mrboom_probe()
    wayland = case_identity(
        name="mrboom-mrboom",
        probe=probe,
        image="sha256:" + "d" * 64,
        selection=V44,
        build_id="f" * 32,
    )
    observe_x11_backend(probe)
    assert (
        len(
            validate_mrboom_evidence(
                probe,
                receipt,
                stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
                geometry=(1, 1),
                display="x11",
            )
        )
        == 4
    )
    x11 = case_identity(
        name="mrboom-mrboom",
        probe=probe,
        image="sha256:" + "d" * 64,
        selection=V44,
        build_id="f" * 32,
    )
    assert x11.variant != wayland.variant


@pytest.mark.parametrize(
    "failure",
    [
        "missing",
        "shortcut-api",
        "duplicate",
        "not-neutral",
        "different-device",
        "missing-modifier",
    ],
)
def test_ordinary_forwarding_cannot_be_replaced_by_shortcut_api_claims(
    failure: str,
) -> None:
    """Observed pad-produced final edges, not key-command submission, gate the case."""
    probe, receipt = mrboom_probe()
    menus = [record(value) for value in sequence(probe["menu_chords"])]
    probe["menu_chords"] = menus
    if failure == "missing":
        probe["menu_chords"] = menus[:1]
    elif failure == "shortcut-api":
        menus[0]["shortcut_api_used"] = True
    elif failure == "duplicate":
        menus[0]["events"] = [
            [1, 42, 1],
            [1, 59, 1],
            [1, 59, 1],
            [1, 42, 0],
            [1, 59, 0],
        ]
    elif failure == "not-neutral":
        menus[0]["neutral"] = False
    elif failure == "missing-modifier":
        menus[0]["expected_keys"] = [59]
        menus[0]["events"] = [[1, 59, 1], [1, 59, 0]]
        menus[0]["context"] = ["retroarch", {"menu": [59], "exit": [42, 1]}]
    else:
        menus[0]["device"] = {"devt": os.makedev(13, 78)}
    with pytest.raises(NativeError, match="ordinary"):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
        )


def test_default_context_name_with_changed_numeric_map_cannot_pass() -> None:
    """A name-only reset cannot conceal changed stock action codes."""
    probe, receipt = mrboom_probe()
    receipt["reset_context"] = [
        "emulationstation",
        {"menu": [42, 60], "exit": [56, 62]},
    ]
    transition = record(probe["transition"])
    interaction = record(transition["interaction"])
    interaction["hook_receipt"] = copy.deepcopy(receipt)
    transition["interaction"] = interaction
    probe["transition"] = transition
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
        )


@pytest.mark.parametrize(
    "damage",
    [
        "missing-surface",
        "sdl-only",
        "missing-window",
        "wrong-process",
        "missing-listener",
        "empty-title",
        "invalid-window",
    ],
)
def test_requested_backend_or_gl_driver_cannot_replace_actual_window_evidence(
    damage: str,
) -> None:
    """An otherwise passed interaction still needs its observed consumer backend."""
    probe, receipt = mrboom_probe()
    selected = "wayland"
    if damage not in ("missing-surface", "sdl-only"):
        observe_x11_backend(probe)
        selected = "x11"
    transition = record(probe["transition"])
    display = record(transition["stock_launch_display"])
    if damage == "missing-surface":
        display.pop("active_toplevel")
    elif damage == "sdl-only":
        display["observed_gl_context"] = "gl_sdl"
    elif damage == "missing-window":
        display.pop("window")
    elif damage == "wrong-process":
        window = record(display["window"])
        window["pid"] = 99
        display["window"] = window
    elif damage == "empty-title":
        display["title"] = ""
    elif damage == "invalid-window":
        window = record(display["window"])
        window["window"] = 0
        display["window"] = window
    else:
        window = record(display["window"])
        window.pop("listener")
        display["window"] = window
    transition["stock_launch_display"] = display
    probe["transition"] = transition
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe,
            receipt,
            stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
            geometry=(1, 1),
            display=selected,
        )


def test_native_mrboom_does_not_fall_back_to_legacy_top_level_protocol() -> None:
    """A native report still needs the native consumption protocol observation."""
    probe, receipt = mrboom_probe()
    probe["display_protocol"] = "wayland"
    mutable_receipt(probe["native_device_consumption"]).pop("display_protocol")
    with pytest.raises(NativeError):
        validate_mrboom_evidence(
            probe=probe,
            receipt=receipt,
            stock_inventory={STOCK_CONTENT: {}},
            geometry=(1, 1),
            selection=V44,
        )
