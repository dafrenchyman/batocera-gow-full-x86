"""Modeled native frontend fixtures; never target acceptance evidence."""

import base64
import json
from typing import override

from batocera_gow.common.records import record, sequence, text
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


class NativeDisplayWorld(World):
    """Model independently inspected LabWC actors, not legacy XTEST authority."""

    def __init__(self) -> None:
        """Prepare one fresh producer and distinct service/display/app identities."""
        super().__init__(FakeClock())
        self.image_selection = ImageSelection("44", "v3", "stock-labwc")
        self.damage: tuple[str, object] | None = None
        self.keyboard_binding: dict[str, object] = {}
        self.transport_binding: dict[str, object] = {}
        self.native_input: dict[str, object] = {
            "ready": True,
            "worker_connected": False,
            "display_backend": "stock-labwc",
            "app_uid": 1000,
            "app_gid": 1000,
            "sources": [self.final_source],
            "compositor_pid": 24,
            "compositor_start": 2400,
            "route": "stock-final-keyboard-to-LabWC-libinput",
            "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
            "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
            "input_fds": [{"fd": 7, "inode": 103}],
        }

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Model the arm operation, not actual kernel creation or source admission."""
        if value.get("action") in ("seed_keyboard", "seed_transport"):
            assert not self.leased
            self.requests.append(dict(value))
            kind = "keyboard" if value["action"] == "seed_keyboard" else "transport"
            self.effects.append(kind + "-arm")
            binding: dict[str, object] = {
                "schema": 1,
                "run_id": value["case_id"],
                "image": value["image"],
                "build_id": value["build_id"],
                "container_id": value["container_id"],
                "token": value["token"],
                "home": record(value["pin"])["home"],
                "control": [1, 3, 16384, 0, 0],
                "init": {"start_time_ticks": 100},
            }
            if kind == "keyboard":
                self.keyboard_binding = binding
            else:
                self.transport_binding = binding
            return {"seeded": True, "binding": binding}
        return super().request(value, timeout)

    @override
    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Model independently fixed image/source settings and the owned run token."""
        result = super().inspection(request)
        if self.created_environment:
            return result
        if request.get("keyboard_diagnostic") is True:
            prefix, mode = "GOW_NATIVE_KEYBOARD", "key-menu-once"
        elif request.get("transport_diagnostic") is True:
            prefix, mode = "GOW_NATIVE_TRANSPORT", "stock-eight"
        else:
            return result
        container = record(result["container"])
        config = record(container["Config"])
        config["Env"] = [
            *sequence(config["Env"]),
            prefix + "=" + mode,
            prefix + "_RUN=" + text(request["case_id"]),
            prefix + "_IMAGE=sha256:" + "a" * 64,
            prefix + "_BUILD_ID=" + "e" * 32,
            prefix + "_OWNER=" + text(request["token"]),
        ]
        container["Config"] = config
        result["container"] = container
        return result

    def _keyboard_protocol(
        self, capture: dict[str, object], files: dict[str, object]
    ) -> tuple[dict[str, object], dict[str, object], list[dict[str, object]]]:
        """Supply literal transport fixtures, never fake actual-kernel proof."""
        node = "/dev/input/event78"
        source: dict[str, object] = {
            "node": node,
            "name": "gow-key-menu-fixture",
            "sysname": "input104",
        }
        configuration: dict[str, object] = {
            "stock": "/usr/share/emulationstation/es_input.cfg",
            "start": {"type": "key", "id": 32, "value": 1},
        }
        history: list[dict[str, object]] = []
        phases: list[dict[str, object]] = []
        for index, phase in enumerate(("live", "down", "up", "withdrawn")):
            snapshot: dict[str, object] = {
                "phase": phase,
                "source": source,
                "final": self.final_source,
                "source_live": index < 3,
                "creators": [{"pid": 1, "fd": 8}, {"pid": 23, "fd": 9}]
                + ([{"pid": 30, "fd": 10}] if index < 3 else []),
                "monotonic_ns": (20, 30, 40, 70)[index],
            }
            history.append(snapshot)
            phases.append(
                {
                    "phase": phase,
                    "binding": self.keyboard_binding,
                    "final": self.final_source,
                    "root_observation": snapshot,
                }
            )
        root = self._keyboard_root(source, configuration, history)
        snapshots = [
            dict(
                capture,
                path=name,
                captured_monotonic_ns=timestamp,
                visual_review="pending",
            )
            for name, timestamp in (
                ("frontend-keyboard-before.png", 10),
                ("frontend-keyboard-after-1.png", 50),
                ("frontend-keyboard-after-2.png", 60),
            )
        ]
        for item in snapshots:
            files[text(item["path"])] = files["frontend-ready.png"]
        return (
            {
                "status": "observed",
                "visual_review": "pending",
                "shortcut_transition": "pending-visual-review",
                "expected_transition": "no MAIN MENU to MAIN MENU",
                "configuration": configuration,
                "phases": phases,
                "before": snapshots[0],
                "after": snapshots[1:],
            },
            root,
            snapshots,
        )

    def _keyboard_root(
        self,
        source: dict[str, object],
        configuration: dict[str, object],
        history: list[dict[str, object]],
    ) -> dict[str, object]:
        """Keep independent root receipt protocol separate from the app report."""
        node = source["node"]
        context = ["emulationstation", {"menu": 57}]
        receipt: dict[str, object] = {
            "binding": self.keyboard_binding,
            "focus": {"configuration": configuration},
            "root_phases": history,
            "cleanup": dict.fromkeys(
                (
                    "holder_reaped",
                    "creator_absent",
                    "node_absent",
                    "metadata_absent",
                    "sysname_absent",
                    "mapping_absent",
                    "final_neutral",
                    "same_final",
                ),
                True,
            )
            | {"errors": []},
            "observations": {
                "raw": [[100, 139, 1], [300, 139, 0]],
                "final": [[200, 57, 1], [400, 57, 0]],
                "neutral": True,
                "add": {"action": "add", "node": node, "monotonic_ns": 20},
                "remove": {"action": "remove", "node": node, "monotonic_ns": 65},
                "details_admitted": {
                    "pid": 23,
                    "context": context,
                    "mappings": [[[node, "keyboard"], ["fixture", {"139": "menu"}]]],
                },
                "details_withdrawn": {"pid": 23, "context": context, "mappings": []},
            },
        }
        return {
            "binding": self.keyboard_binding,
            "phase": "withdrawn",
            "source_live": False,
            "source": source,
            "final": self.final_source,
            "receipt": receipt,
        }

    @override
    def _prerequisites(self, action: str) -> dict[str, object]:
        result = super()._prerequisites(action)
        if action == "preflight":
            return result
        credential = record(sequence(result["credentials"])[0])
        result.update(
            display_backend="stock-labwc",
            native_input=self.native_input,
            approved_process_ids=[22, 23, 24],
            credentials=[
                dict(credential, pid=pid, CapBnd="0000000000000000")
                for pid in (22, 23, 24)
            ],
            uinput_actors=[
                {
                    "pid": 23,
                    "parent_pid": 1,
                    "start_time_ticks": 2300,
                    "retained_creator": True,
                    "raw_node_authority": False,
                }
            ],
        )
        if self.damage and self.damage[0] == "raw_node_authority":
            result["uinput_actors"] = [
                dict(
                    record(sequence(result["uinput_actors"])[0]),
                    raw_node_authority=True,
                )
            ]
        return result

    def _consumer_evidence(
        self, files: dict[str, object], capture: dict[str, object]
    ) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
        """Supply distinct transferred records for public coordinator validation."""
        consumers: list[dict[str, object]] = []
        captures = [capture]
        for index, (protocol, context) in enumerate(
            (("wayland", "wayland"), ("x11", "gl_sdl"))
        ):
            name = "retroarch-" + protocol
            log = (name + " observed display checkpoint\n").encode()
            files[name + ".log"] = base64.b64encode(log).decode()
            files[name + ".png"] = files["frontend-ready.png"]
            captures.append(dict(capture, path=name + ".png"))
            consumer: dict[str, object] = {
                "status": "passed",
                "name": name,
                "executable": "/usr/bin/retroarch",
                "argv": [
                    "/usr/bin/retroarch",
                    "--menu",
                    "--verbose",
                    "--config",
                    "/etc/retroarch.cfg",
                    "--appendconfig",
                    "/home/retro/.native-evidence/" + name + ".cfg",
                ],
                "display_protocol": protocol,
                "observed_gl_context": context,
                "process": {
                    "pid": 40 + index,
                    "start": 4000 + index,
                    "uid": 1000,
                    "gid": 1000,
                    "ancestor": 24,
                    "capability_free": True,
                    "no_new_privileges": True,
                },
                "pid_window_join": "not provided by foreign-toplevel protocol",
                "capture": name + ".png",
                "log": name + ".log",
                "cleanup": {
                    "owned_group_terminated": True,
                    "returncode": -15,
                    "natural_game_exit": "not tested",
                },
            }
            if protocol == "x11":
                consumer.update(
                    pid_window_join="authenticated-X11-window",
                    x11_window={
                        "window": 701,
                        "pid": 41,
                        "start": 4001,
                        "active": True,
                        "listener": {
                            "pid": 24,
                            "start": 2400,
                            "uid": 1000,
                            "gid": 1000,
                            "executable": "/usr/bin/labwc",
                            "authentication": "SO_PEERCRED-owned-compositor-listener",
                        },
                    },
                )
                if self.damage and self.damage[0] == "x11_window":
                    consumer["x11_window"] = self.damage[1]
                elif self.damage and self.damage[0].startswith("x11_window_"):
                    window = record(consumer["x11_window"])
                    window[self.damage[0].removeprefix("x11_window_")] = self.damage[1]
                    consumer["x11_window"] = window
                elif self.damage and self.damage[0].startswith("x11_listener_"):
                    window = record(consumer["x11_window"])
                    listener = record(window["listener"])
                    listener[self.damage[0].removeprefix("x11_listener_")] = (
                        self.damage[1]
                    )
                    window["listener"] = listener
                    consumer["x11_window"] = window
                if self.damage and self.damage[0] == "x11_fallback":
                    consumer["observed_gl_context"] = "wayland"
            if self.damage and self.damage[0] in (
                "observed_gl_context",
                "display_protocol",
                "executable",
                "log",
            ):
                consumer[self.damage[0]] = self.damage[1]
            consumers.append(consumer)
        return consumers, captures

    def _damage_frontend_captures(self, captures: list[object]) -> None:
        """Alter transferred capture completeness, dimensions or ordering."""
        if self.damage is None:
            return
        field, value = self.damage
        if field == "missing_return_receipt":
            captures.pop(-1)
        elif field == "return_width":
            captures[-1] = dict(record(captures[-1]), width=value)
        elif field == "capture_order":
            captures[1], captures[2] = captures[2], captures[1]

    def _damage_frontend_evidence(
        self, report: dict[str, object], files: dict[str, object]
    ) -> None:
        """Alter candidate or return proof at the transferred report boundary."""
        if self.damage is None:
            return
        field, value = self.damage
        frontend = record(report["frontend"])
        returned_frontend = record(report["returned_frontend"])
        captures = sequence(report["captures"])
        if field in ("initialization_candidate", "visual_review"):
            frontend[field] = value
            returned_frontend[field] = value
        elif field == "old_initialization_only":
            frontend.pop("initialization_candidate")
            returned_frontend.pop("initialization_candidate")
            frontend["completed_initialization"] = True
            returned_frontend["completed_initialization"] = True
        elif field.startswith("returned_"):
            returned_frontend[field.removeprefix("returned_")] = value
        elif field == "missing_return_capture":
            files.pop("frontend-returned.png")
        elif field == "transport_changed":
            report["transport"] = dict(self.native_input, compositor_pid=99)
        elif field == "unexpected_keyboard":
            report["keyboard_source"] = {}
        elif field == "missing_return_frontend":
            returned_frontend = {}
        self._damage_frontend_captures(captures)
        report.update(
            frontend=frontend, returned_frontend=returned_frontend, captures=captures
        )

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        result = super().evidence(request)
        files = record(result["files"])
        if "frontend-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["frontend-probe.json"])))
        )
        frontend = dict(
            record(report["frontend"]),
            ancestor=24,
            uid=1000,
            gid=1000,
            capability_free=True,
            no_new_privileges=True,
            active_app_id="emulationstation",
            pid_window_join="not provided by foreign-toplevel protocol",
        )
        frontend.pop("completed_initialization")
        frontend.pop("active_window")
        frontend.pop("pinned_final_source_live")
        frontend.update(initialization_candidate=True, visual_review="pending")
        capture = dict(
            record(sequence(report["captures"])[0]),
            mechanism="stock grim/wlr-screencopy",
            width=1280,
            height=720,
            producer_refresh=60,
            native_refresh=0,
        )
        if self.damage and self.damage[0] in ("pid", "active_app_id"):
            frontend[self.damage[0]] = self.damage[1]
        if self.damage and self.damage[0] in ("producer_refresh", "mechanism"):
            capture[self.damage[0]] = self.damage[1]
        consumers, captures = self._consumer_evidence(files, capture)
        returned_frontend = dict(frontend)
        if request.get("keyboard_diagnostic") is True:
            challenge, root, snapshots = self._keyboard_protocol(capture, files)
            captures[1:1] = snapshots
            result["keyboard_source"] = root
            report["keyboard_source"] = challenge
        if self.damage and self.damage[0] == "unexpected_keyboard_root":
            result["keyboard_source"] = {}
        captures.append(dict(capture, path="frontend-returned.png"))
        files["frontend-returned.png"] = files["frontend-ready.png"]
        report.update(
            frontend=frontend,
            returned_frontend=returned_frontend,
            transport=self.native_input,
            captures=captures,
            consumers=consumers,
        )
        self._damage_frontend_evidence(report, files)
        files["frontend-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        result["files"] = files
        return result
