"""Independent stock44 xemu observations for native report consumers."""

import copy
import dataclasses
from pathlib import Path

from batocera_gow.common.records import record
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.runtime.emulators.media.catalog import emulator_case, load_catalog
from tests.integration.local.native.reports.mrboom.model_fixtures import mrboom_probe
from tests.integration.local.native.reports.mrboom.observation_fixtures import V44
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)
from tests.integration.local.native.validation.xemu_fixtures import (
    XemuWorld,
    xemu_config,
)


def native_xemu_fixture(
    fault: str = "none",
) -> tuple[FakeClock, XemuWorld, dict[str, object], dict[str, object], NativeConfig]:
    """Build independent stock44 native xemu observations for consumer tests."""
    clock = FakeClock()
    world = XemuWorld(clock)
    probe = world.passing_report(
        [{"path": "emulator-before-exit.png", "mechanism": "stock grim/wlr-screencopy"}]
    )
    world.configure_xemu(probe)
    fixture, receipt = mrboom_probe()
    probe.update(
        case="xbox-xemu",
        system="xbox",
        backend="xemu",
        core="xemu",
        image_selection=V44.record(),
    )
    backend = record(probe["backend_identity"])
    backend.update(
        package_source=None,
        reported_version={
            "argument": "-version",
            "exit_code": 0,
            "disposable_config": True,
            "version": "0.8.136",
            # Public immutable upstream revision, not a credential.
            "revision": (
                "fc24584ce88f0915ad7f04775bb7712c2e3f49ee"  # pragma: allowlist secret
            ),
            "date": "Fri Nov 13 09:35:19 AM UTC 2026",
        },
    )
    probe["backend_identity"] = backend
    transition = record(probe["transition"])
    actor = record(transition["emulator"])
    display = record(transition["stock_launch_display"])
    display.pop("non_dialog")
    display.update(
        protocol="wayland",
        app_id="app.xemu.xemu",
        title="xemu | v0.8.136",
        toplevel_count=1,
        active_toplevel_count=1,
        fullscreen_toplevel_count=1,
        unique_active_fullscreen=True,
        actor=actor,
        actor_unchanged=True,
        compositor={"pid": 23, "start": 2300},
        listener_authentication="SO_PEERCRED-owned-compositor-listener",
        pid_window_join="not provided by foreign-toplevel protocol",
        modal_transient_ancestry="not provided by foreign-toplevel protocol",
    )
    damages: dict[str, dict[str, object]] = {
        "ambiguous": {"toplevel_count": 2},
        "inactive": {"active_toplevel_count": 0},
        "wrong-app": {"app_id": "other"},
        "wrong-title": {"title": "Error"},
        "wrong-version": {"title": "xemu | v0.8.134"},
        "not-fullscreen": {"fullscreen_toplevel_count": 0},
        "changed-actor": {"actor": {"pid": 91, "start": 9101}},
        "invented-nonmodal": {"non_dialog": True},
    }
    display.update(damages.get(fault, {}))
    transition["stock_launch_display"] = display
    probe["transition"] = transition
    probe["pad_discovery"] = dict(
        record(probe["pad_discovery"]),
        sdl_object={
            "status": "mapped",
            "inventory_path": "/usr/lib/libSDL2-2.0.so.0.3200.10",
        },
    )
    probe["media"] = dict(record(probe["media"]), catalog_id="44:v3:stock-catalog")
    termination = record(probe["termination_observation"])
    termination["launcher_source"] = (
        "/usr/lib/python3.14/site-packages/batocera_launch/launch.py"
    )
    probe["termination_observation"] = termination
    consumption = {
        **record(fixture["native_device_consumption"]),
        **record(probe["native_device_consumption"]),
    }
    consumption["sdl_object"] = {
        "status": "mapped",
        "inventory_path": "/usr/lib/libSDL3.so.0.4.14",
    }
    consumption["production_discovery"] = {
        "status": "passed",
        "diagnostic_registration": False,
        "emulator": actor,
    }
    if fault != "missing-fastboot":
        consumption["boot_fixture"] = {
            "setting": "xbox.xemu_bootanim",
            "generated_skip_boot_anim": fault != "false-fastboot",
            "scope": "private disposable userdata only",
        }
    probe["native_device_consumption"] = consumption
    probe["chord"] = dict(
        record(probe["chord"]),
        route="session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
    )
    receipt.update(
        arguments=[
            "gameStop",
            "xbox",
            "xemu",
            "xemu",
            "/userdata/roms/" + world.selection_entry,
        ],
        emulator=dict(
            actor,
            argv=[
                "/usr/bin/xemu",
                "-config_path",
                "/userdata/system/configs/xemu/xemu.toml",
            ],
        ),
        launcher=dict(record(termination["launcher"]), argv=["batocera-launch"]),
    )
    if fault == "invalid-receipt":
        receipt["stock_dispatched"] = False
    probe["stock_completion"] = {
        "window_absent": fault != "surviving-surface",
        "default_context_reset": fault != "missing-reset",
        "hook_receipt": copy.deepcopy(receipt),
        "autonomous_launcher_exit": False,
    }
    selected = emulator_case("xbox-xemu")
    configuration = dataclasses.replace(
        xemu_config(),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory=fixture_inventory(*selected.inventory_paths(V44)),
    )
    return clock, world, probe, receipt, configuration
