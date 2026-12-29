"""Modeled native duckstation fixtures; never target acceptance evidence."""

import base64
import dataclasses
import json
import os
from pathlib import Path
from typing import override

from batocera_gow.common.records import record, text
from batocera_gow.host.native.configuration import NativeConfig
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.evidence_fixtures import (
    MISSING_OBSERVATION,
    alter_observations,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)


class DuckstationWorld(EmulatorWorld):
    """Model stock Qt/SDL observations without RetroArch-only requirements."""

    def __init__(
        self, clock: FakeClock, failure: str = "none", renderer: str = "OpenGL"
    ) -> None:
        """Select the standalone renderer and a controlled observation failure."""
        super().__init__(clock, failure)
        self.renderer: str = renderer
        self.case_name: str = "psx-duckstation" + (
            "-vulkan" if renderer == "Vulkan" else ""
        )

    @override
    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Observe the modeled backend's private finite source-log filesystem."""
        result = super().inspection(request)
        container = record(result["container"])
        host = record(container["HostConfig"])
        host["Tmpfs"] = {
            "/home/retro/.native-source-logs": (
                "rw,noexec,nosuid,nodev,size=67108864,uid=1000,gid=1000,mode=0700"
            )
        }
        container["HostConfig"] = host
        result["container"] = container
        return result

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Replace libretro inventory with the independent Qt backend inventory."""
        if value["action"] == "provider-preflight":
            self.requests.append(value)
            # /dev/null models only the wire operands here. The separate child
            # returns missed coverage, never GPU or renderer-provider proof.
            devt = Path("/dev/null").stat().st_rdev
            return {
                "status": "available",
                "device": {"major": os.major(devt), "minor": os.minor(devt)},
                "sources": [
                    {
                        "source": str(
                            Path(__file__).parents[1] / "transport/executable_fixtures"
                        ),
                        "kind": "fixture-only",
                    }
                ],
            }
        result = super().request(value, timeout)
        if value["action"] == "integrity":
            inventory = record(result["inventory"])
            for path in (
                "/usr/bin/retroarch",
                "/usr/lib/libretro/fceumm_libretro.so",
                "/usr/share/libretro/info/fceumm_libretro.info",
                "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroGenerator.py",
                "/usr/lib/python3.12/site-packages/configgen/generators/libretro/libretroControllers.py",
            ):
                del inventory[path]
            inventory.update(
                fixture_inventory(
                    "/usr/bin/duckstation-qt",
                    "/usr/lib/python3.12/site-packages/configgen/generators/duckstation/duckstationGenerator.py",
                )
            )
            result["inventory"] = inventory
        return result

    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Publish Qt-specific controller, renderer and BIOS observations."""
        result = super().evidence(request)
        files = record(result["files"])
        files["source-log-containment.json"] = base64.b64encode(
            json.dumps(
                {
                    "filesystem": "tmpfs",
                    "capacity_bytes": 64 * 1024**2,
                    "writer_directory": "/userdata/system/configs/duckstation",
                    "resolved_directory": "/home/retro/.native-source-logs/duckstation",
                    "rotated_logs": "same-filesystem",
                }
            ).encode()
        ).decode()
        result["files"] = files
        if "emulator-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["emulator-probe.json"]))),
        )
        report.update(
            case=self.case_name,
            system="psx",
            backend="duckstation",
            core="duckstation",
        )
        if self.failure == "missing-bios":
            report = self._missing_bios_report(report)
            for name in (
                "stock-launcher-operation.json",
                "launcher-output-private.json",
                "emulator-before-exit.png",
            ):
                files.pop(name, None)
        elif self.failure != "absence":
            self.configure_duckstation(report)
            termination = report.get("termination_observation")
            if termination is not None:
                files["emulator-launcher-exit.json"] = base64.b64encode(
                    json.dumps(
                        {
                            "schema": 1,
                            "case": self.case_name,
                            "boundary": "launcher-exit",
                            "observations": {"termination_observation": termination},
                        }
                    ).encode()
                ).decode()
                files["duckstation-source-log-private.json"] = base64.b64encode(
                    json.dumps(
                        {
                            "schema": 1,
                            **record(record(report["transition"])["emulator"]),
                            "settlement": report["source_log_settlement"],
                        }
                    ).encode()
                ).decode()
        if self.failure != "absence":
            files["selection.json"] = base64.b64encode(
                json.dumps(
                    {
                        "schema": 1,
                        "system": "psx",
                        "entry": "psx/private-title.cue",
                        "identity": self.media_reference,
                    }
                ).encode(),
            ).decode()
        if self.failure not in ("absence", "missing-bios"):
            self._damage_duckstation(report)
        files["emulator-probe.json"] = base64.b64encode(
            json.dumps(report).encode(),
        ).decode()
        result["files"] = files
        return result

    @staticmethod
    def _missing_bios_report(report: dict[str, object]) -> dict[str, object]:
        """Retain the prepared disc and an early refusal, with no launched actor."""
        return {
            **{
                key: report[key]
                for key in (
                    "case",
                    "system",
                    "backend",
                    "core",
                    "assertions",
                    "negative_control",
                    "image_selection",
                    "media",
                    "stock_integrity",
                    "cleanup",
                )
            },
            "status": "failed",
            "errors": ["Eligible disc requires operator PS1 BIOS"],
            "prerequisites": {"bios": {"status": "missing"}},
            "native_device_consumption": {"status": "untested"},
        }

    def configure_duckstation(self, report: dict[str, object]) -> None:
        """Replace libretro assumptions with independent standalone observations."""
        termination = record(report["termination_observation"])
        launcher = record(termination["launcher"])
        supervisor = {"pid": 45, "start": 1}
        proof = {
            "mechanism": "linux-child-subreaper-waitid-echild",
            "status": "natural",
            "kernel_empty": True,
            "report_eof": True,
            "errno": None,
            "observed_monotonic": 20.0,
            "supervisor": {**supervisor, "code": 0},
            "launcher": launcher,
        }
        termination.update(observed_monotonic=20.05, source_log_supervision=proof)
        report["termination_observation"] = termination
        mount = {"mount_id": "20", "capacity_bytes": 64 * 1024**2}
        report["source_log_containment"] = mount
        report["source_log_supervision"] = proof
        report["launcher_operation"] = {
            "pid": launcher["pid"],
            "start": launcher["start"],
            "supervisor": supervisor,
            "status": "returned",
            "process_coverage": "observed",
        }
        report["source_log_settlement"] = {
            "status": "passed",
            "writer_settled": True,
            "read_eof": True,
            **mount,
            "initial_supervision": proof,
            "supervision": proof,
            "coverage": "observed",
            "truncated": False,
            "stream_kind": "regular-file",
            "rotated_logs": "same-filesystem",
            "completed_monotonic": 20.1,
            "exit_deadline": 21.0,
            "available_bytes": len(b"bounded owned observations"),
            "writer_directory": "/userdata/system/configs/duckstation",
            "resolved_directory": "/home/retro/.native-source-logs/duckstation",
        }
        report["backend_identity"] = {
            "variant": "duckstation-qt",
            "reported_version": {
                "argument": "-version",
                "exit_code": 1,
                "output": "DuckStation Version  ()",
                "tag": "",
                "branch": "",
            },
            "package_source": {
                "version": "v0.1-7294",
                # pragma: allowlist nextline secret
                "revision": "3a08ad18406efc1ddc4927a59bea715961bb63fa",
                "recipe": (
                    "https://github.com/batocera-linux/batocera.linux/blob/"
                    "155c2d8d304cbb53db52e9479dcf683392821d5c/"
                    "package/batocera/emulators/duckstation/duckstation.mk"
                ),
            },
            "executable": "/usr/bin/duckstation-qt",
        }
        report["prerequisites"] = {
            "bios": {
                "status": "available",
                "identity": [["NTSC-U", "/userdata/bios/psx/scph5501.bin"]],
                "stock_configured_route": True,
            },
        }
        profile = record(report["profile"])
        profile["sdl_index"] = 0
        report["profile"] = profile
        # Stock Qt consumes SDL and settings.ini, not a final-keyboard event FD.
        report["native_device_consumption"] = {
            "status": "passed",
            "input_source": "SDL",
            "pad_device": [13, 78],
            "opened_devices": [[13, 78]],
            "stock_exit_context": "duckstation",
            "consumer_topology": {
                "discovered_joysticks": 1,
                "opened_joysticks": [[13, 78]],
                "configured_player_index": 0,
                "index_basis": "single-observed-suite-pad",
            },
            "environment": {
                "sdl_mapping_guid": "03" * 16,
                "suite_mapping_consumed": True,
                "SDL_JOYSTICK_HIDAPI": "0",
                "XDG_CONFIG_HOME": "/userdata/system/configs",
            },
            "generated_mapping": {
                "InputSources.SDL": "true",
                "InputSources.Evdev": "false",
                "InputSources.XInput": "false",
                "InputSources.RawInput": "false",
                "Pad1.Type": "DigitalController",
                "Pad1.Start": "SDL-0/Start",
                "Pad1.Cross": "SDL-0/A",
            },
        }
        transition = record(report["transition"])
        pinned = record(transition["emulator"])
        report["renderer"] = {
            "selected": self.renderer,
            "active": self.renderer,
            "pid": pinned["pid"],
            "start": pinned["start"],
            "activation": "pinned-open-file-device-context-hw-framebuffer",
            "visual_argument": "0x125" if self.renderer == "OpenGL" else None,
            "discovery": "live-egl-x11" if self.renderer == "OpenGL" else "not-run",
        }
        display = record(transition["stock_launch_display"])
        del display["exact_core_loaded"]
        display["exact_backend_loaded"] = True
        display.update(selected_disc_open=True, render_window=True, non_dialog=True)
        transition["stock_launch_display"] = display
        transition["exit_deadline"] = 21.0
        report["transition"] = transition

    def _damage_duckstation(self, report: dict[str, object]) -> None:
        """Apply one backend failure without altering unrelated observations."""
        other_renderer = "Vulkan" if self.renderer == "OpenGL" else "OpenGL"
        changes: dict[str, dict[tuple[str, ...], object]] = {
            "wrong-renderer": {("renderer", "selected"): other_renderer},
            "missing-active-renderer": {("renderer", "active"): MISSING_OBSERVATION},
            "wrong-active-renderer": {("renderer", "active"): other_renderer},
            "wrong-renderer-pid": {("renderer", "pid"): 9999},
            "wrong-visual": {
                ("renderer", "visual_argument"): (
                    None if self.renderer == "OpenGL" else "0x125"
                ),
            },
            "wrong-discovery": {
                ("renderer", "discovery"): (
                    "not-run" if self.renderer == "OpenGL" else "live-egl-x11"
                ),
            },
            "other-backend": {("backend",): "libretro"},
            "other-case": {("case",): "nes-fceumm"},
            "wrong-executable": {
                ("backend_identity", "executable"): "/wrong-duckstation"
            },
            "missing-version": {
                ("backend_identity", "reported_version"): MISSING_OBSERVATION,
            },
            "unopened-pad": {("native_device_consumption", "opened_devices"): []},
            "multiple-pads": {
                (
                    "native_device_consumption",
                    "consumer_topology",
                    "discovered_joysticks",
                ): 2,
            },
            "configured-index-only": {
                (
                    "native_device_consumption",
                    "consumer_topology",
                    "opened_joysticks",
                ): MISSING_OBSERVATION,
            },
            "dialog-output": {
                ("transition", "stock_launch_display", "non_dialog"): False,
            },
            "wrong-environment": {
                (
                    "native_device_consumption",
                    "environment",
                    "SDL_JOYSTICK_HIDAPI",
                ): "1",
            },
            "missing-consumption": {
                ("native_device_consumption",): {"status": "passed"},
            },
            "pre-chord-death": {
                ("transition", "stock_launch_display", "live"): False,
                ("transition", "live_before_chord_seconds"): 0,
            },
        }
        alter_observations(report, changes.get(self.failure, {}))


def duckstation_config() -> NativeConfig:
    """Require the inventoried Qt executable and actual stock generator."""
    nes = config(("nes/fceumm",))
    return dataclasses.replace(
        nes,
        selectors=("duckstation/opengl",),
        inventory={
            path: metadata
            for path, metadata in {
                **nes.inventory,
                **fixture_inventory(
                    "/usr/bin/duckstation-qt",
                    "/usr/lib/python3.12/site-packages/configgen/generators/duckstation/duckstationGenerator.py",
                ),
            }.items()
            if path != "/usr/bin/retroarch" and "/libretro/" not in path
        },
    )
