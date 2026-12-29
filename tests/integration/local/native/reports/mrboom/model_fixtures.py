"""Independent modeled MrBoom observations for host qualification controls."""

import copy
import os

STOCK_CONTENT = "/usr/share/batocera/datainit/roms/mrboom/MrBoom.libretro"


def mutable_receipt(value: object) -> dict[str, object]:
    """Borrow a modeled receipt so a mutation reaches the public reducer."""
    assert isinstance(value, dict)
    assert all(isinstance(key, str) for key in value)
    return value


def mrboom_probe() -> tuple[dict[str, object], dict[str, object]]:
    """Model separately observed stock receipt and final application evidence."""
    device: dict[str, object] = {
        "creator": {"pid": 81, "start": 912, "argv": ["inputtino"]},
        "source": {"node": "/dev/input/event77"},
        "creator_fd": 8,
        "devt": os.makedev(13, 77),
        "node_identity": [4, 50, os.makedev(13, 77)],
    }
    admission: list[object] = [{"fd": 17, "node_identity": [4, 50, os.makedev(13, 77)]}]
    receipt: dict[str, object] = {
        "status": "passed",
        "event": "gameStop",
        "arguments": [
            "gameStop",
            "mrboom",
            "libretro",
            "mrboom",
            "/userdata/roms/mrboom/MrBoom.libretro",
        ],
        "effective_executable": True,
        "request_accepted": True,
        "metadata_change": True,
        "emulator_exited": True,
        "default_context_reset": True,
        "stock_dispatched": True,
        "independent": True,
        "request_seconds": 0.125,
        "emulator": {"pid": 91, "start": 931, "argv": ["retroarch", "-L", "mrboom"]},
        "launcher": {"pid": 90, "start": 930, "argv": ["batocera-launch"]},
        "notification_observed": {
            "action": "change",
            "node": "/dev/input/event77",
            "monotonic_ns": 4123,
        },
        "baseline_context": ["emulationstation", {"menu": [42, 59], "exit": [56, 62]}],
        "reset_context": ["emulationstation", {"menu": [42, 59], "exit": [56, 62]}],
        "device_before": device,
        "device_after": copy.deepcopy(device),
        "admission_before": admission,
        "admission_after": copy.deepcopy(admission),
    }
    captures: list[object] = [
        {
            "path": name,
            "width": 1,
            "height": 1,
            "mechanism": "stock grim/wlr-screencopy",
        }
        for name in (
            "mrboom-title.png",
            "mrboom-menu-open-1.png",
            "mrboom-menu-open-2.png",
            "mrboom-menu-closed.png",
        )
    ]
    probe: dict[str, object] = {
        "status": "passed",
        "system": "mrboom",
        "backend": "libretro",
        "profile": {"name": "mrboom", "definition": "/profiles/mrboom"},
        "backend_identity": {"core": "mrboom"},
        "stock_integrity": {"unchanged": True},
        "cleanup": {"status": "passed", "forced_emulator_teardown": False},
        "chord": {"pressed": True, "released": True},
        "termination_observation": {
            "launcher": {"pid": 90, "start": 930, "code": 0},
        },
        "session_timing": {
            "producer": {"width": 1, "height": 1, "refresh": 60},
            "inspection": {
                "generated_config_selected": True,
                "config_files": [
                    "/userdata/system/configs/retroarch/retroarchcustom.cfg"
                ],
                "configured_refresh": "60",
                "refresh_source": (
                    "/userdata/system/configs/retroarch/retroarchcustom.cfg"
                ),
                "agrees": True,
                "problems": [],
            },
        },
        "media": {
            "origin": "stock-datainit",
            "stock_path": STOCK_CONTENT,
            "entry": "mrboom/MrBoom.libretro",
            "identity": "12345678123442348123456781234567",
            "catalog_id": "44:v3:stock-catalog",
        },
        "native_device_consumption": {
            "status": "passed",
            "final_device": [13, 77],
            "display_protocol": "wayland",
            "final_source": {"pid": 81, "start": 912},
            "final_route": {
                "route": "stock-final-keyboard-to-LabWC-libinput",
                "device": copy.deepcopy(device),
                "admission": copy.deepcopy(admission),
            },
        },
        "transition": {
            "emulator": {"pid": 91, "start": 931},
            "same_emulator_exited": True,
            "launcher_code": 0,
            "forced_teardown": False,
            "live_before_chord_seconds": 2.1,
            "native_guide_start": True,
            "stock_launch_display": {
                "rendered_content": True,
                "live": True,
                "protocol": "wayland",
                "observed_gl_context": "wayland",
                "width": 1,
                "height": 1,
                "active_toplevel": "com.libretro.RetroArch: RetroArch - Mr.Boom 5.6",
            },
            "captures": captures,
            "interaction": {
                "passed": True,
                "observer_error": None,
                "visual_acceptance": "unreviewed",
                "menu_open": {"delivered": True, "captures": captures[1:3]},
                "menu_closed": {"delivered": True, "capture": captures[3]},
                "exit_seconds": 0.5,
                "window_absent": True,
                "default_context_reset": True,
                "compatibility_path": (
                    "actual stock-dispatched owned gameStop metadata refresh"
                ),
                "autonomous_launcher_exit": False,
                "hook_receipt": copy.deepcopy(receipt),
            },
        },
    }

    def forwarding(action: str) -> dict[str, object]:
        keys = [42, 59] if action == "menu" else [42, 1]
        return {
            "status": "passed",
            "action": action,
            "route": "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
            "shortcut_api_used": False,
            "neutral": True,
            "expected_keys": keys,
            "events": [[1, key, value] for value in (1, 0) for key in keys],
            "context": ["retroarch", {"menu": [42, 59], "exit": [42, 1]}],
            "device": copy.deepcopy(device),
            "admission": copy.deepcopy(admission),
        }

    probe["chord"] = {
        "route": "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
        "pressed": True,
        "released": True,
        "ordinary_forwarding": forwarding("exit"),
    }
    probe["menu_chords"] = [forwarding("menu"), forwarding("menu")]
    return probe, receipt


