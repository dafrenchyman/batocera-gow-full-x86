"""Modeled fresh/cold Xenia sessions and pre-selection failures."""

import copy

from batocera_gow.common.records import record
from batocera_gow.runtime.diagnostics.emulators.xenia.observer import observed_input
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.reports.mrboom.model_fixtures import mrboom_probe
from tests.integration.local.native.reports.xenia.windows_observation_fixtures import (
    encode,
    samples,
)
from tests.integration.local.native.validation.xenia_review_fixtures import (
    CAPTURES,
    CASE,
)

V44 = ImageSelection("44", "v3", "stock-labwc")


def xenia_probe() -> tuple[dict[str, object], dict[str, object]]:
    """Model two separately pinned launches with raw root callbacks."""
    probe, original_receipt = mrboom_probe()
    probe.pop("menu_chords")
    probe.pop("session_timing")
    profile: dict[str, object] = {
        "name": "synthetic-suite",
        "definition": "/opt/gow-full-x86/suite-gamepad.json",
        "template": "/opt/gow-full-x86/suite-es-input.cfg",
        "event_device": [13, 78],
        "guid": "03" * 16,
        "qualified_controls": ["a", "start"],
        "stock_controller_config_consumed": True,
    }
    probe.update(
        case=CASE,
        system="xbox360",
        backend="xenia-canary",
        core="xenia-canary",
        assertions="stock-native-observed-exit-v3",
        negative_control="none",
        image_selection=V44.record(),
        profile=profile,
        media={"identity": "1" * 32, "catalog_id": "44:v3:stock-catalog"},
        prerequisites={"firmware": "none-declared-for-selected-disc"},
        backend_identity={
            "executable": "/usr/xenia-canary/xenia_canary.exe",
            "variant": "xenia-canary",
        },
        pad_discovery={
            "event_device": [13, 78],
            "discovery_mode": {"udev_selected": True},
            "publication": {
                "properties": {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1"},
                "classifier_path": "/usr/bin/udevadm",
            },
            "sdl_object": {
                "status": "mapped",
                "inventory_path": StockContract(V44).sdl2,
            },
            "udev_object": {
                "status": "mapped",
                "inventory_path": "/lib/libudev.so.1.6.3",
            },
        },
        captures=[
            {
                "path": name,
                "width": 1,
                "height": 1,
                "mechanism": "stock grim/wlr-screencopy",
            }
            for name in CAPTURES
        ],
    )
    consumption = record(probe["native_device_consumption"])
    consumption.update(
        input_source="stock-Winebus-Windows-SDL",
        stock_exit_context="xenia",
        prefix_pad_readers=[{"pid": 95, "start": 935}],
        windows_samples="raw-and-mapped-press-axis-release",
        pad_device=[13, 78],
        opened_devices=[[13, 78]],
        environment={
            "suite_mapping_consumed": True,
            "sdl_mapping_guid": "03" * 16,
            "WINEARCH": "win64",
            "WINEPREFIX": "/userdata/system/wine-bottles/xbox360",
            "SDL_JOYSTICK_HIDAPI": "0",
        },
    )
    probe["native_device_consumption"] = consumption
    forwarding = record(record(probe["chord"])["ordinary_forwarding"])
    forwarding.update(
        context=["xenia", {"exit": [56, 62]}],
        expected_keys=[56, 62],
        events=[[1, key, value] for value in (1, 0) for key in (56, 62)],
    )
    chord = record(probe["chord"])
    chord["ordinary_forwarding"] = forwarding
    probe["chord"] = chord
    sessions: list[object] = []
    receipts: dict[str, object] = {}
    for index, phase in enumerate(("fresh", "cold")):
        emulator = {"pid": 91 + index * 100, "start": 931 + index * 100}
        launcher = {"pid": 90 + index * 100, "start": 930 + index * 100, "code": 0}
        transition = copy.deepcopy(record(probe["transition"]))
        transition.pop("interaction", None)
        transition.update(emulator=emulator)
        display = record(transition["stock_launch_display"])
        display.update(
            active_pid=emulator["pid"],
            exact_backend_loaded=True,
            selected_disc_open=True,
            render_window=True,
            non_dialog=True,
        )
        transition["stock_launch_display"] = display
        receipt = copy.deepcopy(original_receipt)
        receipt.update(
            emulator=emulator,
            launcher=launcher,
            arguments=[
                "gameStop",
                "xbox360",
                "xenia-canary",
                "xenia-canary",
                "/userdata/roms/xbox360/synthetic.iso",
            ],
        )
        session: dict[str, object] = {
            "phase": phase,
            "prefix_identity": [1, 99],
            "cold_after_exit": True,
            "prefix_readiness": {
                "before_launch": "absent" if phase == "fresh" else "ready",
                "warm": "ready",
                "cold_after_exit": True,
            },
            "process_observers_closed": True,
            "transition": transition,
            "termination_observation": {
                "mechanism": "pidfd-and-stock-launcher",
                "emulator": {**emulator, "live": False},
                "launcher": launcher,
                "launcher_source": StockContract(V44).launcher_source,
            },
            "chord": copy.deepcopy(chord),
            "native_device_consumption": copy.deepcopy(consumption),
            "stock_completion": {
                "window_absent": True,
                "default_context_reset": True,
                "autonomous_launcher_exit": False,
                "hook_receipt": receipt,
            },
            "windows_observer": observed_input(encode(samples()), 0),
            "gpu_libraries": {
                "status": "passed",
                "cuda": "libcuda.so.570.1",
                "vulkan_driver": "libGLX_nvidia.so.570.1",
                "injected_dependencies": ["libnvidia-gpucomp.so.570.1"],
                "stock_library_path_replaced": True,
                "cuda_preload": True,
                **emulator,
            },
            "guest_response": {
                "status": "pending-visual-review",
                "actions": [
                    "A-plus-left-X",
                    "neutral-release",
                    "Start",
                    "neutral-release",
                ],
                "before": "xenia-" + phase + "-before-input.png",
                "after": "xenia-" + phase + "-after-input.png",
            },
        }
        sessions.append(session)
        receipts[phase] = receipt
    probe.update(record(sessions[-1]))
    probe["xenia_sessions"] = sessions
    return probe, receipts


def failed_selection_probe() -> dict[str, object]:
    """Model the real pre-selection failure, not an initialized guest or session."""
    return {
        "schema": 1,
        "case": CASE,
        "system": "xbox360",
        "backend": "xenia-canary",
        "core": "xenia-canary",
        "assertions": "stock-native-observed-exit-v3",
        "negative_control": "none",
        "image_selection": V44.record(),
        "status": "failed",
        "errors": ["Native emulator observation failed", "MediaError"],
        "native_device_consumption": {"status": "untested"},
        "environment": {"PRIVATE_VALUE": "must-not-be-retained"},
    }
