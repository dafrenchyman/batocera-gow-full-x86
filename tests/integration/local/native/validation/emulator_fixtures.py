"""Modeled native emulator fixtures; never target acceptance evidence."""

import base64
import json
from typing import override
from uuid import uuid4

from batocera_gow.common.records import record, sequence, text
from batocera_gow.runtime.integration_cases import manifest_record
from tests.integration.local.native.validation.evidence_fixtures import (
    MISSING_OBSERVATION,
    alter_observations,
    fixture_png,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)
from tests.integration.local.native.validation.session_world import World


class EmulatorWorld(World):
    """Independent emulator evidence at the same inspected native lifecycle."""

    def __init__(self, clock: FakeClock, failure: str = "none") -> None:
        """Choose a modeled emulator outcome without performing native effects."""
        super().__init__(clock)
        self.failure: str = failure
        self.reproducing: bool = False
        self.case_name: str = "nes-fceumm"
        self.media_reference: str = uuid4().hex
        self.negative_control: str = "none"

    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Observe the emulator command and independently controlled mount access."""
        result = super().inspection(request)
        container = record(result["container"])
        settings = record(container["Config"])
        environment = sequence(settings["Env"])
        keys = {text(value).partition("=")[0] for value in environment}
        defaults = [
            "GOW_EMULATOR_NEGATIVE_CONTROL=" + self.negative_control,
            "GOW_EMULATOR_CASE=" + self.case_name,
            *(["GOW_EMULATOR_REPRODUCE=1"] if self.reproducing else []),
        ]
        settings["Env"] = [
            *environment,
            *(value for value in defaults if value.partition("=")[0] not in keys),
        ]
        container["Config"] = settings
        result["container"] = container
        if self.failure == "writable-media":
            mounts = [record(item) for item in sequence(container["Mounts"])]
            next(
                item
                for item in mounts
                if item["Destination"] == "/home/retro/userdata/roms"
            )["RW"] = True
            container["Mounts"] = mounts
        return result

    def scenario_finished(self) -> bool:
        """Model terminal publication after the first input grant by default."""
        return self.leased

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Model selection seeding and independently installed stock metadata."""
        if value["action"] == "seed_selection":
            assert not self.leased
            selected = record(value["selection"])
            self.media_reference = text(selected.get("identity", self.media_reference))
            self.effects.append("reproduction")
            self.requests.append(dict(value))
            return {"seeded": True}
        if value["action"] == "lease" and self.scenario_finished():
            self.requests.append(value)
            return {"confirmed": False, "completed": True}
        result = super().request(value, timeout)
        if value["action"] == "integrity":
            # Independent installed-file observations, not requested inventory.
            result["inventory"] = fixture_inventory(
                "/opt/gow-full-x86/runtime.py",
                "/opt/gow-full-x86/suite-gamepad.json",
                "/opt/gow-full-x86/suite-es-input.cfg",
                "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroGenerator.py",
                "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroControllers.py",
                "/usr/bin/retroarch",
                "/usr/bin/udevadm",
                "/usr/lib/libSDL2-2.0.so.0.3200.8",
                "/lib/libudev.so.1.6.3",
                "/usr/lib/libretro/fceumm_libretro.so",
                "/usr/share/libretro/info/fceumm_libretro.info",
                "/usr/lib/python3.12/site-packages/configgen/emulatorlauncher.py",
            )
        return result

    def passing_report(self, captures: list[dict[str, str]]) -> dict[str, object]:
        """Construct independent libretro launch, native-input and exit evidence."""
        report: dict[str, object] = {
            "status": "passed",
            "case": "nes-fceumm",
            "system": "nes",
            "backend": "libretro",
            "core": "fceumm",
            "assertions": "stock-native-observed-exit-v3",
            "negative_control": "none",
            "image_selection": {
                "release": "43.1",
                "cpu_variant": "generic",
                "display_backend": "xwayland-openbox",
            },
            "media": {
                "identity": self.media_reference,
                "catalog_id": "43.1:generic:stock-catalog",
            },
            "pad_discovery": {
                "event_device": [13, 78],
                "discovery_mode": {"udev_selected": True},
                "publication": {
                    "properties": {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1"},
                    "classifier_path": "/usr/bin/udevadm",
                },
                "sdl_object": {
                    "status": "mapped",
                    "inventory_path": "/usr/lib/libSDL2-2.0.so.0.3200.8",
                },
                "udev_object": {
                    "status": "mapped",
                    "inventory_path": "/lib/libudev.so.1.6.3",
                },
            },
            "profile": {
                "name": "suite-gamepad",
                "definition": "/opt/gow-full-x86/suite-gamepad.json",
                "template": "/opt/gow-full-x86/suite-es-input.cfg",
                "guid": "03" * 16,
                "qualified_controls": [["button", 315, 7], ["button", 316, 8]],
                "stock_controller_config_consumed": True,
                "event_device": [13, 78],
            },
            "backend_identity": {
                "core": "fceumm",
                "executable": "/usr/bin/retroarch",
                "core_path": "/usr/lib/libretro/fceumm_libretro.so",
                "core_info": "/usr/share/libretro/info/fceumm_libretro.info",
                "retroarch_version": "1.21.0",
                "core_library": "FCEUmm",
                "core_version": "(SVN)",
            },
            "native_device_consumption": {
                "status": "passed",
                "input_driver": "udev",
                "input_joypad_driver": "udev",
                "final_udev": {"ID_INPUT_KEYBOARD": "1"},
                "final_device": [13, 77],
                "pad_device": [13, 78],
                "final_source": {"pid": 23, "start": 2300, "pinned_live": True},
                "opened_devices": [[13, 77], [13, 78]],
            },
            "chord": {
                "route": "owned-uinput-stock-evmapy-adapter-stock-hotkeygen",
                "pressed": True,
                "released": True,
            },
            "transition": {
                "emulator": {"pid": 31, "start": 3100},
                "stock_launch_display": {
                    "active_pid": 31,
                    "exact_core_loaded": True,
                    "rendered_content": True,
                    "live": True,
                },
                "live_before_chord_seconds": 2,
                "native_guide_start": True,
                "same_emulator_exited": True,
                "launcher_code": 0,
                "forced_teardown": False,
                "captures": captures,
            },
            "termination_observation": {
                "mechanism": "pidfd-and-stock-launcher",
                "kind": "unavailable",
                "complete": False,
                "classification": {"status": "rejected", "reason": "logging-error"},
                "emulator": {"pid": 31, "start": 3100, "live": False},
                "launcher": {"pid": 30, "start": 3000, "code": 0},
                "launcher_source": (
                    "/usr/lib/python3.12/site-packages/configgen/emulatorlauncher.py"
                ),
                "log_path": "selected.log",
            },
            "cleanup": {"status": "passed", "forced_emulator_teardown": False},
            "stock_integrity": {"unchanged": True},
        }
        return report

    def _damage_report(self, report: dict[str, object]) -> None:
        """Remove or alter exactly the observation selected by the scenario."""
        changes: dict[str, dict[tuple[str, ...], object]] = {
            "wrong-process": {("transition", "emulator"): {"pid": -1, "start": 3100}},
            "forced": {("transition", "forced_teardown"): True},
            "receiver-only": {("native_device_consumption",): {"status": "passed"}},
            "no-chord": {("chord", "pressed"): False},
            "unreleased-chord": {("chord", "released"): False},
            "old-assertion": {("assertions",): "stock-native-exit-v2"},
            "cleanup-forced": {("cleanup", "forced_emulator_teardown"): True},
            "cleanup-failed": {("cleanup", "status"): "failed"},
            "no-profile-consumption": {
                ("profile", "stock_controller_config_consumed"): False
            },
            "launcher-error": {("transition", "launcher_code"): 1},
            "wrong-asset": {("profile", "template"): "/wrong-template"},
            "wrong-backend": {("backend_identity", "executable"): "/wrong-emulator"},
            "signaled-log": {
                ("termination_observation", "kind"): "signaled",
                ("termination_observation", "complete"): True,
                ("termination_observation", "classification"): {
                    "status": "classified",
                    "reason": None,
                },
                ("termination_observation", "log_path"): None,
            },
            "no-stream": {
                ("termination_observation", "kind"): "unavailable",
                ("termination_observation", "complete"): False,
                ("termination_observation", "classification"): {
                    "status": "stream-unavailable",
                    "reason": None,
                },
                ("termination_observation", "log_path"): None,
            },
            "emulator-live": {("termination_observation", "emulator", "live"): True},
            "launcher-pending": {("termination_observation", "launcher", "code"): None},
            "wrong-launcher": {("termination_observation", "launcher", "pid"): 31},
            "missing-termination": {("termination_observation",): MISSING_OBSERVATION},
            "wrong-termination-process": {
                ("termination_observation", "emulator"): {
                    "pid": 32,
                    "start": 3200,
                    "live": False,
                },
            },
            "wrong-termination-source": {
                ("termination_observation", "launcher_source"): "/wrong-launcher",
            },
            "missing-classification": {("pad_discovery", "publication"): {}},
            "wrong-classifier": {
                (
                    "pad_discovery",
                    "publication",
                    "classifier_path",
                ): "/wrong-classifier",
            },
            "unknown-mode": {("pad_discovery", "discovery_mode"): {}},
            "fallback-mode": {
                ("pad_discovery", "discovery_mode"): {
                    "udev_selected": True,
                    "fallback_init_failed": True,
                },
            },
            "wrong-sdl": {
                ("pad_discovery", "sdl_object", "inventory_path"): "/wrong-sdl"
            },
            "wrong-udev": {
                ("pad_discovery", "udev_object", "inventory_path"): "/wrong-udev"
            },
        }
        alter_observations(report, changes.get(self.failure, {}))

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Publish independent synthetic report and private identity artifacts."""
        files: dict[str, object] = {
            "startup.json": base64.b64encode(b'{"uid":1000,"gid":1000}').decode(),
            "integration-manifest.json": base64.b64encode(
                json.dumps(manifest_record(self.image_selection)).encode()
            ).decode(),
        }
        if not self.scenario_finished():
            return {"files": files}
        names = ("emulator-before-exit",)
        captures = [
            {
                "path": name + ".png",
                "mechanism": "authenticated-libX11-XGetImage-stock-Pillow",
            }
            for name in names
        ]
        report = self.passing_report(captures)
        if self.failure == "absence":
            report = {
                "case": "nes-fceumm",
                "system": "nes",
                "backend": "libretro",
                "core": "fceumm",
                "assertions": "stock-native-observed-exit-v3",
                "negative_control": "none",
                "image_selection": {
                    "release": "43.1",
                    "cpu_variant": "generic",
                    "display_backend": "xwayland-openbox",
                },
                "status": "skipped-no-media",
                "reason": "Skipped: no compatible mounted media",
                "native_device_consumption": {"status": "untested"},
                "stock_integrity": {"unchanged": True},
                "cleanup": {"status": "passed"},
            }
        else:
            self._damage_report(report)
        files["emulator-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        if self.failure == "report-loss":
            del files["emulator-probe.json"]
        files["selected.log"] = base64.b64encode(b"bounded owned observations").decode()
        if self.failure != "absence":
            # Opaque modeled transport evidence, not an actual launched child.
            files["stock-launcher-operation.json"] = base64.b64encode(
                json.dumps(
                    {
                        "status": "entered",
                        "role": "stock-launcher",
                        "output_observation": "ready-before-creation",
                        "boundary": "modeled independent stock launcher",
                    }
                ).encode()
            ).decode()
            files["launcher-output-private.json"] = base64.b64encode(
                json.dumps(
                    {
                        "launcher": {"pid": 30, "start": 3000},
                        "returncode": 0,
                        "stdout": "",
                        "stderr": "",
                        "boundary": "modeled independent stock launcher",
                    }
                ).encode()
            ).decode()
            # This path belongs only in the private selection artifact.
            files["selection.json"] = base64.b64encode(
                json.dumps(
                    {
                        "schema": 1,
                        "system": "nes",
                        "entry": "nes/private-title.nes",
                        "identity": self.media_reference,
                    }
                ).encode()
            ).decode()
            for name in names:
                if self.failure == "capture-loss" and name == "emulator-before-exit":
                    continue
                files[name + ".png"] = base64.b64encode(
                    fixture_png(width=1280, height=720)
                ).decode()
        return {"files": files}