def legacy_mrboom_probe() -> dict[str, object]:
    """Model43 ordinary forwarding and the separately ordered live reset check."""
    probe, _receipt = mrboom_probe()
    mutable_receipt(probe["media"])["catalog_id"] = "43.1:generic:stock-catalog"
    termination = mutable_receipt(probe["termination_observation"])
    termination.update(
        mechanism="pidfd-and-stock-launcher",
        emulator={"pid": 91, "start": 931, "live": False},
        launcher_source="/usr/lib/python3.12/site-packages/configgen/emulatorlauncher.py",
    )
    final = [81, 912, "input77", "/dev/input/event77", os.makedev(13, 77)]
    baseline = {
        "name": "default",
        "keys": {"menu": 57, "exit": 1, "screenshot": "batocera-screenshot"},
    }
    consumption = probe["native_device_consumption"]
    assert isinstance(consumption, dict)
    consumption.pop("final_route")
    consumption.pop("display_protocol")
    probe["display_protocol"] = "x11"
    transition = probe["transition"]
    assert isinstance(transition, dict)
    captures = transition["captures"]
    assert isinstance(captures, list)
    for capture in captures:
        mutable_receipt(capture)["mechanism"] = (
            "authenticated-libX11-XGetImage-stock-Pillow"
        )
    transition["stock_launch_display"] = {
        "protocol": "x11",
        "observed_gl_context": "gl_sdl",
        "width": 1,
        "height": 1,
        "title": "RetroArch",
        "rendered_content": True,
        "live": True,
        "window": {
            "pid": 91,
            "start": 931,
            "window": 77,
            "active": True,
            "listener": {
                "authentication": "inherited-XAUTHORITY-cookie",
                "display": ":0",
            },
        },
    }
    interaction = transition["interaction"]
    assert isinstance(interaction, dict)
    interaction.update(
        compatibility_path="unchanged synchronous stock launcher",
        autonomous_launcher_exit=True,
        hook_receipt=None,
    )
    chord = probe["chord"]
    assert isinstance(chord, dict)
    menus = probe["menu_chords"]
    assert isinstance(menus, list)
    receipts = [chord["ordinary_forwarding"], *menus]
    for receipt in receipts:
        assert isinstance(receipt, dict)
        receipt.update(
            route="owned-uinput-stock-evmapy-adapter-stock-hotkeygen",
            device=copy.deepcopy(final),
            non_key_events=[],
            event_reader={"fd": 12, "node_identity": [4, 50, os.makedev(13, 77)]},
        )
        receipt.pop("admission")
    probe["legacy_default_context"] = baseline
    probe["legacy_stock_completion"] = {
        "status": "passed",
        "kind": "live default-context check",
        "post_original_launcher_return": True,
        "emulator": {"pid": 91, "start": 931},
        "launcher": {"pid": 90, "start": 930, "code": 0},
        "window": 77,
        "observer": {"pid": 89, "uid": 1000},
        "original_window_absent_observed_monotonic": 10.0,
        "original_emulator_dead_observed_monotonic": 10.1,
        "original_return_observed_monotonic": 10.2,
        "started_monotonic": 10.3,
        "completed_monotonic": 10.4,
        "baseline_context": baseline,
        "reset_context": copy.deepcopy(baseline),
        "device_before": final,
        "device_after": copy.deepcopy(final),
        "event_reader": {"fd": 12, "node_identity": [4, 50, os.makedev(13, 77)]},
        "helper": {
            "pid": 99,
            "start": 999,
            "parent": 89,
            "uid": 1000,
            "argv": ["/usr/bin/python3", "/usr/bin/hotkeygen", "--send", "menu"],
            "requested_argv": [
                "/usr/bin/python3",
                "/usr/bin/hotkeygen",
                "--send",
                "menu",
            ],
            "observed_argv": [
                "/usr/bin/python3",
                "/usr/bin/hotkeygen",
                "--send",
                "menu",
            ],
            "returncode": 0,
            "pid_namespace_device": 4,
            "pid_namespace_inode": 101,
            "executable_device": 4,
            "executable_inode": 102,
        },
        "helper_source": {
            "source_pid": 99,
            "name": "virtual keyboard",
            "role": "shortcut",
            "sysname": "input78",
            "node": "/dev/input/event78",
        },
        "injection_kind": "stock43-helper-virtual-keyboard",
        "events": [[1, 57, 1], [1, 57, 0]],
        "neutral": True,
        "service_retired": False,
        "not_gameplay_or_physical_forwarding_proof": True,
    }
    return probe
