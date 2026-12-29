"""Modeled native session world; never target acceptance evidence."""

import base64
import json

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.validation.container import ENTRYPOINT
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.integration_cases import RECEIVER_CASES, manifest_record
from batocera_gow.runtime.selection import LEGACY_SELECTION
from tests.integration.local.native.observations.legacy_transport_fixtures import (
    legacy_required_hotkeys_fixture,
    legacy_transport_receipts,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
    fixture_rows,
    transport_pin,
)
from tests.integration.local.native.validation.audio.fixtures import (
    FIXTURE_PULSE_SERVER,
    LOBBY_ID,
    observe,
    pulse_response,
    pulse_with_lobby,
)
from tests.integration.local.native.validation.evidence_fixtures import fixture_png
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)
from tests.integration.local.runtime.display.resolution_fixtures import (
    collect_fixture_resolution,
)


class World:
    """A native resource lifecycle, with independent observation/failure knobs."""

    def __init__(self, clock: FakeClock) -> None:
        """Create isolated resource observations driven by the supplied clock."""
        self.clock: FakeClock = clock
        self.image_selection = LEGACY_SELECTION
        self.effects: list[str] = []
        self.requests: list[dict[str, object]] = []
        self.debug: str = "0"
        self.active: dict[str, object] | None = None
        self.created_command: list[str] = []
        self.created_environment: list[str] = []
        self.lobby: bool = False
        self.container: bool = False
        self.running: bool = False
        self.busy: bool = False
        self.health_failure: bool = False
        self.late_contention: bool = False
        self.discovery_loss: bool = False
        self.lost_create: bool = False
        self.late_start: bool = False
        self.bad_isolation: bool = False
        self.withhold_report: bool = False
        self.bad_report: bool = False
        self.missing_receiver: bool = False
        self.capture_loss: bool = False
        self.invalid_compression: bool = False
        self.devices: list[dict[str, object]] = [
            {
                "PathOnHost": "/dev/uinput",
                "PathInContainer": "/dev/uinput",
                "CgroupPermissions": "rwm",
            }
        ]
        self.final_source: dict[str, object] = {
            "source_pid": 23,
            "role": "final",
            "name": "batocera hotkeys",
            "node": "/dev/input/event77",
            "sysname": "input103",
        }
        self.fail_stop: bool = False
        self.fail_collect: bool = False
        self.change_identity: bool = False
        self.leased: bool = False
        self.cleaned: list[str] = []
        self.transport_binding: dict[str, object] = {}
        self.resolution_evidence: tuple[dict[str, object], str] | None = None

    def snapshot(self) -> dict[str, object]:
        """Observe a world, including resources whose create response was lost."""
        if self.discovery_loss and self.leased:
            msg = "Discovery unavailable"
            raise NativeError(msg)
        case = self.active
        lobbies: list[object] = []
        containers: list[object] = []
        if case is not None:
            if self.lobby:
                lobbies.append(
                    {
                        "id": LOBBY_ID,
                        "name": case["case_id"],
                        "profile": "user",
                        "runner": case["runner"],
                        "pin_required": True,
                        "connected": 0,
                    }
                )
            if self.container:
                containers.append(
                    {
                        "id": "e" * 64,
                        "name": "fixture",
                        "owner": case["token"],
                        "image": "sha256:"
                        + ("f" if self.change_identity and self.leased else "a") * 64,
                        "home": [
                            text(case["host_root"])
                            + "/test-runs/"
                            + text(case["case_id"])
                        ],
                        "native": True,
                        "running": self.running,
                        "paused": False,
                    }
                )
        return {
            "health": {
                "wolf_id": "d" * 64,
                "wolf_started": "fixture-start",
                "wolf_running": not self.health_failure
                and not (self.late_contention and self.leased),
                "pulse_socket": True,
                "pulse_audio": observe(
                    pulse_with_lobby()
                    if self.lobby and self.running
                    else pulse_response(FIXTURE_PULSE_SERVER)
                ),
            },
            "session_count": 1
            if self.busy or (self.late_contention and self.leased)
            else 0,
            "lobbies": lobbies,
            "containers": containers,
        }

    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Supply a meaningful effective container, not an echo of inspection args."""
        receiver = text(request["case_id"]).endswith("-receivers")
        home = text(request["host_root"]) + "/test-runs/" + text(request["case_id"])
        environment = [
            "PUID=1000",
            "PGID=1000",
            "LANG=en_US.UTF-8",
            "LC_ALL=en_US.UTF-8",
            "GOW_DEBUG=" + self.debug,
            "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
            "GOW_NATIVE_LEASE=/home/retro/.native-control/lease",
            "GOW_NATIVE_FRONTEND_TIMEOUT=4",
            "GOW_INTEGRATION_MODE=packaged",
            "PULSE_SERVER=" + FIXTURE_PULSE_SERVER,
            "PULSE_SINK=virtual_sink_" + LOBBY_ID,
            "PULSE_SOURCE=virtual_sink_" + LOBBY_ID + ".monitor",
        ]
        if receiver:
            environment.extend(
                [
                    "GOW_INPUT_TRIAL_RESULTS=/home/retro/.native-evidence",
                    "GOW_INPUT_TRIAL_GATE=/home/retro/.native-control/lease",
                    *(
                        (
                            "GOW_NATIVE_TRANSPORT=stock-eight",
                            "GOW_NATIVE_TRANSPORT_RUN=" + text(request["case_id"]),
                            "GOW_NATIVE_TRANSPORT_IMAGE=" + text(request["image"]),
                            "GOW_NATIVE_TRANSPORT_BUILD_ID="
                            + text(request["build_id"]),
                            "GOW_NATIVE_TRANSPORT_OWNER=" + text(request["token"]),
                        )
                        if request.get("display_backend") == "xwayland-openbox"
                        else ()
                    ),
                ]
            )
        if self.created_environment:
            created_keys = {item.partition("=")[0] for item in self.created_environment}
            environment = [
                item
                for item in environment
                if not item.startswith("GOW_")
                and item.partition("=")[0] not in created_keys
            ] + self.created_environment
        return {
            "content_roots": {"roms": "/library", "bios": "/library/bios"},
            "container": {
                "Id": "e" * 64,
                "Image": "sha256:" + "a" * 64,
                "State": {"Running": True},
                "Config": {
                    "Entrypoint": ENTRYPOINT,
                    "Cmd": self.created_command,
                    "Env": environment,
                },
                "HostConfig": {
                    "Privileged": self.bad_isolation,
                    "PidMode": "",
                    "IpcMode": "private",
                    "NetworkMode": "bridge",
                    "ShmSize": 2 * 1024**3,
                    "CapAdd": ["NET_ADMIN", "SYS_NICE", "SYS_PTRACE"],
                    "SecurityOpt": [],
                    "DeviceCgroupRules": ["c 13:* rwm", "c 240:* rwm"],
                    "Devices": self.devices,
                },
                "Mounts": [
                    {
                        "Type": "bind",
                        "Source": source,
                        "Destination": destination,
                        "RW": writable,
                    }
                    for source, destination, writable in [
                        (home, "/home/retro", True),
                        (home + "/udev", "/run/udev", True),
                        ("/library", "/home/retro/userdata/roms", False),
                        ("/library/bios", "/home/retro/userdata/bios", False),
                        (
                            "/var/run/wolf/pulse-socket",
                            "/run/fixture-sockets/pulse-socket",
                            True,
                        ),
                        (
                            text(request["host_root"]) + "/fake-udev",
                            "/usr/bin/fake-udev",
                            True,
                        ),
                    ]
                ],
            },
        }

    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Publish reports only after inspection has opened a permission lease."""
        if self.fail_collect:
            msg = "Evidence transfer failed"
            raise NativeError(msg)
        files: dict[str, object] = {
            "startup.json": base64.b64encode(b'{"uid":1000,"gid":1000}').decode(),
            "integration-manifest.json": base64.b64encode(
                json.dumps(manifest_record(self.image_selection)).encode()
            ).decode(),
        }
        if not self.leased or self.withhold_report:
            return {"files": files}
        receiver = text(request["case_id"]).endswith("-receivers")
        names = list(RECEIVER_CASES) if receiver else ["frontend-ready"]
        captures = [
            {
                "path": name + ".png",
                "mechanism": "authenticated-libX11-XGetImage-stock-Pillow",
            }
            for name in names
        ]
        if receiver:
            rows = [
                {"name": name, "status": "passed", "capture": capture}
                for name, capture in zip(names, captures, strict=True)
            ]
            if self.missing_receiver:
                rows.pop()
            report: dict[str, object] = {
                "status": "passed",
                "cases": rows,
                "not_run_cases": [],
                "cleanup": {"status": "passed"},
                "stock_integrity": {"unchanged": True},
            }
        else:
            report = {
                "status": "passed",
                "frontend": {
                    "pid": 22,
                    "executable": "emulationstation",
                    "active_window": True,
                    "completed_initialization": True,
                    "ready_flag_identity": [1, 2, 1000],
                    "pinned_final_source_live": True,
                },
                "transport": {
                    "ready": True,
                    "worker_connected": True,
                    "app_uid": 1000,
                    "approved_process_ids": [22, 23],
                    "final": self.final_source,
                },
                "captures": captures,
            }
        if not receiver:
            # These host models reach frontend readiness, not a real display.
            # Preserve the maintained collector and private required-file path.
            if self.resolution_evidence is None:
                self.resolution_evidence = collect_fixture_resolution(
                    selection=self.image_selection,
                    mode=ProducerMode(width=1280, height=720, refresh=60),
                    context={
                        "case_id": request["case_id"],
                        "image": request["image"],
                        "build_id": request["build_id"],
                        "display_backend": request["display_backend"],
                        "app_uid": 1000,
                        "frontend_pid": 22,
                        "source": self.final_source,
                        "host_root": request["host_root"],
                    },
                )
            resolution, encoded = self.resolution_evidence
            report["resolution_contract"] = resolution
            files["resolution-contract.json"] = encoded
        name = "transport-probe.json" if receiver else "frontend-probe.json"
        observed: dict[str, object] = {}
        if receiver and request.get("display_backend") == "xwayland-openbox":
            evidence, _ = legacy_transport_receipts(
                binding=self.transport_binding,
                source=self.final_source,
                producer={"width": 1280, "height": 720, "refresh": 60},
                ancestor=1,
            )
            consumer_data = json.dumps(evidence["consumers"]).encode()
            report["native_transport"] = {
                "path": "native-transport-consumers.json",
                "status": fixture_record(evidence["consumers"])["status"],
                "binding": self.transport_binding,
                "bytes": len(consumer_data),
            }
            files["native-transport-consumers.json"] = base64.b64encode(
                consumer_data
            ).decode()
            root = fixture_record(evidence["root"])
            root["bytes_base64"] = base64.b64encode(
                json.dumps(root["receipt"]).encode()
            ).decode()
            observed["transport_root"] = root
        files[name] = base64.b64encode(
            b"not-json" if self.bad_report else json.dumps(report).encode()
        ).decode()
        files["selected.log"] = base64.b64encode(
            b"actual modeled observation\\nauthorization: synthetic-sensitive-marker\\n"
        ).decode()
        if not self.capture_loss:
            for capture in captures:
                files[text(capture["path"])] = base64.b64encode(
                    fixture_png(
                        invalid_compression=self.invalid_compression,
                        width=1280,
                        height=720,
                    )
                ).decode()
        return {"files": files, **observed}

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Apply one bounded request to independent lifecycle state."""
        assert timeout > 0
        self.requests.append(value)
        action = text(value["action"])
        if action in ("preflight", "integrity"):
            return self._prerequisites(action)
        if action == "snapshot":
            return self.snapshot()
        if action == "seed_transport":
            return self._seed_transport(value)
        if action in ("allocate", "create"):
            return self._start(value)
        if action in ("inspect", "collect"):
            observe = self.inspection if action == "inspect" else self.evidence
            return observe(value)
        return self._finish(value)

    def _seed_transport(self, value: dict[str, object]) -> dict[str, object]:
        """Bind a transport seed before the inspection lease is opened."""
        assert not self.leased
        self.transport_binding = {
            "schema": 1,
            "run_id": value["case_id"],
            "image": value["image"],
            "build_id": value["build_id"],
            "container_id": value["container_id"],
            "token": value["token"],
            "home": record(value["pin"])["home"],
            "control": [1, 3, 16384, 0, 0],
            "init": {
                "start_time_ticks": 100,
                "pid_namespace_device": 17,
                "pid_namespace_inode": 18,
                "executable_device": 19,
                "executable_inode": 20,
            },
        }
        return {"seeded": True, "binding": self.transport_binding}

    def _prerequisites(self, action: str) -> dict[str, object]:
        """Return independently modeled host and installed runtime observations."""
        if action == "preflight":
            return {
                "wolf_id": "d" * 64,
                "root_pin": [1, 2, 3, 0],
                "runtime_local": "/run/fixture-sockets",
                "runtime_host": "/var/run/wolf",
                "device_rules": ["c 13:* rwm", "c 240:* rwm"],
            }
        result: dict[str, object] = {
            "inventory": fixture_inventory("/opt/gow-full-x86/runtime.py"),
            "credentials": [
                {
                    "pid": 22,
                    "Uid": "1000 1000 1000 1000",
                    "Gid": "1000 1000 1000 1000",
                    "Groups": "1000",
                    "CapInh": "0000000000000000",
                    "CapPrm": "0000000000000000",
                    "CapEff": "0000000000000000",
                    "CapAmb": "0000000000000000",
                    "NoNewPrivs": "1",
                }
            ],
            "supervisor_pid": 1,
            "effective_seccomp": 2,
            "uinput": [10, 223],
            "approved_process_ids": [22],
            "uinput_actors": [
                {
                    "pid": 22,
                    "parent_pid": 1,
                    "start_time_ticks": 2200,
                    "application_root_pid": 22,
                    "read_write": True,
                }
            ],
            "userdata": {"link": "/home/retro/userdata", "identity": [1, 2, 1000]},
        }
        if (
            self.active is not None
            and text(self.active.get("case_id")).endswith("-receivers")
            and self.active.get("display_backend") == "xwayland-openbox"
        ):
            credentials = fixture_rows(result["credentials"])
            credentials.extend({**credentials[0], "pid": pid} for pid in (8, 23, 25))
            result["credentials"] = credentials
            result["approved_process_ids"] = [8, 22, 23, 25]
            result["uinput_actors"] = [
                {
                    "pid": pid,
                    "parent_pid": 1 if pid == 8 else 8,
                    "start_time_ticks": start,
                    "application_root_pid": 8,
                    "read_write": True,
                }
                for pid, start in ((8, 800), (22, 2200), (23, 2300))
            ]
            result["legacy_required_hotkeys"] = legacy_required_hotkeys_fixture()
            result["legacy_input"] = {
                "pid": 1,
                "sources": [self.final_source],
                "worker_pid": 25,
                "worker": transport_pin(25, 2500),
                "worker_start": 2500,
                "final_source_start": 2300,
                "input_fds": [7],
                "receiver_ancestor": 1,
                "display": ":0",
                "producer": {"width": 1280, "height": 720, "refresh": 60},
            }
        return result

    def _start(self, value: dict[str, object]) -> dict[str, object]:
        """Allocate a fresh owner or model a create response lost after effects."""
        action = text(value["action"])
        self.effects.append(action)
        self.active = value
        if action == "allocate":
            self.leased = False
            self.resolution_evidence = None
            return {"pin": {"home": [1, 2, 3, 1000], "control": [1, 3, 16384, 0, 0]}}
        runner = record(record(value["payload"])["runner"])
        options = record(json.loads(text(runner["base_create_json"])))
        self.created_command = [text(argument) for argument in sequence(options["Cmd"])]
        self.created_environment = [text(item) for item in sequence(runner["env"])]
        self.lobby = True
        self.container = not self.late_start
        self.running = self.container
        if self.lost_create:
            msg = "Lost create response"
            raise NativeError(msg)
        return {"lobby_id": LOBBY_ID}

    def _finish(self, value: dict[str, object]) -> dict[str, object]:
        """Model permission and cleanup effects without weakening absence checks."""
        action = text(value["action"])
        response: dict[str, object] = {"confirmed": True}
        if action == "lease":
            self.effects.append("input")
            self.leased = True
        elif action == "revoke":
            self.effects.append("release")
        elif action == "stop_lobby":
            self.effects.append(action)
            if self.fail_stop:
                msg = "Lobby stop failed"
                raise NativeError(msg)
            self.lobby = False
        elif action == "stop_container":
            self.effects.append(action)
            self.running = False
            # Stock Wolf normally removes the lobby when its runner exits.
            self.lobby = False
        elif action == "remove_container":
            assert not self.running
            self.effects.append(action)
            self.container = False
        elif action == "remove_state":
            assert not self.container
            assert not self.lobby
            assert value["startup_resolved"] is True
            self.effects.append(action)
            self.cleaned.append(text(value["case_id"]))
            self.active = None
            response = {"removed": True}
        else:
            raise AssertionError("Unexpected operation " + action)
        return response
