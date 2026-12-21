"""Model requests and observed ownership at the approved coordinator boundary.

These deterministic observations are host logic fixtures, never native evidence.
The filesystem and delivered-helper tests exercise their real public effects.
"""

import base64
import contextlib
import copy
import dataclasses
import errno
import fcntl
import json
import os
import select
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import zlib
from collections.abc import Callable, Generator, Iterator
from contextlib import closing
from importlib.resources import files
from pathlib import Path, PosixPath
from typing import Self, override
from uuid import uuid4

import pytest

from batocera_gow.builder.inventory import Inventory
from batocera_gow.host import native_matrix, native_remote
from batocera_gow.host.integration_report import public_summary, validate_saved_run
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_integration import (
    ENTRYPOINT,
    Budgets,
    Coordinator,
    NativeCase,
    NativeConfig,
    SSHTransport,
    load_integrity,
    main,
    png_identity,
    read_reproduction_record,
    sanitize,
)
from batocera_gow.host.native_remote import (
    NativeError,
    Operations,
    OwnedState,
    identity,
    record,
    sequence,
    text,
)
from batocera_gow.host.native_request import Exchange, RequestError, exchange
from batocera_gow.host.ssh_config import SettingsError, SSHConfig
from batocera_gow.runtime import (
    input_transport,
    input_worker,
    native_checks,
    native_ordinary,
    resources,
)
from batocera_gow.runtime import native_diagnostics as diagnostics
from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe, execute_probe
from batocera_gow.runtime.integration_cases import (
    RECEIVER_CASES,
    get_case,
    manifest_record,
)
from batocera_gow.runtime.media_catalog import (
    emulator_case,
    emulator_cases,
    load_catalog,
)
from batocera_gow.runtime.mounted_media import ContentRoots
from batocera_gow.runtime.native_diagnostics import DiagnosticError, frontend_ready_flag
from batocera_gow.runtime.native_transport_diagnostic import TRANSPORT_CASES
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .audio_fixtures import (
    FIXTURE_PULSE_SERVER,
    LOBBY_ID,
    observe,
    pulse_idle_fallback,
    pulse_replacing_fallback,
    pulse_response,
    pulse_with_lobby,
)
from .resolution_fixtures import collect_fixture_resolution

MISSING_OBSERVATION = object()
LEGACY_CASES = emulator_cases(LEGACY_SELECTION)
FIXTURES = Path(__file__).with_name("native_executable_fixtures")


def install_fixture_tools(
    root: Path, monkeypatch: pytest.MonkeyPatch, tools: dict[str, str]
) -> None:
    """Copy checked executable bytes and select the test's exact interpreter."""
    interpreter = root / "python3"
    if not interpreter.exists():
        interpreter.symlink_to(sys.executable)
    for command, fixture in tools.items():
        executable = root / command
        shutil.copyfile(FIXTURES / fixture, executable)
        executable.chmod(0o700)
    monkeypatch.setenv("PATH", str(root) + os.pathsep + os.environ.get("PATH", ""))


def alter_observations(
    report: dict[str, object],
    changes: dict[tuple[str, ...], object],
) -> None:
    """Apply explicitly declared fixture damage to independently modeled evidence.

    Args:
        report: Mutable synthetic report, never a native observation.
        changes: Field paths and replacement values. MISSING_OBSERVATION deletes
            a field so absence is distinct from a null or malformed value.
    """
    for path, value in changes.items():
        parent = report
        for key in path[:-1]:
            child = record(parent[key])
            parent[key] = child
            parent = child
        if value is MISSING_OBSERVATION:
            del parent[path[-1]]
        else:
            parent[path[-1]] = value


def fixture_png(
    *, invalid_compression: bool = False, width: int = 1, height: int = 1
) -> bytes:
    """Encode real tiny PNG pixels for transfer validation, not native proof."""

    def chunk(kind: bytes, value: bytes) -> bytes:
        return (
            struct.pack(">I", len(value))
            + kind
            + value
            + struct.pack(">I", zlib.crc32(kind + value) & 0xFFFFFFFF)
        )

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(
            b"IDAT",
            b"invalid zlib stream"
            if invalid_compression
            else zlib.compress((b"\x00" + b"\x12\x34\x56" * width) * height),
        )
        + chunk(b"IEND", b"")
    )


class FakeClock:
    """Advance deadlines without sleeps or wall-clock timing assertions."""

    def __init__(self) -> None:
        """Start the modeled monotonic clock at zero seconds."""
        self.value: float = 0.0

    def now(self) -> float:
        """Return deterministic monotonic seconds."""
        return self.value

    def sleep(self, seconds: float) -> None:
        """Advance exactly the requested finite observation interval."""
        self.value += seconds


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


def fixture_inventory(*paths: str) -> dict[str, object]:
    """Declare synthetic installed paths without content fingerprints."""
    return {
        path: {
            "type": stat.S_IFREG,
            "mode": 0o644,
            "uid": 0,
            "gid": 0,
            "size": 1,
            "link": "",
        }
        for path in paths
    }


def test_retained_review_configuration_never_authorizes_native_effects(
    tmp_path: Path,
) -> None:
    """A roots-free review config cannot become a native execution grant."""
    world = World(FakeClock())
    settings = dataclasses.replace(config(), roots=None, retained_review=True)
    with pytest.raises(NativeError, match="cannot authorize session execution"):
        execute(tmp_path, world, native_config=settings)
    assert world.requests == []


def test_legacy_shipped_mrboom_admission_needs_no_external_media_roots() -> None:
    """Shipped MrBoom is executable without inventing a private media mount."""
    settings = dataclasses.replace(
        matrix_config(), selectors=("mrboom/x11",), roots=None, mrboom_display="x11"
    )
    assert settings.roots is None
    assert settings.selectors == ("mrboom/x11",)
    with pytest.raises(NativeError, match="External media roots"):
        dataclasses.replace(settings, selectors=("xenia/canary",))


class FixtureTransport:
    """Carry modeled native observations through a real finite child and pipes.

    Only transport settlement is actual process evidence. The World still supplies
    synthetic native observations, never native hardware acceptance.
    """

    target_kind = "ssh"
    target = "test-target"
    target_identity = None

    def __init__(self, world: World) -> None:
        """Borrow the independent producer without changing its modeled outcomes."""
        self.world = world
        self.last_exchange: Exchange | None = None

    def observation_command(self) -> list[str]:
        """Run the finite provider wire fixture, which never reports a GPU pass."""
        helper = Path(__file__).with_name("emulator_probe_helpers")
        return [sys.executable, "-S", str(helper / "provider_exchange.py"), "missed"]

    def control_prefix(self) -> bytes:
        """The local fixture executable needs no delivered source bundle."""
        return b""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Publish the complete produced response and observe exit plus both EOFs."""
        self.last_exchange = None
        try:
            result = self.world.request(value, timeout)
            self.last_exchange = exchange(
                [
                    sys.executable,
                    str(FIXTURES / "native_request_child.py"),
                    "echo-result",
                ],
                json.dumps(result).encode(),
                timeout=timeout,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            raise
        received = record(json.loads(self.last_exchange.stdout))
        self.last_exchange = dataclasses.replace(
            self.last_exchange,
            facts={**self.last_exchange.facts, "payload_received": True},
        )
        return received


def config(
    selectors: tuple[str, ...] = ("frontend/full", "transport/lifecycle"),
) -> NativeConfig:
    """Keep finite tiny fake-clock budgets independent of native timing claims."""
    return NativeConfig(
        "sha256:" + "a" * 64,
        "worktree",
        "c" * 64,
        ContentRoots("/library", "/library/bios"),
        fixture_inventory(
            "/opt/gow-full-x86/runtime.py",
            *(
                (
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
                if "nes/fceumm" in selectors
                else ()
            ),
        ),
        "/dev/dri/renderD128",
        "video/x-raw",
        selectors=selectors,
        project_root=Path.cwd(),
        catalog=load_catalog(),
        target_kind="ssh",
        target="test-target",
        target_identity=None,
        budgets=Budgets(
            call=2,
            create=3,
            startup=4,
            scenario=4,
            evidence=3,
            cleanup=4,
            poll=0.5,
            lease=1,
        ),
        image_selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
        build_id="e" * 32,
    )


def execute(
    tmp_path: Path,
    world: World,
    *,
    selectors: tuple[str, ...] = ("frontend/full", "transport/lifecycle"),
    native_config: NativeConfig | None = None,
) -> tuple[Coordinator, dict[str, object]]:
    """Exercise the public coordinator and real artifact publication together."""
    run_id = "1" * 32
    artifacts = Artifacts(tmp_path / "output", run_id)
    coordinator = Coordinator(
        native_config or config(selectors),
        FixtureTransport(world),
        world.clock,
        artifacts,
        run_id,
    )
    try:
        return coordinator, coordinator.run()
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "damage",
    ["required-evidence", "process-settlement", "missing-origin", "typed-probe"],
)
def test_saved_native_case_rejects_changed_retained_evidence(
    tmp_path: Path, damage: str
) -> None:
    """Reopen complete typed transport proof, then refuse damaged original evidence."""
    world = World(FakeClock())
    coordinator, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    path = coordinator.artifacts.path / "report.json"
    assert report["status"] == "passed"
    assert validate_saved_run(path) == report
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == "transport/lifecycle"
    assert row["behavior"] == row["diagnostics"] == "passed"
    assert record(row["process_settlement"])["settled"] is True
    directory = path.parent / str(row["artifact_directory"])
    evidence = record(record(row["evidence"])["files"])
    if damage == "required-evidence":
        (directory / str(evidence["selected.log"])).unlink()
    elif damage == "process-settlement":
        saved = json.loads(path.read_bytes())
        saved["cases"][0]["process_settlement"]["stderr_eof"] = False
        path.write_bytes(json.dumps(saved).encode())
    elif damage == "missing-origin":
        saved = json.loads(path.read_bytes())
        saved["cases"][0]["artifact_directory"] = "missing-original-case"
        path.write_bytes(json.dumps(saved).encode())
    else:
        probe_path = directory / str(evidence["transport-probe.json"])
        probe = json.loads(probe_path.read_bytes())
        probe["stock_integrity"]["unchanged"] = False
        probe_path.write_bytes(json.dumps(probe).encode())
    with pytest.raises(NativeError, match="Retained required integration evidence"):
        validate_saved_run(path)


@pytest.mark.parametrize("debug", ["", "true", " 1", "1\n", "PRIVATE-POLICY"])
def test_native_debug_rejects_invalid_policy_before_effects(debug: str) -> None:
    """Direct native callers cannot defer malformed policy to application launch."""
    world = World(FakeClock())
    with pytest.raises(ValueError, match="GOW_DEBUG must be exactly 0 or 1"):
        dataclasses.replace(config(), debug=debug)
    assert world.requests == []
    assert world.effects == []


def test_native_debug_default_does_not_read_ambient_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing direct callers remain off even in an unrelated debug-on shell."""
    monkeypatch.setenv("GOW_DEBUG", "1")
    assert config().debug == "0"


class DeliveredStartupWorld(World):
    """Observe a failed second case through the delivered helper and real state."""

    def __init__(
        self, root: Path, monkeypatch: pytest.MonkeyPatch, finding: str
    ) -> None:
        """Stage local SSH and Docker adapters for bounded startup observations."""
        super().__init__(FakeClock())
        self.root: Path
        self.finding: str
        self.root, self.finding = root, finding
        self.model: Path = root / "startup-docker.json"
        install_fixture_tools(
            root,
            monkeypatch,
            {"ssh": "ssh_payload.py", "docker": "startup_docker.py"},
        )
        monkeypatch.setenv("STARTUP_DOCKER_STATE", str(self.model))
        helper = files("batocera_gow.host").joinpath("native_remote.py")
        self.transport: SSHTransport = SSHTransport(
            SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
        )

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Keep native outcomes injected; collect actual selected startup evidence."""
        action = value["action"]
        receiver = str(value.get("case_id", "")).endswith("-receivers")
        if action == "collect" and receiver:
            return self.transport.request(value, timeout)
        result = super().request(value, timeout)
        if action == "allocate":
            state = OwnedState(
                self.root,
                text(value["case_id"]),
                text(value["token"]),
                os.getuid() or 1000,
                os.getgid() or 1000,
            )
            return {"pin": state.allocate()}
        if action == "create" and receiver:
            self.model.write_text(
                json.dumps(
                    {
                        "finding": self.finding,
                        "container": {
                            "Id": "e" * 64,
                            "Image": "sha256:" + "a" * 64,
                            "Config": {
                                "Labels": {"io.gow.integration.owner": value["token"]}
                            },
                            "Mounts": [
                                {
                                    "Source": str(
                                        self.root / "test-runs" / text(value["case_id"])
                                    ),
                                    "Destination": "/home/retro",
                                }
                            ],
                            "State": {
                                "Running": True,
                                "Paused": False,
                                "Restarting": False,
                                "Dead": False,
                                "OOMKilled": False,
                                "ExitCode": 0,
                                "Pid": 4100,
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
        elif action == "remove_state":
            OwnedState(
                self.root,
                text(value["case_id"]),
                text(value["token"]),
                os.getuid() or 1000,
                os.getgid() or 1000,
            ).remove(record(value["pin"]))
        return result


@pytest.mark.parametrize(
    "finding",
    [
        "audio",
        "unknown",
        "lookalike",
        "absent",
        "unknown-container",
        "oversize",
        "many-lines",
    ],
)
def test_missing_second_case_startup_retains_only_owned_bounded_attribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, finding: str
) -> None:
    """Frontend success cannot hide a receiver startup failure or invent its cause."""
    world = DeliveredStartupWorld(tmp_path, monkeypatch, finding)
    native_config = dataclasses.replace(config(), host_root=str(tmp_path))
    _, report = execute(tmp_path, world, native_config=native_config)
    rows = [record(row) for row in sequence(report["cases"])]
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    assert rows[0]["status"] == "visual review pending"
    assert rows[1]["status"] in ("failed", "interrupted")
    observations = [record(row) for row in sequence(rows[1]["startup_observations"])]
    assert observations
    observation = record(observations[0]["observation"])
    if finding in ("absent", "unknown-container"):
        assert observation["container"] == (
            "absent" if finding == "absent" else "unknown"
        )
        assert "state" not in observation
    else:
        assert observation["container"] == "present"
        assert record(observation["state"])["pid"] == 4100
        process_evidence = record(observation["processes"])
        assert process_evidence["status"] == "complete"
        assert {
            record(process)["role"] for process in sequence(process_evidence["roles"])
        } == {"supervisor", "input-worker", "runtime-session", "xwayland"}
        logs = record(observation["logs"])
        assert logs["status"] == (
            "truncated" if finding in ("oversize", "many-lines") else "complete"
        )
        assert logs["failure_codes"] == (
            ["runtime-audio-contract"] if finding == "audio" else []
        )
    if finding == "audio":
        assert rows[1]["status"] == "failed"
        assert "Native startup failed: runtime-audio-contract" in sequence(
            rows[1]["errors"]
        )
    checks = [record(row) for row in sequence(report["receiver_checks"])]
    assert len(checks) == 5
    assert all(row["status"] == "not-run" for row in checks)
    assert all(record(row["cleanup"])["state_removed"] is True for row in rows)
    assert world.effects.count("create") == 2
    assert world.effects.count("input") == 1
    creates = [
        index for index, effect in enumerate(world.effects) if effect == "create"
    ]
    assert world.effects.index("remove_state") < creates[1]
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-002-receivers")).exists()
    output = tmp_path / "output" / ("1" * 32)
    saved = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert saved["cases"][1]["startup_observations"] == rows[1]["startup_observations"]
    assert all(
        b"synthetic-private-startup-marker" not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


def test_missing_final_report_keeps_runtime_observations_after_valid_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A startup marker cannot suppress owned failure attribution or invent a pass."""

    class StartedWorld(DeliveredStartupWorld):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if value["action"] == "allocate" and text(value["case_id"]).endswith(
                "-receivers"
            ):
                resources.publish_json(
                    self.root
                    / "test-runs"
                    / text(value["case_id"])
                    / ".native-evidence/startup.json",
                    {"uid": 1000, "gid": 1000},
                )
            return result

    world = StartedWorld(tmp_path, monkeypatch, "unknown")
    native_config = dataclasses.replace(config(), host_root=str(tmp_path))
    _, report = execute(tmp_path, world, native_config=native_config)
    rows = [record(row) for row in sequence(report["cases"])]
    assert rows[0]["status"] == "visual review pending"
    assert rows[1]["status"] in ("failed", "interrupted")
    assert rows[1]["errors"]
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    assert rows[1]["report"] is None
    observations = [record(row) for row in sequence(rows[1]["startup_observations"])]
    assert observations
    assert all(row["phase"] == "receivers:cleanup" for row in observations)
    observation = record(observations[0]["observation"])
    assert observation["container"] == "present"
    assert record(observation["state"])["pid"] == 4100
    assert record(observation["logs"]) == {
        "status": "complete",
        "failure_codes": [],
    }
    processes = record(observation["processes"])
    assert processes["status"] == "complete"
    assert {record(process)["role"] for process in sequence(processes["roles"])} == {
        "supervisor",
        "input-worker",
        "runtime-session",
        "xwayland",
    }
    assert world.effects.count("input") == 1
    assert all(
        record(check)["status"] == "not-run"
        for check in sequence(report["receiver_checks"])
    )
    for row in rows:
        cleanup = record(row["cleanup"])
        assert cleanup["status"] == "passed"
        assert cleanup["lobby_absent"] is True
        assert cleanup["container_absent"] is True
        assert cleanup["state_removed"] is True
    assert not world.container
    assert not world.lobby
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-002-receivers")).exists()
    output = tmp_path / "output" / ("1" * 32)
    assert json.loads(
        (
            output / str(rows[1]["artifact_directory"]) / "receivers-startup.json"
        ).read_bytes()
    ) == {
        "uid": 1000,
        "gid": 1000,
    }
    assert not (
        output / str(rows[1]["artifact_directory"]) / "receivers-transport-probe.json"
    ).exists()
    saved = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert saved["cases"][1]["report"] is None
    assert saved["cases"][1]["startup_observations"] == observations
    assert all(
        b"synthetic-private-startup-marker" not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize("field", ["container", "state", "logs", "processes", "extra"])
def test_unrecognized_startup_fields_cannot_leak_or_open_second_case_input(
    tmp_path: Path, field: str
) -> None:
    """Only the fixed startup schema may enter persisted cross-case evidence."""
    # pragma: allowlist nextline secret
    secret = "synthetic-private-startup-marker"  # noqa: S105  # Privacy-test marker.
    observation: dict[str, object] = {
        "container": "present",
        "state": {
            "running": True,
            "paused": False,
            "restarting": False,
            "dead": False,
            "oom_killed": False,
            "exit_code": 0,
            "pid": 4100,
        },
        "logs": {"status": "complete", "failure_codes": []},
        "processes": {"status": "complete", "roles": []},
    }
    if field == "container":
        observation[field] = secret
    elif field == "state":
        observation[field] = {**record(observation[field]), "error": secret}
    elif field == "logs":
        observation[field] = {"status": "complete", "failure_codes": [secret]}
    elif field == "processes":
        observation[field] = {
            "status": "complete",
            "roles": [{"role": secret, "pid": 4108, "parent_pid": 4100, "uid": 1000}],
        }
    else:
        observation[field] = secret

    class UnrecognizedStartupWorld(World):
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            response = super().evidence(request)
            if text(request["case_id"]).endswith("-receivers"):
                response["startup_observation"] = observation
            return response

    world = UnrecognizedStartupWorld(FakeClock())
    _, report = execute(tmp_path, world)
    rows = [record(row) for row in sequence(report["cases"])]
    assert rows[0]["status"] == "visual review pending"
    assert rows[1]["status"] == "failed"
    assert rows[1]["startup_observations"] == []
    assert report["status"] == "failed"
    assert world.effects.count("input") == 1
    assert all(record(row["cleanup"])["state_removed"] is True for row in rows)
    output = tmp_path / "output" / ("1" * 32)
    assert all(
        secret.encode() not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


class DeliveredCleanupWorld(World):
    """Run discovery/cleanup through the real helper and local Docker transport."""

    def __init__(
        self,
        root: Path,
        monkeypatch: pytest.MonkeyPatch,
        *,
        race: str,
        fault: str = "",
    ) -> None:
        """Stage real owned-state cleanup with controlled local Docker races."""
        super().__init__(FakeClock())
        self.root: Path = root
        self.model: Path = root / "docker-state.json"
        self.runtime_local = str(
            Path(FIXTURE_PULSE_SERVER.removeprefix("unix:")).parent
        )
        self.race: str = race
        self.fault: str = fault
        self.teardown: bool = False
        install_fixture_tools(
            root,
            monkeypatch,
            {
                "ssh": "ssh_payload.py",
                "docker": "cleanup_docker.py",
                "curl": "cleanup_curl.py",
            },
        )
        monkeypatch.setenv("CLEANUP_DOCKER_STATE", str(self.model))
        descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            with socket.socket(socket.AF_UNIX) as pulse:
                pulse.bind(f"/proc/self/fd/{descriptor}/pulse-socket")
        finally:
            os.close(descriptor)
        helper = files("batocera_gow.host").joinpath("native_remote.py")
        self.transport: SSHTransport = SSHTransport(
            SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
        )

    def saved_model(self) -> dict[str, object]:
        """Read externally visible resource state, not command-string assertions."""
        return record(json.loads(self.model.read_text(encoding="utf-8")))

    def delivered(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Execute the unchanged isolated payload against only owned local files."""
        request = {
            **value,
            "uid": os.getuid() or 1000,
            "gid": os.getgid() or 1000,
            "root_pin": identity(self.root.stat()),
        }
        return self.transport.request(request, timeout)

    @override
    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Read the same effective container that the delivered helper discovers."""
        model = self.saved_model()
        return {
            "content_roots": model["content_roots"],
            "container": record(model["containers"])[text(request["container_id"])],
        }

    def stage_docker(self, request: dict[str, object], lobby: object) -> None:
        """Stage the running app, its selected Pulse socket and the protected pair."""
        inspection = super().inspection(request)
        container = record(inspection["container"])
        (mount,) = (
            mount
            for mount in fixture_rows(container["Mounts"])
            if mount["Destination"] == FIXTURE_PULSE_SERVER.removeprefix("unix:")
        )
        mount["Source"] = str(self.root / "pulse-socket")
        container.update(
            Name="/owned-native",
            Image=request["image"],
            Config={
                **record(container["Config"]),
                "Labels": {"io.gow.integration.owner": request["token"]},
            },
            State={"Running": self.running, "Paused": False},
        )
        identifier = text(container["Id"])
        model = {
            "race": self.race,
            "fault": self.fault,
            "unknown": False,
            "absence_ready": False,
            "scenario": False,
            "effects": [],
            "container_id": identifier,
            "content_roots": inspection["content_roots"],
            "lobby": {
                "id": lobby,
                "name": request["case_id"],
                "started_by_profile_id": request["profile"],
                "pin_required": True,
                "connected_sessions": [],
                "runner": request["runner"],
            },
            "pulse": pulse_response(FIXTURE_PULSE_SERVER),
            "pulse_live": pulse_with_lobby(),
            "wolf": {
                "Id": "d" * 64,
                "Name": "/wolf",
                "Image": "sha256:" + "d" * 64,
                "Config": {
                    "Labels": {},
                    "Env": ["XDG_RUNTIME_DIR=" + self.runtime_local],
                },
                "State": {
                    "Running": True,
                    "Paused": False,
                    "StartedAt": "fixture-start",
                },
                "Mounts": [
                    {
                        "Type": "bind",
                        "Source": str(self.root),
                        "Destination": self.runtime_local,
                    }
                ],
            },
            "containers": {
                identifier: container,
                "f" * 64: {
                    "Id": "f" * 64,
                    "Name": "/unrelated-stopped",
                    "Image": "sha256:" + "f" * 64,
                    "Config": {"Labels": {}},
                    "Mounts": [],
                    "State": {"Running": False, "Paused": False},
                },
            },
        }
        self.model.write_text(json.dumps(model), encoding="utf-8")

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Deliver real discovery and cleanup around modeled probe observations."""
        action = value["action"]
        if action == "allocate":
            super().request(value, timeout)
            return self.delivered(value, timeout)
        if action == "snapshot" and (
            self.teardown or (self.race == "snapshot" and self.model.exists())
        ):
            return self.delivered(value, timeout)
        if action in ("stop_container", "remove_container", "remove_state"):
            self.effects.append(text(action))
            result = self.delivered(value, timeout)
            if action == "remove_state":
                self.cleaned.append(text(value["case_id"]))
                self.active: dict[str, object] | None = None
            return result
        result = super().request(value, timeout)
        if action == "preflight":
            result.update(runtime_host=str(self.root), runtime_local=self.runtime_local)
        elif action == "create":
            self.stage_docker(value, result["lobby_id"])
        elif action == "lease" and self.race == "snapshot":
            model = self.saved_model()
            model["scenario"] = True
            self.model.write_text(json.dumps(model), encoding="utf-8")
        elif action == "stop_lobby":
            self.teardown = True
            model = self.saved_model()
            model["lobby"] = None
            self.model.write_text(json.dumps(model), encoding="utf-8")
        return result


def test_bound_owned_disappearance_during_snapshot_preserves_normal_completion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A complete partial inspect plus exact owned absence is not discovery loss."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot")
    coordinator, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    assert coordinator.interrupted is None
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "visual review pending"
    assert record(row["cleanup"])["known_container_id"] == "e" * 64
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.count("input") == 1
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-001-frontend")).exists()
    model = world.saved_model()
    assert model["absence_ready"] is True
    assert set(record(model["containers"])) == {"f" * 64}
    assert record(record(model["containers"])["f" * 64])["Name"] == "/unrelated-stopped"
    assert model["effects"] == []


class CompletedLeaseWorld(DeliveredCleanupWorld):
    """Join a real child's normal exit to modeled exact-container withdrawal."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Bind the public helper to one observable child and exact lease model."""
        super().__init__(root, monkeypatch, race="none")
        self.lease_count = 0
        self.completed = False
        self.withhold_report = True
        self.exit_code: int | None = None
        self.completed_renewal: dict[str, object] = {}
        self.child_pid: int | None = None
        self.child_start: int | None = None
        self.child_reaped: bool = False

    def complete_child(self) -> None:
        """Observe a real ready PID/start and reap its ordinary zero exit."""
        fixture = (
            Path(__file__).parent / "native_executable_fixtures/completed_child.py"
        )
        with subprocess.Popen(  # noqa: S603 - fixed sibling fixture under the selected Python; no shell.
            [sys.executable, str(fixture)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as child:
            assert child.stdin is not None
            assert child.stdout is not None
            assert child.stdout.readline() == "ready\n"
            self.child_pid = child.pid
            self.child_start = int(
                Path(f"/proc/{child.pid}/stat")
                .read_text(encoding="utf-8")
                .rsplit(") ", 1)[1]
                .split()[19]
            )
            assert child.poll() is None
            child.communicate("complete\n", timeout=2)
            self.exit_code = child.returncode
        self.child_reaped = not Path(f"/proc/{child.pid}").exists()
        assert self.exit_code == 0
        assert self.child_reaped

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "lease":
            self.lease_count += 1
            if self.lease_count == 2:
                # External Docker/probe observations remain modeled.
                self.complete_child()
                model = self.saved_model()
                containers = record(model["containers"])
                containers.pop("e" * 64)
                model["race"] = "completed-lease"
                model["containers"] = containers
                self.model.write_text(json.dumps(model), encoding="utf-8")
                self.container = self.running = False
                self.completed = True
                self.withhold_report = self.fault == "lease-missing-report"
                self.bad_report = self.fault == "lease-bad-report"
                lease = (
                    self.root
                    / "test-runs"
                    / text(value["case_id"])
                    / ".native-control/lease"
                )
                lease.write_text('{"expires":9999999999}', encoding="utf-8")
                request = dict(value)
                if self.fault == "lease-startup-unresolved":
                    request["startup_resolved"] = False
                elif self.fault == "lease-changed-pin":
                    pin = dict(record(value["pin"]))
                    pin["home"] = [0, 0]
                    request["pin"] = pin
                result: dict[str, object] = self.delivered(request, timeout)
                self.completed_renewal = result
                assert not (
                    self.root
                    / "test-runs"
                    / text(value["case_id"])
                    / ".native-control/lease"
                ).exists()
                if self.fault == "lease-integer-completion":
                    result = {"confirmed": True, "completed": 1}
                elif self.fault == "lease-ambiguous-authority":
                    result = {"confirmed": True, "completed": True}
                return result
        return super().request(value, timeout)

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Keep valid failed application reports distinct from missing reports."""
        result = super().evidence(request)
        files = record(result["files"])
        if self.fault == "lease-failed-report" and "frontend-probe.json" in files:
            report = record(
                json.loads(base64.b64decode(text(files["frontend-probe.json"])))
            )
            report["status"] = "failed"
            files["frontend-probe.json"] = base64.b64encode(
                json.dumps(report).encode()
            ).decode()
        result["files"] = files
        return result


def test_completed_owned_child_during_lease_collects_final_report_without_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Natural exact-owner loss needs final evidence, not a failed renewal."""
    world = CompletedLeaseWorld(tmp_path, monkeypatch)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    assert world.completed
    assert world.exit_code == 0
    assert world.child_pid is not None
    assert world.child_start is not None
    assert world.child_reaped
    assert world.lease_count == 2
    assert world.effects.count("input") == 1
    assert world.effects.count("release") == 1
    assert report["cleanup_complete"] is True
    assert world.completed_renewal == {"confirmed": False, "completed": True}


@pytest.mark.parametrize(
    "fault",
    [
        "lease-missing-report",
        "lease-bad-report",
        "lease-daemon-error",
        "lease-foreign-id",
        "lease-extra-error",
        "lease-exit-two",
        "lease-malformed-output",
        "lease-failed-report",
        "lease-startup-unresolved",
        "lease-changed-pin",
        "lease-still-present",
        "lease-integer-completion",
        "lease-ambiguous-authority",
        "query-failed",
        "query-prefix",
        "query-foreign",
        "query-duplicate",
    ],
)
def test_completed_lease_never_hides_missing_proof_or_docker_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Exact natural withdrawal cannot waive reports or unknown/auth failures."""
    world = CompletedLeaseWorld(tmp_path, monkeypatch)
    world.fault = fault
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "failed"
    assert world.completed
    assert world.exit_code == 0
    assert world.effects.count("input") == 1
    assert world.effects.count("release") == 1
    assert report["cleanup_complete"] is (not fault.startswith("query-"))


@pytest.mark.parametrize(
    "fault",
    [
        "foreign-missing",
        "unknown-missing",
        "prefix-missing",
        "extra-error",
        "duplicate-error",
        "unrelated-error",
        "exit-two",
        "duplicate-row",
        "missing-row",
        "extra-row",
        "owned-row",
        "malformed-json",
        "nonlist-json",
        "empty-json",
        "success-missing-row",
        "incomplete-state",
        "still-present",
        "query-failed",
        "query-malformed",
        "query-prefix",
        "query-foreign",
        "query-duplicate",
    ],
)
def test_snapshot_disappearance_never_hides_unknown_or_incomplete_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Partial/error/foreign observations interrupt before a later input or case."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot", fault=fault)
    coordinator, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(config(), host_root=str(tmp_path)),
    )
    cleanup_blocked = fault == "incomplete-state" or fault.startswith("query-")
    expected_status = "failed" if cleanup_blocked else "interrupted"
    assert report["cleanup_complete"] is not cleanup_blocked
    assert report["status"] == expected_status
    assert coordinator.interrupted is not None
    rows = [record(row) for row in sequence(report["cases"])]
    assert rows[0]["status"] == expected_status
    assert rows[1]["status"] == "not-run"
    assert world.effects.count("input") == 1
    assert world.effects.count("create") == 1
    if fault != "foreign-missing":
        assert "f" * 64 in record(world.saved_model()["containers"])
    output = tmp_path / "output" / ("1" * 32)
    assert all(
        b"private daemon failure" not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize("fault", ["paused-foreign", "running-foreign"])
def test_complete_discovery_preserves_unrelated_family_activity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Known unrelated activity is not an ownership collision or idle-only gate."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot", fault=fault)
    coordinator, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    assert coordinator.interrupted is None
    assert world.effects.count("input") == 1
    model = world.saved_model()
    assert set(record(model["containers"])) == {"f" * 64}
    assert model["effects"] == []


@pytest.mark.parametrize(
    "binding", ["no-case", "unobserved", "owner", "image", "home", "marker", "pin"]
)
def test_snapshot_reconciliation_requires_independently_bound_owned_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, binding: str
) -> None:
    """Neither preflight nor an unbound/changed capability can classify absence."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race="snapshot")
    native_config = dataclasses.replace(
        config(("frontend/full",)), host_root=str(tmp_path)
    )
    with closing(Artifacts(tmp_path / "output", "1" * 32)) as artifacts:
        coordinator = Coordinator(
            native_config, world, world.clock, artifacts, "1" * 32
        )
        coordinator.wolf_id = "d" * 64
        coordinator.active_definition = get_case("frontend/full")
        case = coordinator.make_case("frontend")
        deadline = world.clock.now() + 2
        case.pin = record(coordinator.call("allocate", deadline, case)["pin"])
        case.create_dispatched = True
        coordinator.call("create", deadline, case, payload=case.payload)
        model = world.saved_model()
        if binding in ("owner", "image", "home"):
            if binding == "owner":
                change: tuple[str, ...] = (
                    "Config",
                    "Labels",
                    "io.gow.integration.owner",
                )
                value = "foreign"
            elif binding == "image":
                change, value = ("Image",), "sha256:" + "f" * 64
            else:
                change, value = ("Mounts",), "foreign"
            alter_observations(
                model,
                {
                    ("containers", "e" * 64, *change): [
                        {"Destination": "/home/retro", "Source": "/foreign/home"}
                    ]
                    if binding == "home"
                    else value
                },
            )
            world.model.write_text(json.dumps(model), encoding="utf-8")
            with pytest.raises((NativeError, InterruptedError)):
                coordinator.discover(deadline, case)
            assert case.container_id is None
        elif binding != "unobserved":
            coordinator.discover(deadline, case)
            assert case.container_id == "e" * 64
            assert case.startup_resolved is True
        if binding == "marker":
            (tmp_path / "test-runs" / case.case_id / ".native-owner").write_text(
                "foreign", encoding="utf-8"
            )
        elif binding == "pin":
            case.pin["home"] = [0, 0, 0, 1000]
        model["scenario"] = True
        world.model.write_text(json.dumps(model), encoding="utf-8")
        with pytest.raises((NativeError, InterruptedError)):
            coordinator.discover(deadline, None if binding == "no-case" else case)
        assert "input" not in world.effects
        assert "f" * 64 in record(world.saved_model()["containers"])
        assert (tmp_path / "test-runs" / case.case_id).is_dir()


@pytest.mark.parametrize(
    ("race", "operation"),
    [
        ("before-query", "stop_container"),
        ("inspect", "stop_container"),
        ("stop", "stop_container"),
        ("rm", "remove_container"),
    ],
)
def test_automatic_owned_removal_is_confirmed_without_false_cleanup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, race: str, operation: str
) -> None:
    """Wolf removal may win before inspect, during stop or during explicit removal."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race=race)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), host_root=str(tmp_path)
        ),
    )
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["container_absent"] is True
    assert cleanup["lobby_absent"] is True
    assert cleanup["state_removed"] is True
    attempt = next(
        record(value)
        for value in sequence(cleanup["attempts"])
        if record(value)["operation"] == operation
    )
    assert attempt["already_absent"] is True
    assert not (tmp_path / "test-runs" / ("1" * 32 + "-001-frontend")).exists()
    model = world.saved_model()
    assert set(record(model["containers"])) == {"f" * 64}
    assert all(
        record(effect)["id"] == "e" * 64 for effect in sequence(model["effects"])
    )
    assert world.effects.count("create") == 1


@pytest.mark.parametrize(
    ("race", "fault"),
    [
        ("none", "stop-failed"),
        ("none", "rm-failed"),
        ("none", "malformed-inspect"),
        ("none", "inspect-failed"),
        ("none", "changed-owner"),
        ("none", "changed-image"),
        ("none", "changed-home"),
        ("stop", "query-failed"),
        ("stop", "query-malformed"),
        ("stop", "query-prefix"),
        ("stop", "query-foreign"),
        ("stop", "query-duplicate"),
        ("none", "global-inspect"),
    ],
)
def test_failed_or_unknown_owned_absence_retains_state_and_stops_later_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, race: str, fault: str
) -> None:
    """Errors, partial IDs and incomplete global discovery never authorize deletion."""
    world = DeliveredCleanupWorld(tmp_path, monkeypatch, race=race, fault=fault)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(config(), host_root=str(tmp_path)),
    )
    assert report["status"] == "failed"
    rows = [record(value) for value in sequence(report["cases"])]
    cleanup = record(rows[0]["cleanup"])
    assert cleanup["status"] == "incomplete"
    assert cleanup["state_removed"] is False
    assert rows[1]["status"] == "not-run"
    assert world.effects.count("create") == 1
    assert "remove_state" not in world.effects
    assert (tmp_path / "test-runs" / ("1" * 32 + "-001-frontend")).is_dir()
    assert not any(
        record(attempt).get("already_absent") is True
        for attempt in sequence(cleanup["attempts"])
    )
    model = world.saved_model()
    if fault != "global-inspect":
        assert "f" * 64 in record(model["containers"])
    assert all(
        record(effect)["id"] == "e" * 64 for effect in sequence(model["effects"])
    )
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["cases"][0]["cleanup"] == cleanup


def native_init_fixture_command(fault: str) -> tuple[str | None, list[str]]:
    """Select the saved v44 command or an independently modeled command control."""
    identifier = {
        "receiver": "receivers/stock_context_pointer_button",
        "transport": "transport/lifecycle",
        "emulator": "duckstation/opengl",
        "unknown-case": "frontend/unknown",
        "wrong-adapter": "system/packaged-runtime",
    }.get(fault, "frontend/full")
    if fault in ("raw-frontend", "raw-for-canonical", "null-case"):
        return (
            identifier if fault == "raw-for-canonical" else None,
            ["/opt/gow-full-x86/frontend.sh"],
        )
    command = [
        "/usr/bin/python3",
        "/opt/gow-full-x86/integration.py",
        "run",
        "frontend/display" if fault == "wrong-case" else identifier,
        "--manifest-version",
        "2" if fault == "wrong-manifest" else "1",
    ]
    if fault == "extra-argument":
        command.append("--extra")
    return None if fault == "unbound-dispatcher" else identifier, command


def write_native_init_fixture_command(path: Path, command: list[str]) -> None:
    """Model the v44 init argv while keeping live kernel identity independent."""
    arguments = ["python3", "/opt/gow-full-x86/runtime.py", "entrypoint", *command]
    path.write_bytes(b"\0".join(os.fsencode(value) for value in arguments) + b"\0")


def damage_native_init_before_inspection(
    fault: str,
    container: dict[str, object],
    labels: dict[str, object],
    command_file: Path,
) -> None:
    """Change one independently observed Docker/source/argv prerequisite."""
    if fault == "entrypoint":
        effective = record(container["Config"])
        effective["Entrypoint"] = ["/foreign/entrypoint"]
        container["Config"] = effective
    elif fault == "pid-mode":
        container["HostConfig"] = {"Privileged": False, "PidMode": "host"}
    elif fault == "privileged":
        container["HostConfig"] = {"Privileged": True, "PidMode": "private"}
    elif fault == "build-id":
        labels["io.gow.full-x86.build-id"] = "f" * 32
    elif fault == "command":
        command_file.write_bytes(b"python3\0/foreign/runtime.py\0entrypoint\0")
    elif fault == "wrong-proc-case":
        command_file.write_bytes(
            command_file.read_bytes().replace(b"frontend/full", b"frontend/display")
        )


def damage_native_init_during_inspection(
    fault: str,
    container: dict[str, object],
    labels: dict[str, object],
    child: subprocess.Popen[bytes],
) -> None:
    """Change identity after the reader received a valid real-process binding."""
    if fault == "exit":
        child.terminate()
        child.wait(timeout=5)
    elif fault == "replacement":
        observed_state = record(container["State"])
        observed_state["Pid"] = child.pid + 1
        container["State"] = observed_state
    elif fault == "post-build-id":
        labels["io.gow.full-x86.build-id"] = "f" * 32


@pytest.fixture
def owned_idle_child() -> Iterator[subprocess.Popen[bytes]]:
    """Own the idle child before any proc-observation setup can fail."""
    child = subprocess.Popen(  # noqa: S603 - exact owned idle fixture.
        [sys.executable, str(FIXTURES / "sleep_child.py")],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        yield child
    finally:
        RuntimeFiles.close_child(child)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "raw-frontend",
        "receiver",
        "transport",
        "emulator",
        "raw-for-canonical",
        "null-case",
        "unbound-dispatcher",
        "unknown-case",
        "wrong-case",
        "wrong-proc-case",
        "wrong-manifest",
        "extra-argument",
        "wrong-adapter",
        "wrong-transport-role",
        "entrypoint",
        "pid-mode",
        "privileged",
        "build-id",
        "command",
        "exit",
        "replacement",
        "post-build-id",
        "reader-failure",
    ],
)
def test_native_host_inspection_binds_real_init_lifetime_and_namespace(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    owned_idle_child: subprocess.Popen[bytes],
) -> None:
    """Synthetic Docker/source observations bind a real child pidfd/ns/executable."""
    child = owned_idle_child
    command_file = tmp_path / "init-command"
    canonical_id, command = native_init_fixture_command(fault)
    write_native_init_fixture_command(command_file, command)
    real_path = Path

    class InitPath(PosixPath):
        """Control only argv observation; all numeric kernel identities stay real."""

        @override
        def __truediv__(self, key: str | os.PathLike[str]) -> Self:
            path = super().__truediv__(key)
            if path == real_path(f"/proc/{child.pid}/cmdline"):
                return type(self)(command_file)
            return path

    image_id, container_id = "sha256:" + "a" * 64, "b" * 64
    labels: dict[str, object] = {
        "org.opencontainers.image.revision": "worktree",
        "io.gow.full-x86.input.sha256": "d" * 64,
        "org.opencontainers.image.version": "44",
        "io.gow.full-x86.cpu-variant": "v3",
        "io.gow.full-x86.display-backend": "stock-labwc",
        "io.gow.full-x86.experimental": "true",
        "io.gow.full-x86.source.kind": "worktree",
        "io.gow.full-x86.build-id": "c" * 32,
    }
    home = tmp_path / "test-runs" / ("e" * 32)
    container: dict[str, object] = {
        "Id": container_id,
        "Image": image_id,
        "Config": {
            "Entrypoint": ENTRYPOINT,
            "Cmd": command,
            "Labels": {"io.gow.integration.owner": "fixture-owner"},
        },
        "HostConfig": {"Privileged": False, "PidMode": "private"},
        "State": {"Pid": child.pid, "Running": True},
        "Mounts": [{"Destination": "/home/retro", "Source": str(home)}],
    }

    class InitOperations(Operations):
        """Replace only Docker transport with explicit independent observations."""

        @override
        def docker(self, *argv: str) -> str:
            if argv == ("inspect", container_id):
                return json.dumps([container])
            assert argv == ("image", "inspect", image_id)
            return json.dumps(
                [
                    {
                        "Id": image_id,
                        "Config": {
                            "Labels": labels,
                            "Entrypoint": ENTRYPOINT,
                            "Cmd": ["/opt/gow-full-x86/frontend.sh"],
                        },
                    }
                ]
            )

        @override
        def command(self, argv: list[str], data: str | None = None) -> str:
            assert argv[:4] == ["docker", "exec", "-i", container_id]
            assert data is not None
            binding = record(record(json.loads(data))["native_init"])
            proc = real_path(f"/proc/{child.pid}")
            namespace = (proc / "ns/pid").stat()
            executable = (proc / "exe").stat()
            stat_fields = (proc / "stat").read_text(encoding="ascii").rsplit(") ", 1)
            assert binding["start_time_ticks"] == int(stat_fields[1].split()[19])
            assert binding["pid_namespace_device"] == namespace.st_dev
            assert binding["pid_namespace_inode"] == namespace.st_ino
            assert binding["executable_device"] == executable.st_dev
            assert binding["executable_inode"] == executable.st_ino
            damage_native_init_during_inspection(fault, container, labels, child)
            if fault == "reader-failure":
                return json.dumps(
                    {"ok": False, "inspection_failure": {"code": "native-app-ancestry"}}
                )
            return json.dumps({"ok": True, "result": {"authenticated": True}})

    request: dict[str, object] = {
        "timeout": 5,
        "wolf_container": "fixture-only",
        "api_socket": "/fixture-only",
        "image": image_id,
        "container_id": container_id,
        "source": "worktree",
        "build_id": labels["io.gow.full-x86.build-id"],
        "stock_sha256": "d" * 64,
        "release": "44",
        "cpu_variant": "v3",
        "display_backend": "stock-labwc",
        "uid": 1000,
        "gid": 1000,
        "host_root": str(tmp_path),
        "case_id": "e" * 32,
        "transport_diagnostic": fault
        in (
            "receiver",
            "transport",
            "wrong-transport-role",
        ),
        "token": "fixture-owner",
    }
    if canonical_id is not None or fault == "null-case":
        request["canonical_id"] = canonical_id
    damage_native_init_before_inspection(fault, container, labels, command_file)
    monkeypatch.setattr(native_remote, "Path", InitPath)
    operation = InitOperations(request)
    if fault in {"none", "raw-frontend", "receiver", "transport", "emulator"}:
        assert operation.docker_inspect_runtime() == {"authenticated": True}
    else:
        with pytest.raises(NativeError):
            operation.docker_inspect_runtime()


class RuntimeFiles:
    """Real proc/package files with controlled kernel metadata and live handles."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Create proc-style files with controlled device and pidfd observations."""
        self.root: Path = root
        self.monkeypatch = monkeypatch
        self.status: dict[str, object] = {
            "pid": 1,
            "app_uid": 1000,
            "approved_process_ids": [22, 23],
        }
        self.init_identity: dict[str, object] | None = None
        self.dead: set[int] = set()
        self.writers: list[int] = []
        self.children: dict[int, subprocess.Popen[bytes]] = {}
        self.before_pin: Callable[[int], None] | None = None
        self.late_processes: list[int] = []
        self.final_relative: list[int] = [0, 1, 8]
        devices: dict[Path, os.stat_result] = {
            root / "dev/uinput": os.stat_result(
                (stat.S_IFCHR | 0o660, 5, 1, 1, 0, 0, 0, 0, 0, 0),
                {"st_rdev": os.makedev(10, 223)},
            )
        }
        self.devices = devices
        kernel_pidfd_open = os.pidfd_open
        (root / "opt/gow-full-x86").mkdir(parents=True)
        (root / "home/retro/userdata").mkdir(parents=True)
        (root / "userdata").symlink_to("/home/retro/userdata")
        (root / "run").mkdir()
        (root / "proc/self").mkdir(parents=True)
        (root / "proc/self/status").write_text("Seccomp:\t2\n", encoding="utf-8")
        source = b"packaged runtime fixture\n"
        (root / "opt/gow-full-x86/runtime.py").write_bytes(source)
        runtime_info = (root / "opt/gow-full-x86/runtime.py").stat()
        self.inventory: dict[str, object] = {
            "/opt/gow-full-x86/runtime.py": {
                "type": stat.S_IFREG,
                "mode": stat.S_IMODE(runtime_info.st_mode),
                # Match the container-root ownership modeled by ObservedPath.stat.
                "uid": 0,
                "gid": runtime_info.st_gid,
                "size": runtime_info.st_size,
                "link": "",
            }
        }
        self.process(7, 1, [1000], "/opt/gow-full-x86/input_worker.py")
        self.process(
            22,
            1,
            [0, 1000],
            "/opt/gow-full-x86/runtime.py",
            action="session",
        )
        self.process(
            23, 22, [0, 1000], "batocera_gow.runtime.diagnostics.transport_probe"
        )
        self.publish()

        def pidfd_open(pid: int, flags: int = 0) -> int:
            if self.before_pin is not None:
                self.before_pin(pid)
            if pid in self.children:
                return kernel_pidfd_open(self.children[pid].pid, flags)
            if not (root / "proc" / str(pid)).is_dir():
                raise ProcessLookupError(pid)
            reader, writer = os.pipe()
            self.writers.append(writer)
            if pid in self.dead:
                os.write(writer, b"exited")
            return reader

        self._install_paths(monkeypatch)
        monkeypatch.setattr(os, "pidfd_open", pidfd_open)

    def _install_paths(self, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: C901 - filesystem discovery must preserve independent kernel and late-process observations.
        """Select the existing proc filesystem seam with typed live enumeration."""
        root, devices, late_processes = self.root, self.devices, self.late_processes

        class ObservedPath(PosixPath):
            """Supply device/owner observations unavailable to unprivileged hosts."""

            def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
                if self in devices:
                    return devices[self]
                info = super().stat(follow_symlinks=follow_symlinks)
                return os.stat_result(
                    (
                        info.st_mode & ~0o022 if self in root.parents else info.st_mode,
                        info.st_ino,
                        info.st_dev,
                        info.st_nlink,
                        0,
                        info.st_gid,
                        info.st_size,
                        info.st_atime,
                        info.st_mtime,
                        info.st_ctime,
                    )
                )

            def lstat(self) -> os.stat_result:
                """Keep root ownership modeling at the non-following syscall seam."""
                return self.stat(follow_symlinks=False)

            def iterdir(self) -> Generator[Self, None, None]:
                """Include a child born while this proc enumeration is underway."""
                seen: set[str] = set()
                for path in super().iterdir():
                    seen.add(path.name)
                    yield path
                if self == root / "proc":
                    for pid in late_processes:
                        if str(pid) not in seen:
                            yield self / str(pid)

        def observed_path(name: str) -> Path:
            path = Path(name)
            return ObservedPath(
                path if path.is_relative_to(root) else root / name.lstrip("/")
            )

        self.path = observed_path
        monkeypatch.setattr(diagnostics, "Path", observed_path)
        monkeypatch.setattr(native_ordinary, "Path", observed_path)
        monkeypatch.setattr(
            diagnostics, "ORDINARY_ROOT", observed_path("/run/gow-full-x86-native")
        )

        def load_route(node: str | None) -> dict[str, object] | None:
            return native_ordinary.load_route(
                node, root=observed_path("/run/gow-full-x86-native")
            )

        monkeypatch.setattr(diagnostics, "load_route", load_route)
        original_open = os.open

        def observed_open(
            path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
            flags: int,
            mode: int = 0o777,
            *,
            dir_fd: int | None = None,
        ) -> int:
            if isinstance(path, str) and path.startswith("/dev/input/"):
                path = observed_path(path)
            return original_open(path=path, flags=flags, mode=mode, dir_fd=dir_fd)

        monkeypatch.setattr(os, "open", observed_open)

    def close(self) -> None:
        """Reap every owned child and close all streams even after a failed test."""
        with contextlib.ExitStack() as cleanup:
            for child in self.children.values():
                cleanup.callback(self.close_child, child)
            self.children.clear()
            for descriptor in self.writers:
                cleanup.callback(os.close, descriptor)
            self.writers.clear()

    @staticmethod
    def close_child(child: subprocess.Popen[bytes]) -> None:
        """Close pipe objects even when child termination or waiting fails."""
        with contextlib.ExitStack() as streams:
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None:
                    streams.callback(stream.close)
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)

    def native(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Publish confined native roots and exact kernel-device observations."""
        package = self.path("/opt/gow-full-x86")
        package.mkdir(parents=True, exist_ok=True)
        (package / "image-selection.json").write_text(
            json.dumps(ImageSelection("44", "v3", "stock-labwc").record())
        )
        monkeypatch.setattr(diagnostics, "RUNTIME_ROOT", package)
        self.process(
            1,
            0,
            [0],
            "/opt/gow-full-x86/runtime.py",
            action="entrypoint",
            fields={"Uid": "0\t0\t0\t0", "Gid": "0\t0\t0\t0"},
        )
        init = self.root / "proc/1"
        (init / "ns").mkdir()
        (init / "ns/pid").symlink_to("/proc/self/ns/pid")
        (init / "exe").symlink_to(sys.executable)
        namespace, executable = (init / "ns/pid").stat(), (init / "exe").stat()
        self.init_identity = {
            "start_time_ticks": 100,
            "pid_namespace_device": namespace.st_dev,
            "pid_namespace_inode": namespace.st_ino,
            "executable_device": executable.st_dev,
            "executable_inode": executable.st_ino,
        }
        shutil.rmtree(self.root / "proc/7")
        for pid, parent, command in (
            (22, 1, "/opt/gow-full-x86/stock_hotkeys.py"),
            (23, 1, "/usr/bin/labwc"),
            (24, 23, "/usr/bin/emulationstation"),
        ):
            self.process(pid, parent, [1000], command)
            (self.root / f"proc/{pid}/fd").mkdir()
        self.status.update(
            {
                "display_backend": "stock-labwc",
                "app_gid": 1000,
                "compositor_pid": 23,
                "compositor_start": 2300,
                "final_source_start": 2200,
                "ready": True,
                "worker_connected": False,
                "route": "stock-final-keyboard-to-LabWC-libinput",
                "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
                "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
                "input_fds": [64],
                "sources": [
                    {
                        "role": "final",
                        "name": "batocera hotkeys",
                        "source_pid": 22,
                        "sysname": "input10",
                        "node": "/dev/input/event10",
                    }
                ],
            }
        )
        event = self.root / "dev/input/event10"
        event.parent.mkdir(parents=True)
        event.touch()
        event_info = os.stat_result(
            (stat.S_IFCHR | 0o600, 8, 1, 1, 0, 0, 0, 0, 0, 0),
            {"st_rdev": os.makedev(13, 74)},
        )
        self.devices[event] = event_info
        (self.root / "proc/1/fd").mkdir()
        for path, info in (
            (self.root / "proc/1/fd/11", self.devices[self.root / "dev/uinput"]),
            (self.root / "proc/22/fd/9", self.devices[self.root / "dev/uinput"]),
            (self.root / "proc/23/fd/64", event_info),
        ):
            path.touch()
            self.devices[path] = info
        monkeypatch.setattr(input_transport, "Path", self.path)
        self.publish()

        def duplicate(actor: input_transport.OwnedProcess, number: int) -> int:
            return os.open(self.root / f"proc/{actor.pid}/fd/{number}", os.O_RDONLY)

        monkeypatch.setattr(input_transport.OwnedProcess, "duplicate", duplicate)
        monkeypatch.setattr(diagnostics, "sysname", lambda _descriptor: "input10")
        original_ioctl = fcntl.ioctl
        original_fstat = os.fstat
        event_inode = event.stat().st_dev, event.stat().st_ino

        def observed_fstat(descriptor: int) -> os.stat_result:
            info = original_fstat(descriptor)
            if (info.st_dev, info.st_ino) == event_inode:
                return event_info
            return info

        def ioctl(
            descriptor: int,
            request: int,
            data: bytearray,
            mutate: bool,  # noqa: FBT001 - external ioctl positional ABI.
        ) -> int:
            info = original_fstat(descriptor)
            if (info.st_dev, info.st_ino) != event_inode:
                assert mutate is True
                result: object = original_ioctl(descriptor, request, data, mutate)
                assert isinstance(result, int)
                return result
            bits = {0x80604521: [30], 0x80084522: self.final_relative}[request]
            for bit in bits:
                data[bit // 8] |= 1 << (bit % 8)
            return 0

        monkeypatch.setattr(os, "fstat", observed_fstat)
        monkeypatch.setattr(fcntl, "ioctl", ioctl)

    def shortcut(  # noqa: C901, PLR0915 - independent kernel observations and fault variants stay explicit in this one fixture.
        self, monkeypatch: pytest.MonkeyPatch, damage: str
    ) -> dict[str, object]:
        """Model kernel ioctls only; retain a real deleted FD and child pidfd."""
        self.keyboard_lock(monkeypatch)
        runtime = self.root / "run/gow-full-x86-native"
        lock = runtime / "shortcut-inspection.lock"
        lock.touch(mode=0o600)
        grant = runtime / "shortcut-grant-owned/inner/uinput"
        grant.parent.mkdir(parents=True)
        child = subprocess.Popen(  # noqa: S603 - checked ordinary-file fixture, no devices.
            [
                sys.executable,
                "-B",
                str(FIXTURES / "shortcut_descriptor.py"),
                str(grant),
                damage,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        self.children[42] = child
        if child.stdout is None:
            message = "Fixture child handshake missing"
            raise RuntimeError(message)
        number = record(json.loads(child.stdout.readline()))["fd"]
        if not isinstance(number, int):
            message = "Fixture descriptor number missing"
            raise TypeError(message)
        self.process(42, 1, [1000], "shortcut")
        process = self.root / "proc/42"
        descriptors = process / "fd"
        descriptors.mkdir()
        (process / "fdinfo").mkdir()
        (process / "ns").mkdir()
        (process / "ns/pid").symlink_to("/proc/self/ns/pid")
        (process / "exe").symlink_to(sys.executable)
        (process / "cmdline").write_bytes(
            b"\0".join(
                [
                    sys.executable.encode(),
                    b"-E",
                    b"-s",
                    b"-B",
                    b"/opt/gow-full-x86/stock_shortcut_worker.py",
                    b"5",
                    b"6",
                    b"1000",
                    b"1000",
                    b"1000",
                    b"",
                ]
            )
        )
        live_fd = Path(f"/proc/{child.pid}/fd/{number}")
        retained = live_fd.stat()
        creator = os.stat_result(
            (
                stat.S_IFCHR | 0o600,
                retained.st_ino,
                retained.st_dev,
                retained.st_nlink,
                1000,
                1000,
                0,
                0,
                0,
                0,
            ),
            {"st_rdev": os.makedev(10, 223)},
        )
        alias = descriptors / str(number)
        alias.symlink_to(str(grant) + ("" if damage == "linked" else " (deleted)"))
        self.devices[alias] = creator
        (process / f"fdinfo/{number}").write_bytes(
            Path(f"/proc/{child.pid}/fdinfo/{number}").read_bytes()
        )
        target = self.root / "dev/input/event20"
        target.touch()
        target_info = os.stat_result(
            (stat.S_IFCHR | 0o640, 20, 1, 1, 0, 1000, 0, 0, 0, 0),
            {"st_rdev": os.makedev(13, 84)},
        )
        self.devices[target] = target_info
        module = self.path(diagnostics.__file__).with_name("stock_shortcut_worker.py")
        module.parent.mkdir(parents=True)
        module.write_bytes(b"root-owned modeled installed module\n")
        launcher = self.root / "opt/gow-full-x86/stock_shortcut_worker.py"
        launcher.write_bytes(b"root-owned modeled installed launcher\n")
        init = record(self.init_identity)
        state: dict[str, object] = {
            "schema": 1,
            "generation": 1,
            "phase": "running",
            "uid": 1000,
            "gid": 1000,
            "child": {
                "pid": 42,
                "parent": 1,
                "start": 4200,
                **{
                    key: value
                    for key, value in init.items()
                    if key != "start_time_ticks"
                },
            },
            "creator": number,
            "grant_identity": list(input_transport.node_identity(creator)),
            "grant_path": str(grant),
            "sysname": "input20",
            "event": str(target),
            "devt": target_info.st_rdev,
            "node_identity": list(input_transport.node_identity(target_info)),
            "events": {"1": [] if damage.startswith("empty-") else [30], "2": []},
            "output": damage.removeprefix("empty-")
            if damage.startswith("empty-")
            else "usable",
        }
        route = runtime / "shortcut-ordinary.json"
        if not damage.startswith("empty-"):
            daemon = self.root / "proc/22"
            (daemon / "ns").mkdir()
            (daemon / "ns/pid").symlink_to("/proc/self/ns/pid")
            (daemon / "exe").symlink_to(sys.executable)
            final_info = self.devices[self.root / "dev/input/event10"]
            route_value: dict[str, object] = {
                "schema": 1,
                "generation": 1,
                "phase": "running",
                "uid": 1000,
                "child": state["child"],
                "node": str(target),
                "name": "evmapy",
                "node_identity": list(input_transport.node_identity(target_info)),
                "sysname": "input20",
                "events": {"1": [30], "2": []},
                "bus_address": "unix:path=/owned-fixture/bus",
                "final": {
                    "node": "/dev/input/event10",
                    "node_identity": list(input_transport.node_identity(final_info)),
                    "sysname": "input10",
                    "creator_fd": 9,
                    "process": {
                        "pid": 22,
                        "parent": 1,
                        "start": 2200,
                        **{
                            key: value
                            for key, value in init.items()
                            if key != "start_time_ticks"
                        },
                    },
                    "events": {"1": [30], "2": [0, 1, 8]},
                },
            }
            if damage == "route-generation":
                route_value["generation"] = 2
            elif damage == "route-final-identity":
                route_value["final"] = dict(
                    record(route_value["final"]), node_identity=[1, 99, 1]
                )
            if damage != "route-missing":
                route.write_text(json.dumps(route_value), encoding="utf-8")
            sysfs = self.root / "sys/class/input/input20/event20"
            sysfs.mkdir(parents=True)
        original_fstat = os.fstat
        trusted = {path.stat().st_ino for path in (lock, module, launcher)}
        if route.exists():
            trusted.add(route.stat().st_ino)
        publication = runtime / "shortcut-state.json"
        publication.write_text(json.dumps(state), encoding="utf-8")
        trusted.add(publication.stat().st_ino)
        published_values = list(publication.stat())
        published_values[4] = published_values[5] = 0
        self.devices[publication] = os.stat_result(published_values)

        def observed_fstat(descriptor: int) -> os.stat_result:
            info = original_fstat(descriptor)
            if (info.st_dev, info.st_ino) == (retained.st_dev, retained.st_ino):
                return creator
            if (
                info.st_ino == target.stat().st_ino
                and info.st_dev == target.stat().st_dev
            ):
                return target_info
            if info.st_ino in trusted:
                values = list(info)
                values[4] = values[5] = 0
                return os.stat_result(values)
            return info

        def duplicate(actor: input_transport.OwnedProcess, fd: int) -> int:
            return os.open(
                live_fd if actor.pid == 42 else self.root / f"proc/{actor.pid}/fd/{fd}",
                os.O_RDONLY | os.O_CLOEXEC,
            )

        def kernel_name(descriptor: int) -> str:
            if os.fstat(descriptor).st_ino == retained.st_ino:
                if damage == "creator-growth-during-inspection":
                    unexpected = self.root / "proc/1/fd/78"
                    unexpected.touch()
                    self.devices[unexpected] = self.devices[self.root / "dev/uinput"]
                return "input20"
            return "input10"

        original_ioctl = fcntl.ioctl

        def ioctl(
            descriptor: int,
            request: int,
            data: bytearray,
            mutate: bool,  # noqa: FBT001 - external ioctl positional ABI.
        ) -> int:
            if os.fstat(descriptor).st_rdev != target_info.st_rdev:
                if damage == "final-capability-loss" and request == 0x80604521:
                    return 0
                assert mutate is True
                result: object = original_ioctl(descriptor, request, data, mutate)
                assert isinstance(result, int)
                return result
            if request == 0x81004506:
                data[:7] = b"evmapy\0"
            else:
                bits = {
                    0x80084520: [0] if damage.startswith("empty-") else [0, 1],
                    0x80604521: [] if damage.startswith("empty-") else [30],
                    0x80084522: [],
                }[request]
                if damage == "capability-growth" and request == 0x80604521:
                    bits = [30, 31]
                for bit in bits:
                    data[bit // 8] |= 1 << (bit % 8)
            return 0

        def stock_details(  # noqa: PLR0913 - models the exact subprocess.run boundary, not an application API.
            args: list[str],
            *,
            env: dict[str, str],
            cwd: Path,
            capture_output: bool,
            check: bool,
            timeout: int,
        ) -> subprocess.CompletedProcess[bytes]:
            del cwd
            assert args == [
                sys.executable,
                "-E",
                "-s",
                "-B",
                "-m",
                "batocera_gow.runtime.native_keyboard",
                "details",
            ]
            assert env["DBUS_SYSTEM_BUS_ADDRESS"] == "unix:path=/owned-fixture/bus"
            assert capture_output is True
            assert check is True
            assert timeout == 3
            details: dict[str, object] = {
                "pid": 99 if damage == "stock-wrong-daemon" else 22,
                "uid": 1000,
                "context": ["emulationstation", {"menu": 57}],
                "mappings": []
                if damage == "stock-missing-source"
                else [
                    [
                        [str(target), "evmapy", "event20.json", "/owned-fixture"],
                        [
                            {"30": "menu"},
                            {} if damage == "stock-active-diff" else {"30": "menu"},
                        ],
                    ]
                ],
            }
            return subprocess.CompletedProcess(
                args=args, returncode=0, stdout=json.dumps(details).encode()
            )

        monkeypatch.setattr(subprocess, "run", stock_details)

        monkeypatch.setattr(os, "fstat", observed_fstat)
        monkeypatch.setattr(input_transport.OwnedProcess, "duplicate", duplicate)
        monkeypatch.setattr(diagnostics, "sysname", kernel_name)
        monkeypatch.setattr(
            diagnostics,
            "device_identity",
            lambda _name: ("event20", target_info.st_rdev),
        )
        monkeypatch.setattr(fcntl, "ioctl", ioctl)
        return state

    def child(self, pid: int) -> subprocess.Popen[bytes]:
        """Back a proc candidate's pin with a real owned child kernel lifetime."""
        if pid in self.children:
            self.close_child(self.children.pop(pid))
        child = subprocess.Popen(  # noqa: S603 - fixed owned idle fixture.
            [sys.executable, str(FIXTURES / "sleep_child.py")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.children[pid] = child
        self.process(pid, 23, [1000], "/usr/bin/owned-native-child")
        (self.root / f"proc/{pid}/fd").mkdir(exist_ok=True)
        return child

    def publish(self) -> None:
        """Publish actual root-controlled status bytes for the inspector to parse."""
        path = self.root / "run/gow-full-x86-input-transport.json"
        path.write_text(json.dumps(self.status), encoding="utf-8")

    def process(  # noqa: PLR0913 - independent proc credentials, ancestry, argv and status mutations are explicit fixture inputs.
        self,
        pid: int,
        parent: int,
        groups: list[int],
        command: str,
        *,
        action: str = "",
        fields: dict[str, str] | None = None,
    ) -> None:
        """Write proc observations without replacing inspection decisions."""
        directory = self.root / "proc" / str(pid)
        directory.mkdir(exist_ok=True)
        credentials = {
            "Uid": "1000\t1000\t1000\t1000",
            "Gid": "1000\t1000\t1000\t1000",
            "Groups": " ".join(str(group) for group in groups),
            "CapInh": "0000000000000000",
            "CapPrm": "0000000000000000",
            "CapEff": "0000000000000000",
            "CapAmb": "0000000000000000",
            "CapBnd": "0000000000000000",
            "NoNewPrivs": "1",
            **(fields or {}),
        }
        (directory / "status").write_text(
            "".join(f"{key}:\t{value}\n" for key, value in credentials.items()),
            encoding="utf-8",
        )
        argv = ["python3"]
        if command.startswith("batocera_gow.runtime.diagnostics."):
            argv.extend(("-m", command))
        else:
            argv.append(command)
        if action:
            argv.append(action)
        (directory / "cmdline").write_bytes(
            b"\0".join(argument.encode() for argument in argv) + b"\0"
        )
        (directory / "stat").write_text(
            f"{pid} (fixture actor) S {parent} " + "0 " * 17 + f"{pid * 100}\n",
            encoding="utf-8",
        )

    def keyboard_lock(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Use real flock and model only the owned lock's root filesystem metadata."""
        lock = self.root / "run/gow-full-x86-native/keyboard-inspection.lock"
        lock.parent.mkdir()
        lock.touch(mode=0o600)
        identity = lock.stat().st_dev, lock.stat().st_ino
        original_fstat = os.fstat

        def root_fstat(descriptor: int) -> os.stat_result:
            info = original_fstat(descriptor)
            if (info.st_dev, info.st_ino) == identity:
                fields = list(info)
                fields[4] = fields[5] = 0
                return os.stat_result(fields)
            return info

        monkeypatch.setattr(os, "fstat", root_fstat)

    def inspect(self, extra: dict[str, object] | None = None) -> dict[str, object]:
        """Run the actual packaged inspector against the filesystem observations."""
        try:
            with self.monkeypatch.context() as guest:
                guest.setattr(os, "getpid", lambda: 99)
                return record(
                    diagnostics.inspect_runtime(
                        {
                            "uid": 1000,
                            "gid": 1000,
                            "inventory": self.inventory,
                            **(
                                {"native_init": self.init_identity}
                                if self.init_identity
                                else {}
                            ),
                            **(extra or {}),
                        }
                    )
                )
        finally:
            # The inspector owns pipe readers; this model owns their idle peers.
            # Release those peers before exact caller FD-baseline assertions.
            while self.writers:
                os.close(self.writers.pop())


@pytest.fixture
def runtime_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[RuntimeFiles]:
    """Keep all observed files and kernel-handle substitutes test-owned."""
    files = RuntimeFiles(tmp_path / "inspection", monkeypatch)
    try:
        yield files
    finally:
        files.close()


def test_legacy_transport_inspection_refuses_unpinned_worker(
    runtime_files: RuntimeFiles,
) -> None:
    """Root status without a Worker lifetime cannot supply diagnostic expectations."""
    runtime_files.status["display_backend"] = "xwayland-openbox"
    runtime_files.publish()
    with pytest.raises(DiagnosticError, match="Legacy transport"):
        runtime_files.inspect({"transport_diagnostic": True})


def prepare_legacy_worker_files(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, fault: str
) -> os.stat_result:
    """Publish the selected image and Worker's proc/device observations."""
    root = runtime_files.root
    package = runtime_files.path("/opt/gow-full-x86")
    monkeypatch.setattr(diagnostics, "RUNTIME_ROOT", package)
    selection = (
        ImageSelection("44", "v3", "stock-labwc")
        if fault == "wrong-release"
        else LEGACY_SELECTION
    )
    (package / "image-selection.json").write_text(json.dumps(selection.record()))
    monkeypatch.setattr(input_transport, "Path", runtime_files.path)
    worker_proc = root / "proc/7"
    (worker_proc / "ns").mkdir()
    (worker_proc / "ns/pid").symlink_to("/proc/self/ns/pid")
    (worker_proc / "exe").symlink_to(sys.executable)
    event = root / "dev/input/event10"
    event.parent.mkdir(parents=True)
    event.touch()
    metadata = os.stat_result(
        (stat.S_IFCHR | 0o600, 8, 1, 1, 0, 0, 0, 0, 0, 0),
        {"st_rdev": os.makedev(13, 74)},
    )
    runtime_files.devices[event] = metadata
    if fault == "wrong-final-node":
        runtime_files.devices[event] = os.stat_result(
            (stat.S_IFREG | 0o600, 8, 1, 1, 0, 0, 0, 0, 0, 0)
        )
    readers = root / "proc/7/fd"
    readers.mkdir()
    if fault != "missing-reader":
        reader = readers / "64"
        reader.touch()
        runtime_files.devices[reader] = metadata
    if fault == "foreign-reader":
        foreign = readers / "65"
        foreign.touch()
        runtime_files.devices[foreign] = os.stat_result(
            (stat.S_IFCHR | 0o600, 9, 1, 1, 0, 0, 0, 0, 0, 0),
            {"st_rdev": os.makedev(13, 75)},
        )
    (root / "proc/7/environ").write_bytes(
        b"GAMESCOPE_WIDTH=1280\0GAMESCOPE_HEIGHT=720\0GAMESCOPE_REFRESH=60\0"
    )
    if fault == "oversized-environment":
        (worker_proc / "environ").write_bytes(b"x" * 65537)
    return metadata


def prepare_legacy_worker_session(
    runtime_files: RuntimeFiles, fault: str
) -> tuple[Path, set[tuple[int, int]]]:
    """Write root session metadata and retained authority-reader observations."""
    root = runtime_files.root
    readers = root / "proc/7/fd"
    # Worker authenticates from root session metadata, not its startup environment.
    runtime = root / "tmp/gow-full-x86-cookie"
    runtime.mkdir(parents=True, mode=0o700)
    cookie = runtime / "Xauthority"
    cookie.write_bytes(b"owned-cookie")
    cookie.chmod(0o600)
    if fault != "missing-authority-reader":
        authority_target = cookie
        if fault == "foreign-authority-reader":
            authority_target = runtime / "foreign-cookie"
            authority_target.write_bytes(b"different-cookie")
        (readers / "66").symlink_to(authority_target)
    if fault == "duplicate-authority-reader":
        (readers / "67").symlink_to(cookie)
    if fault == "unsafe-cookie":
        cookie.chmod(0o644)
    session = root / "run/gow-full-x86-session.json"
    session.write_text(
        json.dumps(
            {
                "display": ":0",
                "puid": 1000,
                "pgid": 1000,
                "runtime": str(runtime),
                "xauthority": str(cookie),
            }
        )
    )
    application_inodes = {
        (path.stat().st_dev, path.stat().st_ino) for path in (runtime, cookie)
    }
    if fault == "missing-cookie":
        cookie.unlink()
    if fault == "wrong-session-display":
        metadata_value = json.loads(session.read_text())
        metadata_value["display"] = ":1"
        session.write_text(json.dumps(metadata_value))
    if fault == "unsafe-session-metadata":
        session.chmod(0o666)
    return session, application_inodes


def observe_legacy_worker_session(
    *,
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    session: Path,
    application_inodes: set[tuple[int, int]],
) -> None:
    """Model session ownership while keeping real opens and descriptor lifetimes."""
    session_identity = session.stat().st_dev, session.stat().st_ino
    event = runtime_files.root / "dev/input/event10"
    original_open, original_fstat = os.open, os.fstat

    def session_open(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if path in ("/run/gow-full-x86-session.json", str(PosixPath("/") / "tmp")):
            path = runtime_files.path(str(path))
        return original_open(path=path, flags=flags, mode=mode, dir_fd=dir_fd)

    def session_fstat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) in application_inodes:
            values = list(info)
            values[4] = 1000
            if fault == "changed-final-node":
                runtime_files.devices[event] = os.stat_result(
                    (stat.S_IFCHR | 0o600, 9, 1, 1, 0, 0, 0, 0, 0, 0),
                    {"st_rdev": os.makedev(13, 74)},
                )
            return os.stat_result(values)
        if (info.st_dev, info.st_ino) == session_identity:
            values = list(info)
            values[4] = 0
            return os.stat_result(values)
        return info

    monkeypatch.setattr(input_worker, "Path", runtime_files.path)
    monkeypatch.setattr(os, "open", session_open)
    monkeypatch.setattr(os, "fstat", session_fstat)


def assert_legacy_worker_inspection_failure(
    runtime_files: RuntimeFiles, fault: str, metadata: os.stat_result
) -> None:
    """Check both the raising inspector and its public failure-code boundary."""
    with pytest.raises((DiagnosticError, RuntimeError)):
        runtime_files.inspect({"transport_diagnostic": True})
    if fault == "wrong-release":
        return
    authority_faults = {
        "missing-authority-reader",
        "foreign-authority-reader",
        "duplicate-authority-reader",
        "unsafe-cookie",
        "missing-cookie",
        "worker-not-connected",
        "wrong-session-display",
        "unsafe-session-metadata",
    }
    failure = (
        "legacy-worker-authority"
        if fault in authority_faults
        else {
            "worker-start": "legacy-worker-lifetime",
            "missing-final": "legacy-worker-final-missing",
            "missing-creator": "legacy-final-creator-missing",
            "wrong-final-node": "legacy-final-node",
            "oversized-environment": "legacy-worker-environment",
            "changed-final-node": "legacy-process-changed",
        }.get(fault, "legacy-worker-final-reader")
    )
    if fault == "changed-final-node":
        runtime_files.devices[runtime_files.root / "dev/input/event10"] = metadata
    assert native_checks.inspection(
        {
            "uid": 1000,
            "gid": 1000,
            "inventory": runtime_files.inventory,
            "transport_diagnostic": True,
        }
    ) == {"ok": False, "inspection_failure": {"code": failure}}


def assert_legacy_worker_inspection_success(runtime_files: RuntimeFiles) -> None:
    """Match every retained Worker identity, source and producer observation."""
    result = runtime_files.inspect({"transport_diagnostic": True})
    observed = record(result["legacy_input"])
    assert observed["input_fds"] == [64]
    assert observed["worker_start"] == 700
    worker_proc = runtime_files.root / "proc/7"
    namespace = (worker_proc / "ns/pid").stat()
    executable = (worker_proc / "exe").stat()
    assert observed["worker"] == {
        "pid": 7,
        "parent": 1,
        "start": 700,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }
    assert observed["final_source_start"] == 2300
    assert observed["receiver_ancestor"] == 1
    assert observed["display"] == ":0"
    assert observed["producer"] == {"width": 1280, "height": 720, "refresh": 60}


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "worker-start",
        "missing-reader",
        "foreign-reader",
        "wrong-release",
        "missing-authority-reader",
        "foreign-authority-reader",
        "duplicate-authority-reader",
        "unsafe-cookie",
        "missing-cookie",
        "worker-not-connected",
        "wrong-session-display",
        "unsafe-session-metadata",
        "missing-final",
        "missing-creator",
        "wrong-final-node",
        "oversized-environment",
        "changed-final-node",
    ],
)
def test_legacy_transport_inspection_observes_only_pinned_worker_final_reader(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Actual proc-style files and pidfds bind the Worker, source and selected image."""
    metadata = prepare_legacy_worker_files(
        runtime_files=runtime_files, monkeypatch=monkeypatch, fault=fault
    )
    session, application_inodes = prepare_legacy_worker_session(runtime_files, fault)
    observe_legacy_worker_session(
        runtime_files=runtime_files,
        monkeypatch=monkeypatch,
        fault=fault,
        session=session,
        application_inodes=application_inodes,
    )
    runtime_files.status.update(
        worker_pid=7,
        worker_start=701 if fault == "worker-start" else 700,
        worker_connected=fault != "worker-not-connected",
        sources=[
            {
                "role": "final",
                "name": "batocera hotkeys",
                "source_pid": 0 if fault == "missing-creator" else 23,
                "node": "/dev/input/event10",
                "sysname": "input10",
            }
        ],
    )
    if fault == "missing-final":
        runtime_files.status["sources"] = []
    runtime_files.publish()
    if fault != "none":
        assert_legacy_worker_inspection_failure(
            runtime_files=runtime_files, fault=fault, metadata=metadata
        )
    else:
        assert_legacy_worker_inspection_success(runtime_files)


@pytest.mark.parametrize("damage", ["writable", "acl"])
def test_runtime_files_retains_additive_package_permission_refusals(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """Root metadata modeling must not hide unsafe package permissions or ACLs."""
    target = runtime_files.root / "opt/gow-full-x86/runtime.py"
    if damage == "writable":
        target.chmod(0o666)
    else:
        original_listxattr = os.listxattr

        def observed_listxattr(
            path: int | str | bytes | os.PathLike[str] | os.PathLike[bytes],
            *,
            follow_symlinks: bool = True,
        ) -> list[str]:
            if path == target:
                return ["system.posix_acl_access"]
            return original_listxattr(path, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(os, "listxattr", observed_listxattr)
    with pytest.raises(diagnostics.DiagnosticError, match="Additive package"):
        runtime_files.inspect()


@pytest.mark.parametrize("change", ["none", "regular-size", "symlink-target"])
def test_stock_inventory_metadata_reaches_actual_inspector_and_coordinator(
    runtime_files: RuntimeFiles, tmp_path: Path, change: str
) -> None:
    """Full stock entries admit real lstat observations, including symlink metadata."""
    contract = StockContract(LEGACY_SELECTION)
    names = {
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        contract.launcher,
        contract.launcher_source,
        "/usr/bin/udevadm",
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        contract.package_root + "/evmapy/controller.py",
        *contract.input_sources,
    }
    for name in names:
        path = runtime_files.root / name.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"stock-like installed file\n")
    binary = runtime_files.root / "usr/bin/hotkeygen"
    binary.unlink()
    (binary.parent / "hotkeygen-real").write_bytes(b"longer regular target bytes\n")
    binary.symlink_to("hotkeygen-real")
    snapshot = Inventory(runtime_files.root).capture()
    # RuntimeFiles models container-root ownership while retaining real file types,
    # sizes, link targets, modes, timestamps and extended-attribute observations.
    entries = {name: {**entry, "uid": 0} for name, entry in snapshot["entries"].items()}
    assert "mtime_ns" in entries["/usr/bin/evmapy"]
    assert "xattrs" in entries["/usr/bin/evmapy"]
    stock = tmp_path / "stock-inspection.json"
    stock.write_text(json.dumps({**snapshot, "entries": entries}), encoding="utf-8")
    build = tmp_path / "build-inspection.json"
    build.write_text(
        json.dumps(
            {
                "schema": 2,
                "status": "success",
                "inventory_verified": True,
                **LEGACY_SELECTION.record(),
                "image_id": "sha256:" + "a" * 64,
                "adapter_revision": "worktree",
                "build_id": "e" * 32,
                "input_sha256": "c" * 64,
                "preservation": {
                    "schema": 2,
                    "image": "sha256:" + "a" * 64,
                    "build_id": "e" * 32,
                },
            }
        ),
        encoding="utf-8",
    )
    inventory = load_integrity(build, stock, ("frontend/full",))[3]
    link = record(inventory["/usr/bin/hotkeygen"])
    assert link["type"] == stat.S_IFLNK
    assert link["size"] == 0
    assert link["link"] == "hotkeygen-real"
    assert "mtime_ns" not in record(inventory["/usr/bin/evmapy"])
    assert "xattrs" not in record(inventory["/usr/bin/evmapy"])
    runtime_files.inventory = inventory
    if change == "regular-size":
        (runtime_files.root / "usr/bin/evmapy").write_bytes(b"changed stock size")
    elif change == "symlink-target":
        (binary.parent / "hotkeygen-other").write_bytes(
            b"longer regular target bytes\n"
        )
        binary.unlink()
        binary.symlink_to("hotkeygen-other")

    class InspectedWorld(World):
        """Keep modeled lifecycle effects but use the real installed inspector."""

        @override
        def _prerequisites(self, action: str) -> dict[str, object]:
            if action == "integrity":
                return runtime_files.inspect()
            return super()._prerequisites(action)

    coordinator, report = execute(
        tmp_path,
        InspectedWorld(FakeClock()),
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=inventory
        ),
    )
    assert report["status"] == (
        "visual review pending" if change == "none" else "failed"
    )
    assert all(case.cleanup["status"] == "passed" for case in coordinator.cases)
    if change != "none":
        assert (
            "Incomplete packaged integrity/input observations"
            in coordinator.cases[0].errors
        )


def test_native_inspection_does_not_trust_unbound_application_source_copy(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither a root-path lookalike nor an app report opts into source authority."""
    runtime_files.native(monkeypatch)
    receipt = runtime_files.root / "run/gow-full-x86-native/keyboard.json"
    receipt.parent.mkdir()
    receipt.write_bytes(b"invalid unbound receipt, must not be read")
    observed = runtime_files.inspect(
        {"source_report": {"phase": "live", "source_live": True}}
    )
    assert "keyboard_source" not in observed
    assert [record(item)["pid"] for item in sequence(observed["uinput_actors"])] == [22]
    assert receipt.read_bytes() == b"invalid unbound receipt, must not be read"


def test_native_inspection_requires_explicit_valid_source_binding(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An explicit malformed binding refuses rather than dropping source inspection."""
    runtime_files.native(monkeypatch)
    runtime_files.keyboard_lock(monkeypatch)
    with pytest.raises(
        DiagnosticError, match="Native keyboard source observation refused"
    ):
        runtime_files.inspect({"keyboard_source": None})
    result = native_checks.inspection(
        {
            "uid": 1000,
            "gid": 1000,
            "inventory": runtime_files.inventory,
            "native_init": runtime_files.init_identity,
            "keyboard_source": None,
        }
    )
    assert result == {
        "ok": False,
        "inspection_failure": {"code": "native-keyboard-source"},
    }


@pytest.mark.parametrize("gate", ["credentials", "native-init", "lifetime"])
def test_keyboard_opt_in_cannot_bypass_native_application_or_init_lifetime_gates(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    gate: str,
) -> None:
    """Strict app/init refusal precedes any added diagnostic source authority."""
    runtime_files.native(monkeypatch)
    runtime_files.keyboard_lock(monkeypatch)
    if gate == "credentials":
        runtime_files.process(
            24,
            23,
            [1000],
            "/usr/bin/emulationstation",
            fields={"CapBnd": "0000000000000001"},
        )
        message = "Capability-free non-root app ancestry not observed"
    elif gate == "native-init":
        runtime_files.init_identity = {"start_time_ticks": 100}
        message = "Native owned init identity is not established"
    else:
        child = runtime_files.child(22)

        def exit_required_actor(pid: int) -> None:
            if pid == 22:
                runtime_files.before_pin = None
                child.terminate()
                child.wait(timeout=5)

        runtime_files.before_pin = exit_required_actor
        message = "Native display/input roots are no longer live"
    with pytest.raises(DiagnosticError, match=message):
        runtime_files.inspect({"keyboard_source": None})


@pytest.mark.parametrize(
    "lifetime",
    [
        "late-live",
        "exited",
        "reaped",
        "frontend-exited",
        "daemon-exited",
        "compositor-exited",
    ],
)
def test_native_inspection_pins_discovered_live_actors_before_publication(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    lifetime: str,
) -> None:
    """Real child pidfds distinguish transient app exit from required-root loss."""
    runtime_files.native(monkeypatch)
    lost_root = {"daemon-exited": 22, "compositor-exited": 23}.get(lifetime)
    if lifetime == "late-live":

        def discover_after_first_pin(_pid: int) -> None:
            runtime_files.before_pin = None
            runtime_files.child(71)
            runtime_files.late_processes.append(71)

        runtime_files.before_pin = discover_after_first_pin
    else:
        pid = (
            lost_root
            if lost_root is not None
            else 24
            if lifetime == "frontend-exited"
            else 71
        )
        child = runtime_files.child(pid)

        def exit_before_pin(observed_pid: int) -> None:
            if observed_pid == pid:
                runtime_files.before_pin = None
                child.terminate()
                os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
                if lifetime == "reaped":
                    child.wait(timeout=5)

        runtime_files.before_pin = exit_before_pin
    if lost_root is not None:
        with pytest.raises(DiagnosticError, match="roots are no longer live"):
            runtime_files.inspect()
        return
    observed = runtime_files.inspect()
    credentials = sequence(observed["credentials"])
    pids = {record(credential)["pid"] for credential in credentials}
    expected = {22, 23, 24}
    if lifetime == "late-live":
        expected.add(71)
    elif lifetime == "frontend-exited":
        expected.remove(24)
    assert pids == expected
    assert sequence(observed["uinput_actors"]) == [
        {
            "pid": 22,
            "parent_pid": 1,
            "start_time_ticks": 2200,
            "retained_creator": True,
            "raw_node_authority": False,
        }
    ]


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("none", ""),
        ("uid", "App real/effective/saved identity differs"),
        ("caps", "Capability-free non-root app ancestry not observed"),
        ("groups", "Native app retains supplementary root group"),
        ("creator", "Non-service native process retained UInput"),
    ],
)
def test_native_inspection_admits_confined_adopted_session_child(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    message: str,
) -> None:
    """Owned init ancestry admits a reparented app, not init credentials/authority."""
    runtime_files.native(monkeypatch)
    runtime_files.process(71, 1, [1000], "/usr/bin/Xwayland")
    (runtime_files.root / "proc/71/fd").mkdir()
    if fault in {"uid", "caps", "groups"}:
        fields = (
            {"Uid": "1000\t0\t1000\t1000"}
            if fault == "uid"
            else {"CapEff": "1"}
            if fault == "caps"
            else {}
        )
        runtime_files.process(
            71,
            1,
            [0, 1000] if fault == "groups" else [1000],
            "/usr/bin/Xwayland",
            fields=fields,
        )
    elif fault == "creator":
        descriptor = runtime_files.root / "proc/71/fd/9"
        descriptor.touch()
        runtime_files.devices[descriptor] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    if fault != "none":
        with pytest.raises(DiagnosticError, match=message):
            runtime_files.inspect()
        return
    observed = runtime_files.inspect()
    assert {record(item)["pid"] for item in sequence(observed["credentials"])} == {
        22,
        23,
        24,
        71,
    }
    assert [record(item)["pid"] for item in sequence(observed["uinput_actors"])] == [22]


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "start",
        "namespace",
        "executable",
        "command",
        "root-identity",
        "boolean",
        "extra",
        "oversize-command",
    ],
)
def test_native_inspection_refuses_unauthenticated_session_init(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """No PID number, UID or executable name substitutes for the bound init."""
    runtime_files.native(monkeypatch)
    assert runtime_files.init_identity is not None
    if fault == "missing":
        runtime_files.init_identity = None
    elif fault == "start":
        runtime_files.init_identity["start_time_ticks"] = 101
    elif fault == "namespace":
        runtime_files.init_identity["pid_namespace_inode"] = 1
    elif fault == "executable":
        runtime_files.init_identity["executable_inode"] = 1
    elif fault == "command":
        (runtime_files.root / "proc/1/cmdline").write_bytes(
            b"python3\0/opt/gow-full-x86/runtime.py\0session\0"
        )
    elif fault == "root-identity":
        runtime_files.process(
            1, 0, [1000], "/opt/gow-full-x86/runtime.py", action="entrypoint"
        )
    elif fault == "boolean":
        runtime_files.init_identity["start_time_ticks"] = True
    elif fault == "extra":
        runtime_files.init_identity["unrecognized"] = 1
    elif fault == "oversize-command":
        (runtime_files.root / "proc/1/cmdline").write_bytes(b"x" * 4097)
    with pytest.raises(DiagnosticError, match="Native owned init"):
        runtime_files.inspect()


def test_native_inspection_does_not_bind_init_to_project_source_bytes(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The live init binding survives edits to descriptive project files."""
    runtime_files.native(monkeypatch)
    (runtime_files.root / "opt/gow-full-x86/runtime.py").write_bytes(b"edited source")
    observed = record(runtime_files.inspect()["inventory"])
    assert record(observed["/opt/gow-full-x86/runtime.py"])["size"] == len(
        b"edited source"
    )


def test_native_inspection_refuses_init_exit_after_application_snapshot(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The init pin remains mandatory through final app/input validation."""
    runtime_files.native(monkeypatch)

    def expire_init(pid: int) -> None:
        if pid == 24:
            os.write(runtime_files.writers[0], b"exited")

    runtime_files.before_pin = expire_init
    with pytest.raises(DiagnosticError, match="Native owned init"):
        runtime_files.inspect()


@pytest.mark.parametrize("fault", ["permission", "parse"])
def test_native_snapshot_does_not_omit_live_unpinnable_or_malformed_candidates(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Only known exit/disappearance permits omission, not observation failure."""
    runtime_files.native(monkeypatch)
    runtime_files.child(71)

    def corrupt_live_pin(pid: int) -> None:
        if pid != 71:
            return
        if fault == "permission":
            raise PermissionError(13, "owned fixture refuses a live pin")
        (runtime_files.root / "proc/71/stat").write_text("malformed owned metadata")

    runtime_files.before_pin = corrupt_live_pin
    if fault == "permission":
        with pytest.raises(PermissionError):
            runtime_files.inspect()
    else:
        with pytest.raises(DiagnosticError, match="ancestry not observed"):
            runtime_files.inspect()


def schedule_native_proc_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    *,
    pid: int,
    stage: str,
    action: Callable[[], None],
) -> None:
    """Schedule an owned race at filesystem reads, leaving inspector rules real."""
    original_iterdir = PosixPath.iterdir
    original_read_text = PosixPath.read_text
    directory = runtime_files.root / f"proc/{pid}"
    creator_seen = False
    fired = False

    def fire_once() -> None:
        nonlocal fired
        if not fired:
            fired = True
            action()

    def iterdir(path: PosixPath) -> Iterator[Path]:
        nonlocal creator_seen
        if path == directory / "fd":
            creator_seen = True
            if stage == "creator":
                fire_once()
        return original_iterdir(path)

    def read_text(
        path: PosixPath,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        if path == directory / "stat" and stage == "identity" and creator_seen:
            fire_once()
        return original_read_text(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(PosixPath, "iterdir", iterdir)
    monkeypatch.setattr(PosixPath, "read_text", read_text)


def damage_optional_proc_read(
    *,
    runtime_files: RuntimeFiles,
    child: subprocess.Popen[bytes],
    pinned: list[int],
    stage: str,
    fault: str,
) -> None:
    """Apply one metadata fault after proving the original child pin is live."""
    assert len(pinned) == 1
    assert select.select(pinned, [], [], 0)[0] == []
    if fault in {"exit", "exited-permission"}:
        child.terminate()
        assert child.wait(timeout=5) == -signal.SIGTERM
        assert select.select(pinned, [], [], 0)[0] == pinned
    if fault in {"permission", "exited-permission"}:
        raise PermissionError(13, "owned proc observation denied")
    if fault in {"exit", "live-missing"}:
        path = runtime_files.root / "proc/71"
        if stage == "creator":
            (path / "fd").rmdir()
        else:
            (path / "stat").unlink()


@pytest.mark.parametrize("stage", ["creator", "identity"])
@pytest.mark.parametrize(
    "fault", ["no-loss", "exit", "live-missing", "permission", "exited-permission"]
)
def test_native_inspection_omits_only_confirmed_optional_exit_at_proc_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    fault: str,
) -> None:
    """Missing proc files need the inspected child's own pinned exit evidence."""
    runtime_files.native(monkeypatch)
    child = runtime_files.child(71)
    original_open = os.pidfd_open
    pinned: list[int] = []

    def pin(pid: int, flags: int = 0) -> int:
        descriptor = original_open(pid, flags)
        if pid == 71:
            pinned.append(descriptor)
        return descriptor

    def at_read() -> None:
        damage_optional_proc_read(
            runtime_files=runtime_files,
            child=child,
            pinned=pinned,
            stage=stage,
            fault=fault,
        )

    monkeypatch.setattr(os, "pidfd_open", pin)
    schedule_native_proc_read(
        runtime_files=runtime_files,
        monkeypatch=monkeypatch,
        pid=71,
        stage=stage,
        action=at_read,
    )
    if fault in {"permission", "exited-permission", "live-missing"}:
        error = FileNotFoundError if fault == "live-missing" else PermissionError
        with pytest.raises(error):
            runtime_files.inspect()
    else:
        observed = runtime_files.inspect()
        expected = {22, 23, 24} if fault == "exit" else {22, 23, 24, 71}
        assert {
            record(item)["pid"] for item in sequence(observed["credentials"])
        } == expected
        assert [
            record(item)["pid"] for item in sequence(observed["uinput_actors"])
        ] == [22]
    assert (child.poll() is None) == (fault not in {"exit", "exited-permission"})
    for descriptor in pinned:
        with pytest.raises(OSError, check=lambda failure: failure.errno == errno.EBADF):
            os.fstat(descriptor)


@pytest.mark.parametrize("stage", ["creator", "identity"])
@pytest.mark.parametrize("pid", [22, 23, 42])
def test_native_inspection_refuses_required_exit_at_proc_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    pid: int,
) -> None:
    """Neither required root nor active shortcut loss becomes optional absence."""
    runtime_files.native(monkeypatch)
    if pid == 42:
        runtime_files.shortcut(monkeypatch, "empty-action-only")
        child = runtime_files.children[42]
    else:
        child = runtime_files.child(pid)

    def expire() -> None:
        child.terminate()
        assert child.wait(timeout=5) == -signal.SIGTERM
        path = runtime_files.root / f"proc/{pid}"
        if stage == "creator":
            shutil.rmtree(path / "fd")
        else:
            (path / "stat").unlink()

    schedule_native_proc_read(
        runtime_files=runtime_files,
        monkeypatch=monkeypatch,
        pid=pid,
        stage=stage,
        action=expire,
    )

    with pytest.raises((DiagnosticError, FileNotFoundError)):
        runtime_files.inspect()
    assert child.poll() == -signal.SIGTERM


@pytest.mark.parametrize("fault", ["malformed", "parent", "start"])
@pytest.mark.parametrize("exited", [False, True])
def test_native_inspection_refuses_invalid_identity_even_if_child_ends_during_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    exited: bool,  # noqa: FBT001 - explicit lifetime control.
) -> None:
    """Only missing metadata, never a parsed mismatch or malformed row, is excused."""
    runtime_files.native(monkeypatch)
    child = runtime_files.child(71)
    original_identity = diagnostics.process_identity
    calls = 0

    def identity(pid: int) -> tuple[int, int]:
        nonlocal calls
        if pid == 71:
            calls += 1
            if calls == 2:
                if exited:
                    child.terminate()
                    assert child.wait(timeout=5) == -signal.SIGTERM
                value = (
                    "malformed"
                    if fault == "malformed"
                    else f"71 (fixture actor) S {24 if fault == 'parent' else 23} "
                    + "0 " * 17
                    + f"{7101 if fault == 'start' else 7100}\n"
                )
                (runtime_files.root / "proc/71/stat").write_text(
                    value, encoding="utf-8"
                )
        return original_identity(pid)

    monkeypatch.setattr(diagnostics, "process_identity", identity)
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()
    assert (child.poll() is None) == (not exited)


def test_native_snapshot_omits_an_exited_nonrequired_actor_after_audit(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real audited child's exit is not authority and cannot kill the snapshot."""
    runtime_files.native(monkeypatch)
    child = runtime_files.child(71)
    descriptor = os.pidfd_open(71)
    try:
        assert select.select([descriptor], [], [], 0)[0] == []

        def exit_after_credential_audit() -> list[tuple[int, int]]:
            child.terminate()
            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
            return [(1, 11), (22, 9)]

        credentials, actors = diagnostics.native_application_credentials(
            status=runtime_files.status,
            uid=1000,
            gid=1000,
            uinput=runtime_files.devices[runtime_files.root / "dev/uinput"],
            expected_init=runtime_files.init_identity,
            shortcut={},
            observe_creators=exit_after_credential_audit,
        )
        assert select.select([descriptor], [], [], 0)[0] == [descriptor]
        assert {credential["pid"] for credential in credentials} == {22, 23, 24}
        assert [actor["pid"] for actor in actors] == [22]
        assert child.wait(timeout=5) == -signal.SIGTERM
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("changed", ["parent", "start"])
def test_native_snapshot_refuses_live_identity_drift_after_audit(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    """A still-live pidfd cannot excuse a changed observed ancestry or lifetime."""
    runtime_files.native(monkeypatch)
    child = runtime_files.child(71)
    descriptor = os.pidfd_open(71)
    try:

        def change_after_credential_audit() -> list[tuple[int, int]]:
            if changed == "parent":
                runtime_files.process(71, 24, [1000], "/usr/bin/owned-native-child")
            else:
                (runtime_files.root / "proc/71/stat").write_text(
                    "71 (fixture actor) S 23 " + "0 " * 17 + "7101\n",
                    encoding="utf-8",
                )
            return [(1, 11), (22, 9)]

        with pytest.raises(DiagnosticError, match="identity changed"):
            diagnostics.native_application_credentials(
                status=runtime_files.status,
                uid=1000,
                gid=1000,
                uinput=runtime_files.devices[runtime_files.root / "dev/uinput"],
                expected_init=runtime_files.init_identity,
                shortcut={},
                observe_creators=change_after_credential_audit,
            )
        assert select.select([descriptor], [], [], 0)[0] == []
        assert child.poll() is None
    finally:
        os.close(descriptor)


def test_native_snapshot_refuses_active_shortcut_child_exit_after_audit(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The already-published semantic generation never becomes optional."""
    runtime_files.native(monkeypatch)
    shortcut = runtime_files.shortcut(monkeypatch, "empty-action-only")
    child = runtime_files.children[42]

    def exit_after_credential_audit() -> list[tuple[int, int]]:
        child.terminate()
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        return [(1, 11), (22, 9)]

    with pytest.raises(DiagnosticError):
        diagnostics.native_application_credentials(
            status=runtime_files.status,
            uid=1000,
            gid=1000,
            uinput=runtime_files.devices[runtime_files.root / "dev/uinput"],
            expected_init=runtime_files.init_identity,
            shortcut=shortcut,
            observe_creators=exit_after_credential_audit,
        )
    assert child.wait(timeout=5) == -signal.SIGTERM


@pytest.mark.parametrize("pid", [22, 23])
def test_native_snapshot_rejects_published_actor_exit_after_pin(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    pid: int,
) -> None:
    """A required display/input root exit never returns live authority."""
    runtime_files.native(monkeypatch)
    child = runtime_files.child(pid)
    runtime_files.process(72, 23, [1000], "/usr/bin/later-owned-child")
    (runtime_files.root / "proc/72/fd").mkdir()

    def exit_after_pin(observed_pid: int) -> None:
        if observed_pid == 72:
            child.terminate()
            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)

    runtime_files.before_pin = exit_after_pin
    with pytest.raises(DiagnosticError, match="identity changed during inspection"):
        runtime_files.inspect()


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("uid", "App real/effective/saved identity differs"),
        ("caps", "Capability-free non-root app ancestry not observed"),
        ("ancestry", "Native process is outside owned app ancestry"),
        ("creator", "Stock service lacks its sole retained creator"),
        ("inherited-creator", "Non-service native process retained UInput"),
        ("final", "Native compositor has no final input descriptor"),
        ("final-relative", "Native final relative capabilities differ"),
    ],
)
def test_native_snapshot_never_turns_live_authority_failures_into_transient_exit(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    message: str,
) -> None:
    """The same public native inspection retains each required negative gate."""
    runtime_files.native(monkeypatch)
    if fault in {"uid", "caps"}:
        fields = {"Uid": "0\t0\t0\t0"} if fault == "uid" else {"CapEff": "1"}
        runtime_files.process(
            22, 1, [1000], "/opt/gow-full-x86/startup.py", fields=fields
        )
    elif fault == "ancestry":
        runtime_files.process(71, 99, [1000], "/usr/bin/unowned-native-child")
        (runtime_files.root / "proc/71/fd").mkdir()
    elif fault == "creator":
        (runtime_files.root / "proc/22/fd/9").unlink()
    elif fault == "inherited-creator":
        path = runtime_files.root / "proc/23/fd/9"
        path.touch()
        runtime_files.devices[path] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    elif fault == "final-relative":
        runtime_files.final_relative = [0, 1]
    else:
        (runtime_files.root / "proc/23/fd/64").unlink()
    with pytest.raises(DiagnosticError, match=message):
        runtime_files.inspect()


@pytest.mark.parametrize(
    "cap_bnd",
    [None, "", "1", "0000000000000001", "0" * 15, "0" * 17, "not-hex"],
)
def test_native_producer_refuses_unobserved_or_retained_bounding_capabilities(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    cap_bnd: str | None,
) -> None:
    """Missing or nonzero actual proc fields never become a fabricated zero."""
    runtime_files.native(monkeypatch)
    runtime_files.child(71)
    status = runtime_files.root / "proc/71/status"
    content = status.read_text(encoding="utf-8")
    assert "CapBnd:\t0000000000000000\n" in content
    status.write_text(
        content.replace(
            "CapBnd:\t0000000000000000\n",
            "" if cap_bnd is None else f"CapBnd:\t{cap_bnd}\n",
        ),
        encoding="utf-8",
    )
    with pytest.raises(
        DiagnosticError, match="Capability-free non-root app ancestry not observed"
    ):
        runtime_files.inspect()


def test_stock_libudev_inspection_allows_only_exact_inventory_path(
    runtime_files: RuntimeFiles,
) -> None:
    """Observe installed metadata without opening arbitrary /lib inspection paths."""
    library = runtime_files.root / "lib/libudev.so.1.6.3"
    library.parent.mkdir()
    library.write_bytes(b"synthetic stock libudev bytes")
    runtime_files.inventory["/lib/libudev.so.1.6.3"] = {}
    observed = record(runtime_files.inspect()["inventory"])
    assert record(observed["/lib/libudev.so.1.6.3"])["size"] == library.stat().st_size
    library.write_bytes(b"changed")
    changed = record(runtime_files.inspect()["inventory"])
    assert record(changed["/lib/libudev.so.1.6.3"])["size"] == len(b"changed")
    del runtime_files.inventory["/lib/libudev.so.1.6.3"]
    runtime_files.inventory["/lib/private.so"] = {}
    with pytest.raises(DiagnosticError, match="Invalid inventory inspection path"):
        runtime_files.inspect()


@pytest.mark.parametrize("separator", [" ", "\t", " \t "])
def test_proc_credential_separators_reach_the_inspected_input_gate(
    tmp_path: Path, runtime_files: RuntimeFiles, separator: str
) -> None:
    """Consume actual proc-file observations, including normal kernel tabs."""
    runtime_files.process(
        23,
        22,
        [0, 1000],
        "batocera_gow.runtime.diagnostics.transport_probe",
        fields={
            "Uid": separator.join(["1000"] * 4),
            "Gid": separator.join(["1000"] * 4),
        },
    )

    class ProcWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return runtime_files.inspect()
            return super().request(value, timeout)

    world = ProcWorld(FakeClock())
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=runtime_files.inventory
        ),
    )
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is not None
    integrity = record(record(row["isolation"])["packaged_integrity"])
    assert integrity["inventory"] == runtime_files.inventory
    assert (
        record(record(integrity["inventory"])["/opt/gow-full-x86/runtime.py"])["uid"]
        == 0
    )
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize("field", ["Uid", "Gid"])
@pytest.mark.parametrize(
    "value",
    [
        pytest.param(Ellipsis, id="missing"),
        None,
        1000,
        True,
        [1000, 1000, 1000, 1000],
        "",
        "1000\t1000\t1000",
        "1000\t1000\t1000\t1000\t1000",
        "1000\t1000\t0\t1000",
        "-1000\t1000\t1000\t1000",
        "+1000\t1000\t1000\t1000",
        "1000x\t1000\t1000\t1000",
        "\uff11\uff10\uff10\uff10\t1000\t1000\t1000",
        "1000\n1000\t1000\t1000",
        "1000\t1000\t1000\t1000\n",
        "1000\r1000\t1000\t1000",
        "1000\v1000\t1000\t1000",
        "1000\f1000\t1000\t1000",
        "1000\0 1000\t1000\t1000",
        "1000\x1f1000\t1000\t1000",
        "1000\x7f1000\t1000\t1000",
        "1000\u00a01000\t1000\t1000",
    ],
)
def test_invalid_proc_credentials_deny_input_and_preserve_cleanup(
    tmp_path: Path, field: str, value: object
) -> None:
    """Only four matching ASCII decimal IDs cross the host credential boundary."""
    credential_value = value

    class InvalidCredentialsWorld(World):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if value.get("action") == "integrity":
                credential = record(sequence(result["credentials"])[0])
                if credential_value is Ellipsis:
                    credential.pop(field)
                else:
                    credential[field] = credential_value
                result["credentials"] = [credential]
            return result

    world = InvalidCredentialsWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is None
    assert row["report"] is None
    assert "input" not in world.effects
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["cases"][0]["cleanup"] == cleanup


def test_tabs_in_non_proc_literals_still_deny_the_input_gate(tmp_path: Path) -> None:
    """The proc-field exception cannot relax effective environment validation."""

    class TabbedEnvironmentWorld(World):
        def inspection(self, request: dict[str, object]) -> dict[str, object]:
            observed = super().inspection(request)
            container = record(observed["container"])
            configuration = record(container["Config"])
            configuration["Env"] = [
                *sequence(configuration["Env"]),
                "UNRELATED=not\tliteral",
            ]
            container["Config"] = configuration
            observed["container"] = container
            return observed

    world = TabbedEnvironmentWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is None
    assert "input" not in world.effects
    assert record(row["cleanup"])["status"] == "passed"
    assert record(row["cleanup"])["state_removed"] is True


def test_restricted_worker_and_approved_native_actors_open_input(
    tmp_path: Path, runtime_files: RuntimeFiles
) -> None:
    """Legacy nonzero bounding sets preserve the observed input authority gate."""
    status = runtime_files.root / "proc/22/status"
    status.write_text(
        status.read_text(encoding="utf-8").replace(
            "CapBnd:\t0000000000000000\n",
            "CapBnd:\t0000000000000001\n",
        ),
        encoding="utf-8",
    )

    class InspectedWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return runtime_files.inspect()
            return super().request(value, timeout)

    world = InspectedWorld(FakeClock())
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=runtime_files.inventory
        ),
    )
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    integrity = record(record(row["isolation"])["packaged_integrity"])
    assert integrity["inventory"] == runtime_files.inventory
    assert {record(v)["pid"] for v in sequence(integrity["credentials"])} == {
        7,
        22,
        23,
    }
    assert all(
        "CapBnd" not in record(credential)
        for credential in sequence(integrity["credentials"])
    )
    actors = [record(v) for v in sequence(integrity["uinput_actors"])]
    assert {v["pid"] for v in actors} == {22, 23}
    assert all(v["application_root_pid"] == 22 for v in actors)
    assert all(v["read_write"] is True for v in actors)
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize(
    "approved",
    [
        None,
        [],
        "22",
        [True],
        [0],
        [-1],
        ["22"],
        [22, 22],
        [99999],
        [23],
        [7, 22, 23],
    ],
)
def test_invalid_approval_cannot_borrow_capable_app_uid_process(
    runtime_files: RuntimeFiles, approved: object
) -> None:
    """Capability-free processes with device groups do not establish ancestry."""
    runtime_files.status["approved_process_ids"] = approved
    runtime_files.publish()
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_absent_approval_cannot_borrow_capable_app_uid_process(
    runtime_files: RuntimeFiles,
) -> None:
    """A missing ProcessTree approval field supplies no application authority."""
    del runtime_files.status["approved_process_ids"]
    runtime_files.publish()
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_restricted_unapproved_process_is_not_exempted_by_name(
    runtime_files: RuntimeFiles,
) -> None:
    """Only application approval changes device requirements, never worker spelling."""
    runtime_files.process(7, 1, [1000], "/usr/bin/unrelated-support")
    result = runtime_files.inspect()
    assert {record(v)["pid"] for v in sequence(result["credentials"])} == {7, 22, 23}
    assert {record(v)["pid"] for v in sequence(result["uinput_actors"])} == {22, 23}


@pytest.mark.parametrize("parent", [1, 7, 23, 99999])
def test_approved_probe_outside_live_application_branch_is_rejected(
    runtime_files: RuntimeFiles, parent: int
) -> None:
    """Approval numbers alone cannot authorize a sibling, cycle or foreign actor."""
    runtime_files.process(
        23, parent, [0, 1000], "batocera_gow.runtime.diagnostics.transport_probe"
    )
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_denied_approved_probe_cannot_borrow_root_or_unapproved_access(
    runtime_files: RuntimeFiles,
) -> None:
    """Even a capable approved runtime and extra capable sibling cannot mask denial."""
    runtime_files.process(
        23, 22, [1000], "batocera_gow.runtime.diagnostics.transport_probe"
    )
    runtime_files.process(
        24, 1, [0, 1000], "batocera_gow.runtime.diagnostics.transport_probe"
    )
    with pytest.raises(DiagnosticError, match="Native app cannot read/write uinput"):
        runtime_files.inspect()


@pytest.mark.parametrize("pid", [7, 23])
@pytest.mark.parametrize(
    "fields",
    [
        {"Uid": "1000 0 1000 1000"},
        {"Gid": "1000 0 1000 1000"},
        {"Uid": "2000 2000 2000 2000"},
        {"Gid": "2000 2000 2000 2000"},
        {"CapInh": "0000000000000001"},
        {"CapPrm": "0000000000000001"},
        {"CapEff": "0000000000000001"},
        {"CapAmb": "0000000000000001"},
        {"NoNewPrivs": "0"},
    ],
)
def test_worker_and_actor_privilege_checks_remain_mandatory(
    runtime_files: RuntimeFiles, pid: int, fields: dict[str, str]
) -> None:
    """Neither restricted support nor approved application roles waive credentials."""
    runtime_files.process(
        pid,
        1 if pid == 7 else 22,
        [1000] if pid == 7 else [0, 1000],
        "/opt/gow-full-x86/input_worker.py"
        if pid == 7
        else "batocera_gow.runtime.diagnostics.transport_probe",
        fields=fields,
    )
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_dead_approved_application_root_cannot_qualify_live_probe(
    runtime_files: RuntimeFiles,
) -> None:
    """A readable pidfd closes ancestry even when proc files and approval remain."""
    runtime_files.dead.add(22)
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("uinput_actors", None),
        ("uinput_actors", []),
        ("approved_process_ids", None),
        ("approved_process_ids", []),
        ("approved_process_ids", [22]),
        ("approved_process_ids", [True, 22, 23]),
    ],
)
def test_host_refuses_incomplete_actual_actor_evidence_before_input(
    tmp_path: Path, runtime_files: RuntimeFiles, field: str, value: object
) -> None:
    """Lost or unapproved actor evidence cannot be replaced by credential success."""
    actor_value = value

    class IncompleteActorsWorld(World):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                result = runtime_files.inspect()
                result[field] = actor_value
                return result
            return super().request(value, timeout)

    world = IncompleteActorsWorld(FakeClock())
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=runtime_files.inventory
        ),
    )
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is None
    assert "input" not in world.effects
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["cases"][0]["cleanup"] == cleanup


def test_normal_frontend_then_five_receiver_checks_wait_for_cleanup(
    tmp_path: Path,
) -> None:
    """A next case needs real observed absence, not just stop success."""
    world = World(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "visual review pending"
    assert world.effects.count("create") == 2
    assert world.effects.index("input") > world.effects.index("create")
    first_removed = world.effects.index("remove_state")
    second_create = world.effects.index("create", world.effects.index("create") + 1)
    assert first_removed < second_create
    rows = [record(v) for v in sequence(report["cases"])]
    receiver = record(rows[1]["report"])
    assert [record(r)["name"] for r in sequence(receiver["cases"])] == list(
        RECEIVER_CASES
    )
    output = tmp_path / "output" / ("1" * 32)
    assert len(list(output.rglob("*.png"))) == 6
    assert all(path.stat().st_mode & 0o077 == 0 for path in output.rglob("*"))
    for row in rows:
        for name, retained in record(row["captures"]).items():
            assert retained == name
            if name.endswith(".png"):
                assert (
                    output / str(row["artifact_directory"]) / name
                ).read_bytes() == fixture_png(width=1280, height=720)
            else:
                assert (output / str(row["artifact_directory"]) / name).is_file()


@pytest.mark.parametrize(
    "path",
    [
        "/dev/nvidia0",
        "/dev/nvidia12",
        "/dev/nvidiactl",
        "/dev/nvidia-modeset",
        "/dev/nvidia-uvm",
        "/dev/nvidia-uvm-tools",
        "/dev/nvidia-caps/nvidia-cap1",
        "/dev/dri/card0",
        "/dev/dri/renderD128",
    ],
)
def test_effective_native_gpu_devices_allow_inspected_input_gate(
    tmp_path: Path, path: str
) -> None:
    """Wolf GPU paths pass actual isolation consumption before the first lease."""
    world = World(FakeClock())
    world.devices.append(
        {"PathOnHost": path, "PathInContainer": path, "CgroupPermissions": "rwm"}
    )
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    assert row["isolation"] is not None
    actions = [request["action"] for request in world.requests]
    assert (
        actions.index("inspect") < actions.index("integrity") < actions.index("lease")
    )
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize(
    ("host_path", "container_path", "permissions"),
    [
        ("/dev/nvidiamodeset", "/dev/nvidiamodeset", "rwm"),
        ("/dev/nvidiauvm", "/dev/nvidiauvm", "rwm"),
        ("/dev/nvidiauvm-tools", "/dev/nvidiauvm-tools", "rwm"),
        ("/dev/nvidia-ctl", "/dev/nvidia-ctl", "rwm"),
        ("/dev/nvidia-uvm/foreign", "/dev/nvidia-uvm/foreign", "rwm"),
        ("/dev/nvidia-unknown", "/dev/nvidia-unknown", "rwm"),
        ("/dev/sda", "/dev/sda", "rwm"),
        ("/dev/nvidia0", "/dev/nvidia1", "rwm"),
        ("/dev/sda", "/dev/nvidia-uvm", "rwm"),
        ("/dev/nvidia-uvm", "/dev/sda", "rwm"),
        ("/dev/nvidia-uvm", "/dev/nvidia-uvm", "rwmx"),
    ],
)
def test_effective_unknown_or_mismatched_device_denies_input_and_still_cleans(
    tmp_path: Path, host_path: str, container_path: str, permissions: str
) -> None:
    """Rejected effective devices never obtain a lease or suppress owned cleanup."""
    world = World(FakeClock())
    world.devices.append(
        {
            "PathOnHost": host_path,
            "PathInContainer": container_path,
            "CgroupPermissions": permissions,
        }
    )
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    assert row["isolation"] is None
    assert row["report"] is None
    assert "input" not in world.effects
    assert not any(request["action"] == "integrity" for request in world.requests)
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    assert world.lobby is False
    assert world.container is False
    assert world.active is None
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects.index("remove_container") < world.effects.index("remove_state")
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["status"] == "failed"
    assert saved["cases"][0]["status"] == "failed"
    assert saved["cases"][0]["cleanup"] == cleanup


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sysname", "event77"),
        ("node", "/dev/input/input103"),
        ("node", "/dev/input/event77/foreign"),
        ("role", "shortcut"),
        ("source_pid", 99),
    ],
)
def test_frontend_rejects_unpinned_or_malformed_final_source(
    tmp_path: Path, field: str, value: object
) -> None:
    """Independent kernel identifiers still require approved live final ancestry."""
    world = World(FakeClock())
    world.final_source[field] = value
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    assert "Pinned frontend/final-source observation is incomplete" in sequence(
        row["errors"]
    )
    assert record(row["cleanup"])["state_removed"] is True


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


class NativeReceiversWithoutDiagnosticsWorld(NativeDisplayWorld):
    """Deliver all five native receiver rows without the missing eight-case proof."""

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        result = super().evidence(request)
        files = record(result["files"])
        if "transport-probe.json" not in files:
            return result
        probe = record(
            json.loads(base64.b64decode(text(files["transport-probe.json"])))
        )
        rows = [record(value) for value in sequence(probe["cases"])]
        for row in rows:
            capture = record(row["capture"])
            capture.update(
                mechanism="stock grim/wlr-screencopy",
                width=1280,
                height=720,
                producer_refresh=60,
                native_refresh=0,
            )
            row["capture"] = capture
        probe["cases"] = rows
        files["transport-probe.json"] = base64.b64encode(
            json.dumps(probe).encode()
        ).decode()
        result["files"] = files
        return result


def test_native_full_gate_rejects_five_receivers_without_eight_input_diagnostics(
    tmp_path: Path,
) -> None:
    """A frontend/menu challenge and five receiver passes cannot supply eight cases."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(
        tmp_path, NativeReceiversWithoutDiagnosticsWorld(), native_config=settings
    )
    rows = [record(value) for value in sequence(report["cases"])]
    receiver = record(rows[1]["report"])
    assert rows[0]["status"] == "visual review pending"
    assert [
        (record(value)["name"], record(value)["status"])
        for value in sequence(receiver["cases"])
    ] == [
        ("stock_combo_exit_held_and_pointer_reset", "passed"),
        ("stock_context_pointer_button", "passed"),
        ("context_switch_without_shortcut_leakage", "passed"),
        ("held_graceful_source_removal_and_recreation", "passed"),
        ("stock_command_once_per_stock_release", "passed"),
    ]
    assert receiver["not_run_cases"] == []
    assert report["cleanup_complete"] is True
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    assert report["acceptance_complete"] is False


def test_failed_selected_pointer_report_retains_its_pre_release_evidence(
    tmp_path: Path,
) -> None:
    """A verified earlier hop survives through private collection of a failed case."""
    name = "stock_context_pointer_button"
    reason = "timeout waiting for receiver stock context button press"
    trace = {
        "schema": 1,
        "status": "finish-unavailable",
        "preparation": {
            "route": "private-labwc-virtual-pointer",
            "status": "owned-receiver-motion",
            "expected_position": [853, 360],
            "motion": {
                "kind": "motion",
                "x": 853,
                "y": 360,
                "at_us": 18,
                "server_time_ms": 196,
            },
        },
        "x11_after_motion": {
            "route": "owned-x11-core-query-pointer",
            "status": "owned-receiver",
            "observed_ns": 1100,
        },
        "before_release": {
            "pad": {
                "coverage": "drained",
                "frames": [{"keys": [[316, 1], [304, 1]], "syn_us": 5}],
            }
        },
    }

    class PointerTimeoutWorld(NativeReceiversWithoutDiagnosticsWorld):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            result = super().evidence(request)
            files = record(result["files"])
            if "transport-probe.json" in files:
                producer = fixture_record(
                    json.loads(base64.b64decode(text(files["transport-probe.json"])))
                )
                producer.update(
                    status="failed",
                    selected_case=name,
                    cases=[
                        {
                            "name": name,
                            "status": "failed",
                            "error": reason,
                            "pointer_observation": trace,
                            "events": [],
                        }
                    ],
                    not_run_cases=[case for case in RECEIVER_CASES if case != name],
                )
                files["transport-probe.json"] = base64.b64encode(
                    json.dumps(producer).encode()
                ).decode()
                result["files"] = files
            return result

    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("receivers/" + name,)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    coordinator, report = execute(
        tmp_path, PointerTimeoutWorld(), native_config=settings
    )
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    row = record(sequence(record(case["report"])["cases"])[0])
    retained = (
        coordinator.artifacts.path
        / text(case["artifact_directory"])
        / "receivers-transport-probe.json"
    )
    assert row["error"] == reason
    assert row["pointer_observation"] == trace
    assert retained.stat().st_mode & 0o077 == 0
    assert json.loads(retained.read_bytes())["cases"] == [row]


@pytest.mark.parametrize(
    "damage",
    [
        None,
        ("pid", 99),
        ("observed_gl_context", "wrong"),
        ("log", "foreign.log"),
        ("missing_return_capture", True),
        ("missing_return_receipt", True),
        ("transport_changed", True),
        ("raw_node_authority", True),
        ("route", "foreign"),
        ("parent_keyboard_route", None),
        ("parent_pointer_route", None),
        ("compositor_pid", 99),
        ("unexpected_keyboard", True),
        ("unexpected_keyboard_root", True),
        ("capture_order", True),
    ],
)
def test_display_scope_retains_independent_render_and_integrity_gates(
    tmp_path: Path, damage: tuple[str, object] | None
) -> None:
    """Narrow rendering success still requires complete independent proof."""
    world = NativeDisplayWorld()
    if damage and damage[0] in (
        "route",
        "parent_keyboard_route",
        "parent_pointer_route",
        "compositor_pid",
    ):
        world.native_input[damage[0]] = damage[1]
    else:
        world.damage = damage
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/display",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
        frontend_scope="display",
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert report["status"] == ("visual review pending" if damage is None else "failed")
    assert report["frontend_scope"] == "display"
    assert report["frontend_keyboard"] == "not-run"
    assert report["full_frontend_receiver_gate"] is False
    assert "keyboard-arm" not in world.effects
    assert all(
        request.get("keyboard_diagnostic") is not True for request in world.requests
    )


@pytest.mark.parametrize("scope", ["unknown", "display"])
def test_frontend_scope_rejects_invalid_or_legacy_selection(scope: str) -> None:
    """Unsupported API selection fails before any native effect."""
    with pytest.raises(NativeError):
        dataclasses.replace(config(("frontend/full",)), frontend_scope=scope)


@pytest.mark.parametrize("release", ["43.1", "44"])
@pytest.mark.parametrize("fault", ["none", "withhold_report", "bad_isolation"])
def test_native_debug_preserves_case_predicates_and_deadlines(
    tmp_path: Path, release: str, fault: str
) -> None:
    """The current caller consumes each policy without relaxing failure or time."""
    observations: list[tuple[object, ...]] = []
    for debug in ("0", "1"):
        world = NativeDisplayWorld() if release == "44" else World(FakeClock())
        world.debug = debug
        if fault != "none":
            setattr(world, fault, True)
        configuration = config(("frontend/full",))
        if release == "44":
            selection = ImageSelection("44", "v3", "stock-labwc")
            configuration = dataclasses.replace(
                configuration,
                image_selection=selection,
                catalog=load_catalog(
                    Path("tests/assets/media/stock-es_systems-v44.cfg"),
                    selection=selection,
                ),
                requested_mode=ProducerMode(width=1280, height=720, refresh=60),
            )
        coordinator, report = execute(
            tmp_path / debug,
            world,
            native_config=dataclasses.replace(configuration, debug=debug),
        )
        assert report["status"] == (
            "visual review pending" if fault == "none" else "failed"
        )
        assert report["cleanup_complete"] is True
        assert coordinator.config.budgets == configuration.budgets
        created = next(row for row in world.requests if row["action"] == "create")
        runner = record(record(created["payload"])["runner"])
        assert [
            value
            for value in sequence(runner["env"])
            if text(value).startswith("GOW_DEBUG=")
        ] == ["GOW_DEBUG=" + debug]
        row = record(sequence(report["cases"])[0])
        observations.append(
            (
                report["status"],
                row["status"],
                row["cleanup"],
                world.effects,
                [request["action"] for request in world.requests],
                world.clock.now(),
            )
        )
        if fault == "bad_isolation":
            assert "input" not in world.effects
        elif fault == "withhold_report":
            assert world.clock.now() >= configuration.budgets.scenario
    assert observations[0] == observations[1]


@pytest.mark.parametrize("debug", ["0", "1"])
@pytest.mark.parametrize("effective", ["missing", "opposite", "duplicate"])
def test_native_debug_mismatch_refuses_input_and_retains_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, debug: str, effective: str
) -> None:
    """Effective container policy must match the deliberately selected runner policy."""
    world = World(FakeClock())
    original = world.inspection

    def inspect(request: dict[str, object]) -> dict[str, object]:
        result = original(request)
        container = record(result["container"])
        configuration = record(container["Config"])
        environment = sequence(configuration["Env"])
        if effective == "duplicate":
            environment = [*environment, "GOW_DEBUG=" + debug]
        else:
            environment = [
                value
                for value in environment
                if not text(value).startswith("GOW_DEBUG=")
            ]
            if effective == "opposite":
                environment.append("GOW_DEBUG=" + ("1" if debug == "0" else "0"))
        configuration["Env"] = environment
        container["Config"] = configuration
        result["container"] = container
        return result

    monkeypatch.setattr(world, "inspection", inspect)
    _, report = execute(
        tmp_path,
        world,
        native_config=dataclasses.replace(config(("frontend/full",)), debug=debug),
    )
    assert report["status"] == "failed"
    assert report["cleanup_complete"] is True
    assert "input" not in world.effects
    assert "remove_state" in world.effects


def test_actual_native_producer_reaches_maintained_host_isolation_gate(
    tmp_path: Path,
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real inspector observations, not copied credentials, reach host inspect."""
    runtime_files.native(monkeypatch)
    runtime_files.child(71)

    class ProcNativeWorld(NativeDisplayWorld):
        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return runtime_files.inspect()
            return super().request(value, timeout)

    world = ProcNativeWorld()
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        inventory=runtime_files.inventory,
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
    )
    with closing(Artifacts(tmp_path / "output", "1" * 32)) as artifacts:
        coordinator = Coordinator(settings, world, world.clock, artifacts, "1" * 32)
        deadline = world.clock.now() + 2
        coordinator.preflight = coordinator.call("preflight", deadline)
        coordinator.wolf_id = text(coordinator.preflight["wolf_id"])
        coordinator.active_definition = get_case("frontend/full")
        case = coordinator.make_case("frontend")
        case.pin = record(coordinator.call("allocate", deadline, case)["pin"])
        case.create_dispatched = True
        coordinator.call("create", deadline, case, payload=case.payload)
        coordinator.inspect(case, deadline)
        observed = record(record(case.isolation)["packaged_integrity"])
        assert observed["inventory"] == runtime_files.inventory
        installed = record(
            record(observed["inventory"])["/opt/gow-full-x86/runtime.py"]
        )
        assert installed["uid"] == 0
        assert type(installed["uid"]) is int
        assert installed["size"] == len(b"packaged runtime fixture\n")
        assert installed["link"] == ""
        credentials = [
            record(credential) for credential in sequence(observed["credentials"])
        ]
        assert {credential["pid"] for credential in credentials} == {22, 23, 24, 71}
        assert all(
            credential["CapBnd"] == "0000000000000000" for credential in credentials
        )


class FrontendLifetimeWorld(NativeDisplayWorld):
    """Create a real owned child only after the initial independent inspection.

    Docker, stock rendering, proc metadata and input devices are modeled.
    The child creation/exit, inspector execution, pidfds and artifact writes
    are real. Approval comes from the inspector, never the producer's PID.
    """

    def __init__(self, runtime: RuntimeFiles, fault: str = "none") -> None:
        """Keep initial/current observations separate from producer evidence."""
        super().__init__()
        self.runtime: RuntimeFiles = runtime
        self.fault: str = fault
        self.frontend: subprocess.Popen[bytes] | None = None
        self.inspections: list[dict[str, object]] = []
        self.native_input = dict(runtime.status)
        self.final_source = record(sequence(runtime.status["sources"])[0])
        self.lifetime: dict[str, object] = {}
        self.changed: bool = False
        if fault.startswith("early-"):
            self.frontend = runtime.child(71)
        if fault == "initial-credentials":
            runtime.process(
                pid=22,
                parent=1,
                groups=[1000],
                command="/opt/gow-full-x86/startup.py",
                fields={"CapBnd": "0000000000000001"},
            )

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Use the actual packaged inspector and launch only at the input gate."""
        if value.get("action") == "integrity":
            try:
                observed = self.runtime.inspect()
            except DiagnosticError as error:
                raise NativeError(str(error)) from error
            self.inspections.append(observed)
            return observed
        if value.get("action") == "lease":
            self.lifetime["initial_approved"] = self.inspections[0][
                "approved_process_ids"
            ]
        result = super().request(value, timeout)
        if value.get("action") == "lease" and self.frontend is None:
            self.frontend = self.runtime.child(71)
            self.lifetime.update(
                {
                    "kernel_pid": self.frontend.pid,
                    "kernel_stat": Path(f"/proc/{self.frontend.pid}/stat").read_text(
                        encoding="utf-8"
                    ),
                    "created_after_initial_inspection": bool(self.inspections),
                }
            )
        return result

    @override
    def _keyboard_root(
        self,
        source: dict[str, object],
        configuration: dict[str, object],
        history: list[dict[str, object]],
    ) -> dict[str, object]:
        result = super()._keyboard_root(
            source=source, configuration=configuration, history=history
        )
        receipt = record(result["receipt"])
        observations = record(receipt["observations"])
        for name in ("details_admitted", "details_withdrawn"):
            observations[name] = dict(
                record(observations[name]), pid=self.final_source["source_pid"]
            )
        receipt["observations"] = observations
        result["receipt"] = receipt
        return result

    @override
    def _consumer_evidence(
        self, files: dict[str, object], capture: dict[str, object]
    ) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
        consumers, captures = super()._consumer_evidence(files, capture)
        for consumer in consumers:
            consumer["process"] = dict(record(consumer["process"]), ancestor=23)
            if consumer["display_protocol"] == "x11":
                window = record(consumer["x11_window"])
                window["listener"] = dict(
                    record(window["listener"]), pid=23, start=2300
                )
                consumer["x11_window"] = window
        return consumers, captures

    def _change_lifetime(self) -> None:
        """Withdraw/replace one real process or damage independent proc facts."""
        if self.changed:
            return
        self.changed = True
        if self.fault.removeprefix("early-") in ("missing", "replaced"):
            assert self.frontend is not None
            self.frontend.terminate()
            self.frontend.wait(timeout=5)
            self.lifetime["original_reaped"] = True
            if self.fault.removeprefix("early-") == "replaced":
                self.runtime.child(72)
        elif self.fault == "foreign":
            self.runtime.process(
                pid=71,
                parent=99999,
                groups=[1000],
                command="/usr/bin/owned-native-child",
            )
        elif self.fault == "credentials":
            self.runtime.process(
                pid=71,
                parent=23,
                groups=[1000],
                command="/usr/bin/owned-native-child",
                fields={"CapBnd": "0000000000000001"},
            )
        elif self.fault == "late-isolation":
            self.bad_isolation = True

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Publish the producer's original identity, even after its child is lost."""
        result = super().evidence(request)
        files = record(result["files"])
        if "frontend-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["frontend-probe.json"])))
        )
        for name in ("frontend", "returned_frontend"):
            report[name] = dict(record(report[name]), pid=71, start=7100, ancestor=23)
        files["frontend-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        result["files"] = files
        self._change_lifetime()
        return result


def frontend_lifetime_run(
    root: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> dict[str, object]:
    """Exercise public coordinator acceptance and preserve actual process cleanup."""
    descriptors = {path.name for path in Path("/proc/self/fd").iterdir()}
    runtime = RuntimeFiles(root / "inspection", monkeypatch)
    try:
        runtime.native(monkeypatch)
        world = FrontendLifetimeWorld(runtime, fault)
        selection = ImageSelection(
            release="44", cpu_variant="v3", display_backend="stock-labwc"
        )
        settings = dataclasses.replace(
            config(("frontend/full",)),
            inventory=runtime.inventory,
            image_selection=selection,
            catalog=load_catalog(
                Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
            ),
            requested_mode=ProducerMode(width=1280, height=720, refresh=60),
        )
        _, report = execute(root, world, native_config=settings)
    finally:
        runtime.close()
    return {
        "report": report,
        "inspections": world.inspections,
        "lifetime": world.lifetime,
        "children_reaped": not runtime.children,
        "descriptors_restored": descriptors
        == {path.name for path in Path("/proc/self/fd").iterdir()},
        "boundary": "Modeled Docker/stock/GPU/proc/input; real child/pidfd/files",
    }


def test_late_owned_frontend_joins_current_independent_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Frontend success must not depend on being born before the startup gate."""
    observed = frontend_lifetime_run(
        root=tmp_path, monkeypatch=monkeypatch, fault="none"
    )
    report = record(observed["report"])
    assert report["status"] == "visual review pending"
    row = record(sequence(report["cases"])[0])
    isolation = record(row["isolation"])
    initial = record(record(isolation["initial"])["packaged_integrity"])
    current = record(isolation["packaged_integrity"])
    assert initial["inventory"] == current["inventory"]
    assert (
        record(record(current["inventory"])["/opt/gow-full-x86/runtime.py"])["uid"] == 0
    )
    assert 71 not in sequence(
        record(record(isolation["initial"])["packaged_integrity"])[
            "approved_process_ids"
        ]
    )
    assert 71 in sequence(
        record(isolation["packaged_integrity"])["approved_process_ids"]
    )
    assert record(row["cleanup"])["status"] == "passed"
    assert observed["children_reaped"] is True
    assert observed["descriptors_restored"] is True


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "replaced",
        "early-missing",
        "early-replaced",
        "foreign",
        "credentials",
        "initial-credentials",
        "late-isolation",
    ],
)
def test_current_frontend_refusal_cannot_borrow_an_earlier_valid_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """A vanished/replaced/foreign app or lost confinement never becomes success."""
    observed = frontend_lifetime_run(
        root=tmp_path, monkeypatch=monkeypatch, fault=fault
    )
    report = record(observed["report"])
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    assert "Incomplete packaged integrity/input observations" not in sequence(
        row["errors"]
    )
    assert record(row["cleanup"])["status"] == "passed"
    assert observed["children_reaped"] is True
    assert observed["descriptors_restored"] is True
    if fault == "initial-credentials":
        assert observed["lifetime"] == {}
    else:
        lifetime = record(observed["lifetime"])
        producer = record(row["report"])
        assert (71 in sequence(lifetime["initial_approved"])) is fault.startswith(
            "early-"
        )
        if not fault.startswith("early-"):
            assert lifetime["created_after_initial_inspection"] is True
        assert producer["frontend"] == producer["returned_frontend"]
        assert record(producer["frontend"])["pid"] == 71
        assert record(producer["frontend"])["start"] == 7100
    if fault.removeprefix("early-") in ("missing", "replaced"):
        isolation = record(row["isolation"])
        initial = record(record(isolation["initial"])["packaged_integrity"])
        current = record(isolation["packaged_integrity"])
        assert initial["inventory"] == current["inventory"]
        assert (71 in sequence(initial["approved_process_ids"])) is fault.startswith(
            "early-"
        )
        assert 71 not in sequence(current["approved_process_ids"])
        if fault.endswith("replaced"):
            assert 72 in sequence(current["approved_process_ids"])


@pytest.mark.parametrize(
    "damage",
    [
        None,
        ("raw_node_authority", True),
        ("pid", 99),
        ("active_app_id", "foreign"),
        ("producer_refresh", 60),
        ("mechanism", "authenticated-libX11-XGetImage-stock-Pillow"),
        ("observed_gl_context", "not-the-requested-context"),
        ("display_protocol", "wayland"),
        ("x11_fallback", True),
        ("x11_window", None),
        ("x11_window_pid", 99),
        ("x11_window_start", 3999),
        ("x11_window_window", 0),
        ("x11_window_active", False),
        ("x11_listener_pid", 99),
        ("x11_listener_start", 2399),
        ("x11_listener_executable", "/foreign/labwc"),
        ("x11_listener_authentication", "requested-environment"),
        ("executable", "/foreign/retroarch"),
        ("log", "foreign.log"),
        ("initialization_candidate", False),
        ("visual_review", "accepted"),
        ("old_initialization_only", True),
        ("returned_pid", 99),
        ("returned_ready_flag_identity", [1, 3, 1000]),
        ("returned_active_app_id", "foreign"),
        ("returned_ancestor", 99),
        ("returned_initialization_candidate", False),
        ("missing_return_capture", True),
        ("missing_return_receipt", True),
        ("return_width", 2),
        ("transport_changed", True),
        ("missing_return_frontend", True),
    ],
)
def test_native_frontend_uses_separate_identity_input_and_capture_contract(
    tmp_path: Path, damage: tuple[str, object] | None
) -> None:
    """Native success needs actual input confinement and its own capture mechanism."""
    world = NativeDisplayWorld()
    world.damage = damage
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert report["status"] == ("visual review pending" if damage is None else "failed")
    row = record(sequence(report["cases"])[0])
    assert record(row["cleanup"])["status"] == "passed"
    if damage is None:
        created = next(item for item in world.requests if item["action"] == "create")
        payload = record(created["payload"])
        video = record(payload["video_settings"])
        assert (video["width"], video["height"], video["refresh_rate"]) == (
            1280,
            720,
            60,
        )
        observed = record(row["report"])
        frontend = record(observed["frontend"])
        assert frontend["initialization_candidate"] is True
        assert frontend["visual_review"] == "pending"
        assert "completed_initialization" not in frontend
        assert observed["returned_frontend"] == frontend
        names = [record(item)["path"] for item in sequence(observed["captures"])]
        assert names[0] == "frontend-ready.png"
        assert set(names) == {
            "frontend-ready.png",
            "retroarch-wayland.png",
            "retroarch-x11.png",
            "frontend-returned.png",
            "frontend-keyboard-before.png",
            "frontend-keyboard-after-1.png",
            "frontend-keyboard-after-2.png",
        }
        assert (
            names.index("frontend-keyboard-before.png")
            < names.index("frontend-keyboard-after-1.png")
            < names.index("frontend-keyboard-after-2.png")
            < min(
                names.index("retroarch-wayland.png"), names.index("retroarch-x11.png")
            )
        )
        assert "frontend-frontend-returned.png" in record(row["captures"])
        challenge = record(observed["keyboard_source"])
        assert challenge["visual_review"] == "pending"
        assert challenge["shortcut_transition"] == "pending-visual-review"
        assert world.effects.index("keyboard-arm") < world.effects.index("input")
    elif damage[0] == "raw_node_authority":
        assert "input" not in world.effects


@pytest.mark.parametrize(
    ("order", "passed"),
    [
        (["wayland", "x11", "returned"], True),
        (["x11", "wayland", "returned"], True),
        (["wayland", "returned", "x11"], False),
    ],
)
def test_native_capture_order_checks_frontend_return_after_each_overlay(
    tmp_path: Path, order: list[str], *, passed: bool
) -> None:
    """Overlay enumeration order is irrelevant; return must follow both consumers."""

    class ReorderedWorld(NativeDisplayWorld):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            result = super().evidence(request)
            files = record(result["files"])
            if "frontend-probe.json" not in files:
                return result
            observed = record(
                json.loads(base64.b64decode(text(files["frontend-probe.json"])))
            )
            captures = [record(value) for value in sequence(observed["captures"])]
            by_name = {text(value["path"]): value for value in captures}
            names = [
                "frontend-returned.png"
                if name == "returned"
                else f"retroarch-{name}.png"
                for name in order
            ]
            observed["captures"] = [
                value for value in captures if value["path"] not in names
            ] + [by_name[name] for name in names]
            files["frontend-probe.json"] = base64.b64encode(
                json.dumps(observed).encode()
            ).decode()
            result["files"] = files
            return result

    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, ReorderedWorld(), native_config=settings)
    assert report["status"] == ("visual review pending" if passed else "failed")
    row = record(sequence(report["cases"])[0])
    assert record(row["cleanup"])["status"] == "passed"


def damage_keyboard_root(root: dict[str, object], fault: str) -> None:
    """Corrupt one independently authenticated transport field, not kernel behavior."""
    receipt = record(root["receipt"])
    observations = record(receipt["observations"])
    if fault == "wrong-root-binding":
        root["binding"] = {"image": "sha256:" + "f" * 64}
    elif fault == "still-live":
        root["source_live"] = True
    elif fault == "extra-creator":
        history = [record(item) for item in sequence(receipt["root_phases"])]
        history[1]["creators"] = [
            *sequence(history[1]["creators"]),
            {"pid": 1, "fd": 99},
        ]
        receipt["root_phases"] = history
    elif fault == "held-final":
        receipt["cleanup"] = dict(record(receipt["cleanup"]), final_neutral=False)
    elif fault == "repeated-edge":
        observations["raw"] = [[100, 139, 1], [200, 139, 1], [300, 139, 0]]
    elif fault == "wrong-context":
        details = record(observations["details_admitted"])
        details["context"] = ["emulationstation", {"menu": 58}]
        observations["details_admitted"] = details
    elif fault == "mapping-remains":
        observations["details_withdrawn"] = observations["details_admitted"]
    elif fault == "different-final":
        root["final"] = dict(record(root["final"]), node="/dev/input/event79")
    receipt["observations"] = observations
    root["receipt"] = receipt


def damage_keyboard_ui(report: dict[str, object], fault: str) -> None:
    """Distinguish stale matching capture receipts from a forbidden semantic pass."""
    challenge = record(report["keyboard_source"])
    if fault == "stale-after":
        after = [record(item) for item in sequence(challenge["after"])]
        after[0]["captured_monotonic_ns"] = 5
        challenge["after"] = after
        captures = [record(item) for item in sequence(report["captures"])]
        for capture in captures:
            if capture.get("path") == after[0].get("path"):
                capture["captured_monotonic_ns"] = 5
        report["captures"] = captures
    else:
        challenge["visual_review"] = "accepted"
        challenge["shortcut_transition"] = "passed"
    report["keyboard_source"] = challenge


def test_native_keyboard_keeps_lease_while_collecting_live_evidence(
    tmp_path: Path,
) -> None:
    """Serial read-only calls cannot consume the whole live keyboard lease."""

    class DelayedKeyboardWorld(NativeDisplayWorld):
        expires: float | None = None
        observed_live: bool = False
        grant_lost: bool = False

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            action = value["action"]
            if self.running and action in ("snapshot", "collect", "lease"):
                self.clock.sleep(3.5)
                if self.expires is not None and self.clock.now() >= self.expires:
                    self.grant_lost = True
            response = super().request(value, timeout)
            if action == "lease":
                self.expires = self.clock.now() + float(str(value["lease_seconds"]))
            elif action == "revoke":
                self.expires = None
            return response

        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            if self.grant_lost:
                message = "Keyboard holder lost its renewable lease"
                raise NativeError(message)
            if self.leased and not self.observed_live:
                self.observed_live = True
                return {"files": {}}
            return super().evidence(request)

    world = DelayedKeyboardWorld()
    settings = config(("frontend/full",))
    settings = dataclasses.replace(
        settings,
        image_selection=world.image_selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=world.image_selection,
        ),
        budgets=dataclasses.replace(
            settings.budgets, call=5, startup=30, scenario=60, lease=10
        ),
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert world.observed_live
    assert not world.grant_lost
    assert report["status"] == "visual review pending"
    assert report["cleanup_complete"] is True


@pytest.mark.parametrize(
    "fault",
    [
        "missing-root",
        "missing-app",
        "wrong-root-binding",
        "still-live",
        "extra-creator",
        "held-final",
        "repeated-edge",
        "wrong-context",
        "mapping-remains",
        "different-final",
        "stale-after",
        "automatic-visual-pass",
    ],
)
def test_keyboard_protocol_rejects_unbound_or_incomplete_proof_and_keeps_cleanup(
    tmp_path: Path, fault: str
) -> None:
    """Protocol refusals do not claim kernel delivery or bypass owned teardown."""

    class DamagedKeyboardWorld(NativeDisplayWorld):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            result = super().evidence(request)
            if "keyboard_source" not in result:
                return result
            root = record(result["keyboard_source"])
            files = record(result["files"])
            report = record(
                json.loads(base64.b64decode(text(files["frontend-probe.json"])))
            )
            if fault == "missing-root":
                result.pop("keyboard_source")
            elif fault == "missing-app":
                report.pop("keyboard_source")
            elif fault in ("stale-after", "automatic-visual-pass"):
                damage_keyboard_ui(report, fault)
            else:
                damage_keyboard_root(root, fault)
            if fault != "missing-root":
                result["keyboard_source"] = root
            files["frontend-probe.json"] = base64.b64encode(
                json.dumps(report).encode()
            ).decode()
            result["files"] = files
            return result

    world = DamagedKeyboardWorld()
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(("frontend/full",)),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, world, native_config=settings)
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    assert case["status"] == "failed"
    assert record(case["cleanup"])["status"] == "passed"
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects.index("remove_container") < world.effects.index("remove_state")
    assert "frontend-frontend-keyboard-before.png" in record(case["captures"])


def test_owned_container_departure_ends_startup_without_opening_input(
    tmp_path: Path,
) -> None:
    """A known startup exit is a case failure, not uncertainty about creation."""

    class ExitedDuringStartup(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            if self.running and not self.leased:
                self.running = self.container = self.lobby = False
                return {"files": {}}
            return super().evidence(request)

    world = ExitedDuringStartup(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    assert sequence(row["errors"])[0] == (
        "Owned container exited before startup completed"
    )
    assert record(row["cleanup"])["status"] == "passed"
    assert "input" not in world.effects
    assert report["cleanup_complete"] is True


def test_saved_case_retains_primary_failure_before_late_collection(
    tmp_path: Path,
) -> None:
    """A case-local collection failure does not erase the primary diagnostic."""

    class LateCollectionWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            if request.get("observe_incomplete") is True:
                self.clock.sleep(30)
            return super().evidence(request)

    world = LateCollectionWorld(FakeClock())
    world.invalid_compression = True
    coordinator, report = execute(tmp_path, world, selectors=("frontend/full",))
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert record(row["cleanup"])["status"] == "passed"
    path = coordinator.artifacts.path / "report.json"
    context = json.loads(path.with_name("run-context.json").read_bytes())
    assert record(row["original_failure"])["message"] == (
        "Capture PNG has invalid compressed data"
    )
    assert context["original_failure"] == row["original_failure"]
    assert context["secondary_failures"][0]["operation"] == "collect"
    assert context["secondary_failures"][0] in sequence(row["diagnostic_failures"])
    assert validate_saved_run(path) == report

    # A claimed local failure cannot excuse an unmatched original operation.
    operation = next(
        value
        for value in context["operations"]
        if value["status"] == "entered" and value["operation"] == "collect"
    )
    operation["case_id"] = "transport/lifecycle"
    path.with_name("run-context.json").write_text(json.dumps(context), encoding="utf-8")
    with pytest.raises(NativeError, match="shared ownership or prerequisite"):
        validate_saved_run(path)


def test_crc_valid_invalid_compression_cannot_suppress_teardown_or_final_report(
    tmp_path: Path,
) -> None:
    """Decoder failure during both collection phases preserves independent cleanup."""
    world = World(FakeClock())
    world.invalid_compression = True
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["status"] == "failed"
    errors = sequence(row["errors"])
    assert "Capture PNG has invalid compressed data" in errors
    assert "Evidence collection: Capture PNG has invalid compressed data" in errors
    assert record(row["cleanup"])["status"] == "passed"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects.index("remove_container") < world.effects.index("remove_state")
    saved = json.loads(
        (tmp_path / "output" / ("1" * 32) / "report.json").read_text(encoding="utf-8")
    )
    assert saved["status"] == "failed"
    assert saved["cases"][0]["cleanup"]["state_removed"] is True


def test_family_activity_is_preserved_without_blocking_owned_cases(
    tmp_path: Path,
) -> None:
    """A foreign session alone does not authorize refusal or family-app mutation."""
    world = World(FakeClock())
    world.busy = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "visual review pending"
    assert world.busy is True
    assert world.effects.count("create") == 2
    assert world.effects.count("remove_state") == 2


@pytest.mark.parametrize("running", [False, True])
def test_foreign_container_binding_the_owned_home_stops_input(
    tmp_path: Path, *, running: bool
) -> None:
    """A stopped container can still reference owned state and is not harmless."""

    class CollisionWorld(World):
        def snapshot(self) -> dict[str, object]:
            observed = super().snapshot()
            if self.active is not None:
                containers = sequence(observed["containers"])
                containers.append(
                    {
                        "id": "b" * 64,
                        "owner": "foreign-owner",
                        "home": [
                            str(
                                Path("/etc/wolf/test-runs")
                                / text(self.active["case_id"])
                            )
                        ],
                        "native": True,
                        "running": running,
                        "paused": False,
                    }
                )
                observed["containers"] = containers
            return observed

    world = CollisionWorld(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert "input" not in world.effects
    assert world.effects.count("create") == 1
    assert record(sequence(report["cases"])[1])["status"] == "not-run"


def test_unhealthy_native_service_prevents_all_allocation_and_input(
    tmp_path: Path,
) -> None:
    """Actual infrastructure failure is nonpassing even with no unrelated session."""
    world = World(FakeClock())
    world.health_failure = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert world.effects == []
    rows = [record(value) for value in sequence(report["cases"])]
    assert [row["status"] for row in rows] == ["failed", "not-run"]
    failure = record(rows[0]["original_failure"])
    assert failure["operation"] == "preflight"
    assert failure["message"] == "Native Wolf/Pulse health or service identity failed"


@pytest.mark.parametrize(
    "fault",
    [
        "missing-route",
        "foreign-app",
        "lingering-route",
        "measured-latency",
        "invalid-latency",
        "protected-change",
    ],
)
def test_live_pulse_preservation_keeps_cleanup_and_private_evidence(
    tmp_path: Path, fault: str
) -> None:
    """Reject unproven ownership and withdrawal without masking real cleanup."""

    class FaultyPulseWorld(World):
        @override
        def inspection(self, request: dict[str, object]) -> dict[str, object]:
            result = super().inspection(request)
            if fault == "foreign-app":
                container = record(result["container"])
                configuration = record(container["Config"])
                configuration["Env"] = [
                    value
                    for value in sequence(configuration["Env"])
                    if not text(value).startswith("PULSE_SINK=")
                ] + ["PULSE_SINK=virtual_sink_unrelated"]
                container["Config"] = configuration
                result["container"] = container
            return result

        @override
        def snapshot(self) -> dict[str, object]:
            snapshot = super().snapshot()
            health = record(snapshot["health"])
            if self.running and fault == "missing-route":
                health["pulse_audio"] = observe(pulse_response(FIXTURE_PULSE_SERVER))
            if self.leased and not self.running and fault == "lingering-route":
                health["pulse_audio"] = observe(pulse_with_lobby())
            if (
                self.leased
                and self.running
                and fault in ("measured-latency", "invalid-latency", "protected-change")
            ):
                response = pulse_with_lobby()
                rows = fixture_rows(response["sinks"])
                rows[0]["latency"] = {
                    "actual": False if fault == "invalid-latency" else 5510.0,
                    "configured": 5000.0,
                }
                fixture_rows(response["sources"])[0]["state"] = "IDLE"
                fixture_rows(response["modules"])[1]["usage_counter"] = "3"
                if fault == "protected-change":
                    rows[0]["description"] = "Changed protected sink"
                response["sinks"] = rows
                health["pulse_audio"] = observe(response)
            snapshot["health"] = health
            return snapshot

    world = FaultyPulseWorld(FakeClock())
    coordinator, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    path = coordinator.artifacts.path / "report.json"
    if fault == "measured-latency":
        assert report["status"] == "passed"
        assert validate_saved_run(path) == report
        return
    assert report["status"] == "failed"
    with pytest.raises(NativeError, match="Saved shared-run failure is unresolved"):
        validate_saved_run(path)
    (row,) = [record(value) for value in sequence(report["cases"])]
    assert record(row["cleanup"])["status"] == "passed"
    if fault in ("missing-route", "foreign-app"):
        assert "input" not in world.effects
        assert report["interruption"] == (
            "Running owned lobby has no unique original configured Pulse route"
            if fault == "missing-route"
            else "Pulse route is unproven for the inspected owned container"
        )
    else:
        assert row["behavior"] == "passed"
        assert any(
            record(failure)["operation"] == "service-preservation"
            for failure in sequence(row["diagnostic_failures"])
        )
    assert all(
        (coordinator.artifacts.path / text(origin)).is_file()
        for origin in sequence(report["service_health_observations"])
    )


@pytest.mark.parametrize("selector", ["transport/lifecycle", "transport"])
def test_live_selected_session_restores_idle_pulse_fallback(
    tmp_path: Path, selector: str
) -> None:
    """A Wolf lobby temporarily replaces the real idle default in both readers."""

    class IdlePulseWorld(World):
        @override
        def snapshot(self) -> dict[str, object]:
            snapshot = super().snapshot()
            active = self.lobby and self.running
            response = (
                pulse_replacing_fallback()
                if active
                else pulse_idle_fallback(
                    owner=34 if self.leased else 12,
                    rate=48000 if self.leased else 44100,
                )
            )
            snapshot["health"] = {
                **record(snapshot["health"]),
                "pulse_audio": observe(response),
            }
            return snapshot

    coordinator, report = execute(
        tmp_path, IdlePulseWorld(FakeClock()), selectors=(selector,)
    )
    assert report["status"] == "passed"
    assert validate_saved_run(coordinator.artifacts.path / "report.json") == report


@pytest.mark.parametrize("persistent", [False, True], ids=["delayed", "persistent"])
def test_live_pulse_withdrawal_shares_cleanup_deadline(
    tmp_path: Path, *, persistent: bool
) -> None:
    """Wolf may remove the sink after Docker and the lobby are already gone."""

    class DelayedPulseWorld(World):
        first_empty: float | None = None

        @override
        def snapshot(self) -> dict[str, object]:
            snapshot = super().snapshot()
            if not self.leased:
                return snapshot
            now = self.clock.now()
            if not self.lobby and not self.container and self.first_empty is None:
                self.first_empty = now
            if persistent or self.first_empty is None or now - self.first_empty < 1.0:
                response = pulse_with_lobby()
                if not self.running:
                    response["routes"] = sequence(response["routes"])[:1]
                snapshot["health"] = {
                    **record(snapshot["health"]),
                    "pulse_audio": observe(response),
                }
            return snapshot

    world = DelayedPulseWorld(FakeClock())
    coordinator, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    (row,) = sequence(report["cases"])
    cleanup = record(record(row)["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["state_removed"] is True
    assert world.effects.count("create") == 1
    assert world.effects.count("remove_container") == 1
    assert world.effects.count("remove_state") == 1
    assert world.first_empty is not None
    # The first container-removal poll already used 0.5s of the 4s budget.
    assert world.clock.now() - world.first_empty == (3.5 if persistent else 1.0)
    path = coordinator.artifacts.path / "report.json"
    if persistent:
        assert report["status"] == "failed"
        assert report["interruption"] == (
            "Owned Pulse lobby route is still present after teardown"
        )
        with pytest.raises(NativeError, match="Saved shared-run failure is unresolved"):
            validate_saved_run(path)
    else:
        assert report["status"] == "passed"
        assert validate_saved_run(path) == report


@pytest.mark.parametrize(
    "fault", ["late_contention", "discovery_loss", "change_identity"]
)
def test_late_activity_or_lost_discovery_stops_subsequent_input_and_cases(
    tmp_path: Path, fault: str
) -> None:
    """Interruptions do not delete foreign resources or start another case."""
    world = World(FakeClock())
    setattr(world, fault, True)
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert report["interruption"] is not None
    assert world.effects.count("create") == 1
    assert world.effects.count("input") == 1
    assert "release" in world.effects
    assert record(sequence(report["cases"])[1])["status"] == "not-run"


@pytest.mark.parametrize(
    "fault",
    [
        "bad_isolation",
        "bad_report",
        "missing_receiver",
        "capture_loss",
        "withhold_report",
        "fail_collect",
    ],
)
def test_failed_prerequisite_assertion_or_evidence_cannot_pass(
    tmp_path: Path, fault: str
) -> None:
    """Malformed/missing assertions and evidence are not repaired by cleanup."""
    world = World(FakeClock())
    setattr(world, fault, True)
    _, report = execute(tmp_path, world, selectors=("transport/lifecycle",))
    assert report["status"] == "failed"
    assert world.effects.count("create") == 1
    assert "release" in world.effects
    if fault == "bad_isolation":
        assert "input" not in world.effects
    assert "remove_state" in world.effects
    if fault == "capture_loss":
        case = record(sequence(report["cases"])[0])
        assert case["behavior"] == "passed"
        assert case["diagnostics"] == "failed"


def test_lost_create_response_recovers_observed_owned_container_but_never_retries(
    tmp_path: Path,
) -> None:
    """Recovery authorizes cleanup, not a replacement attempt or green case."""
    world = World(FakeClock())
    world.lost_create = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    creates = [r for r in world.requests if r["action"] == "create"]
    assert len(creates) == 2
    assert [r["case_id"] for r in creates] == [
        "1" * 32 + "-001-frontend",
        "1" * 32 + "-002-receivers",
    ]
    assert len({text(r["case_id"]) for r in creates}) == 2
    first_cleanup = next(
        i for i, r in enumerate(world.requests) if r["action"] == "remove_state"
    )
    second_create = world.requests.index(creates[1])
    assert first_cleanup < second_create
    barrier = world.requests[first_cleanup]
    assert barrier["case_id"] == creates[0]["case_id"]
    rows = [record(v) for v in sequence(report["cases"])]
    assert all(row["status"] == "failed" for row in rows)
    assert all("Lost create response" in sequence(row["errors"]) for row in rows)
    assert all(record(row["cleanup"])["status"] == "passed" for row in rows)
    assert "input" not in world.effects
    assert world.effects.count("remove_state") == 2


def test_late_unobserved_startup_retains_state_even_after_lobby_stop(
    tmp_path: Path,
) -> None:
    """One empty Docker scan is not a cancellation barrier."""
    world = World(FakeClock())
    world.lost_create = world.late_start = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert "stop_lobby" in world.effects
    assert "remove_state" not in world.effects
    row = record(sequence(report["cases"])[0])
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "incomplete"
    assert cleanup["state_removed"] is False
    assert world.effects.count("create") == 1


def test_independent_stop_failure_still_attempts_container_cleanup(
    tmp_path: Path,
) -> None:
    """A failed stop response remains nonpassing even if later cleanup succeeds."""
    world = World(FakeClock())
    world.fail_stop = True
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert "stop_container" in world.effects
    assert "remove_container" in world.effects
    assert "remove_state" in world.effects
    assert world.effects.count("create") == 1


def test_expired_scenario_has_fresh_finite_cleanup_budgets(tmp_path: Path) -> None:
    """Exact boundary expiry cannot suppress release or teardown."""
    world = World(FakeClock())
    world.withhold_report = True
    coordinator, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    assert not list(coordinator.artifacts.path.rglob("*resolution-contract.json"))
    assert "remove_state" in world.effects
    cleanup_times = [
        row for row in coordinator.timings if str(row["phase"]).endswith(":cleanup")
    ]
    assert cleanup_times
    assert all(
        float(text_value) > 0
        for text_value in [row["call_budget"] for row in cleanup_times]
        if isinstance(text_value, (float, int))
    )


def test_missing_or_invalid_ssh_and_unapproved_run_fail_before_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configuration rejection needs no real target or credential file."""
    monkeypatch.delenv("BATOCERA_GOW_SSH_TARGET", raising=False)
    assert main(["run", "frontend/full"]) == 2
    assert main(["run", "frontend/full", "--authorize-native"]) == 2
    for target in (
        "",
        "-oProxyCommand=bad",
        "wolf;touch bad",
        "user@host extra",
        "user@@host",
    ):
        with pytest.raises(SettingsError):
            SSHConfig.from_environment({"BATOCERA_GOW_SSH_TARGET": target})
    assert main(["list", "frontend/full", "transport/lifecycle"]) == 0


def test_alias_agent_and_optional_identity_path_need_no_key_reads() -> None:
    """The override is a pathname and ordinary SSH aliases remain unchanged."""
    agent = SSHConfig.from_environment({"BATOCERA_GOW_SSH_TARGET": "wolf-test"})
    assert agent.identity_file is None
    identity_config = SSHConfig.from_environment(
        {
            "BATOCERA_GOW_SSH_TARGET": "tester@[2001:db8::1]",
            "BATOCERA_GOW_SSH_IDENTITY_FILE": "/nonexistent/key with spaces",
        }
    )
    assert identity_config.identity_file == "/nonexistent/key with spaces"
    assert identity_config.target == "tester@[2001:db8::1]"


def test_artifact_collision_symlink_and_sensitive_lines_are_refused_or_redacted(
    tmp_path: Path,
) -> None:
    """Owner-only artifacts never overwrite or persist synthetic secret markers."""
    artifacts = Artifacts(tmp_path, "2" * 32)
    try:
        artifacts.put(
            "selected.log",
            str(
                sanitize("safe\nauthorization: synthetic-sensitive-marker\nend")
            ).encode(),
        )
        with pytest.raises(FileExistsError):
            artifacts.put("selected.log", b"overwrite")
        with pytest.raises(NativeError):
            artifacts.put("../foreign.log", b"escape")
    finally:
        artifacts.close()
    assert "synthetic-sensitive-marker" not in (
        tmp_path / ("2" * 32) / "selected.log"
    ).read_text(encoding="utf-8")
    (tmp_path / "linked").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises((NotADirectoryError, PermissionError)):
        Artifacts(tmp_path / "linked", "3" * 32)


def test_png_validation_rejects_empty_forged_and_corrupt_capture() -> None:
    """A .png filename or signature alone supplies no accepted capture."""
    assert png_identity(fixture_png()) == (1, 1)
    for value in (
        b"",
        b"\x89PNG\r\n\x1a\n",
        fixture_png()[:-1],
        fixture_png()[:30] + b"x" + fixture_png()[31:],
    ):
        with pytest.raises(NativeError):
            png_identity(value)


def test_stock_frontend_ready_flag_requires_real_owned_regular_file(
    tmp_path: Path,
) -> None:
    """A missing flag or symlink cannot promote a splash/process to ready."""
    flag = tmp_path / "emulationstation.ready"
    assert frontend_ready_flag(flag, os.getuid()) is None
    flag.write_text("", encoding="utf-8")
    assert frontend_ready_flag(flag, os.getuid()) is not None
    with pytest.raises(DiagnosticError):
        frontend_ready_flag(flag, os.getuid() + 1)
    flag.unlink()
    flag.symlink_to(tmp_path / "other")
    with pytest.raises(DiagnosticError):
        frontend_ready_flag(flag, os.getuid())


def test_delivered_helper_allocates_real_state_without_host_imports(
    tmp_path: Path,
) -> None:
    """Run the exact SSH payload under isolated Python in a foreign cwd."""
    helper = files("batocera_gow.host").joinpath("native_remote.py")
    uid, gid = os.getuid() or 1000, os.getgid() or 1000
    request: dict[str, object] = {
        "action": "allocate",
        "wolf_container": "unused",
        "api_socket": "/unused",
        "timeout": 2,
        "uid": uid,
        "gid": gid,
        "host_root": str(tmp_path),
        "root_pin": identity(tmp_path.stat()),
        "case_id": "d" * 32,
        "token": "synthetic-owner",
    }
    # The isolated interpreter executes checked package bytes with JSON stdin.
    completed = subprocess.run(  # noqa: S603
        [sys.executable, "-I", "-B", "-c", helper.read_text(encoding="utf-8")],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        cwd=tmp_path,
        timeout=5,
        check=False,
    )
    assert completed.returncode == 0
    response = record(json.loads(completed.stdout))
    assert response["ok"] is True
    home = tmp_path / "test-runs" / ("d" * 32)
    assert home.is_dir()
    pin = record(record(response["result"])["pin"])
    OwnedState(tmp_path, "d" * 32, "synthetic-owner", uid, gid).remove(pin)
    assert not home.exists()


def test_delivered_os_failure_keeps_errno_without_private_exception_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual missing-state failure crosses SSH only as a fixed category and errno."""
    world = DeliveredStartupWorld(tmp_path, monkeypatch, "unknown")
    missing = tmp_path / "synthetic-private-operation-path"
    request: dict[str, object] = {
        "action": "revoke",
        "wolf_container": "unused",
        "api_socket": "/unused",
        "timeout": 2,
        "uid": os.getuid() or 1000,
        "gid": os.getgid() or 1000,
        "host_root": str(missing),
        "case_id": "d" * 32,
        "token": "synthetic-owner",
        "pin": {},
    }
    with pytest.raises(NativeError, match=r"os/unclassified errno=2") as failure:
        world.transport.request(request, 5)
    assert "synthetic-private-operation-path" not in str(failure.value)
    assert not missing.exists()


@pytest.mark.parametrize(
    ("failure", "category"),
    [
        ("uinput", "app-uinput-access"),
        ("native:Native final source is not unique", "native-final-source-not-unique"),
        (
            "native:Native display/input roots are not established",
            "native-roots-not-established",
        ),
        ("native:Native process is outside owned app ancestry", "native-app-ancestry"),
        ("native:Native app retains supplementary root group", "native-root-group"),
        (
            "native:Native application has raw UInput node authority",
            "native-uinput-authority",
        ),
        ("native:Native final event node is absent", "native-final-node-missing"),
        (
            "native:Native compositor has no final input descriptor",
            "native-final-fd-missing",
        ),
        (
            "native:Native display/input root identity changed",
            "native-root-identity-changed",
        ),
        (
            "native:Native display/input roots are no longer live",
            "native-roots-not-live",
        ),
        ("native:Native application identity was not pinned", "native-app-unpinned"),
        (
            "native:Stock service lacks its sole retained creator",
            "native-creator-missing",
        ),
        (
            "native:Non-service native process retained UInput",
            "native-creator-inherited",
        ),
        (
            "native:Native app identity changed during inspection",
            "native-app-identity-changed",
        ),
        (
            "native:Native owned init identity is not established",
            "native-init-identity",
        ),
        (
            "native:Native owned init identity changed during inspection",
            "native-init-changed",
        ),
        ("native:Native owned init source is not established", "native-init-source"),
        (
            "native:Native shortcut creator observation refused",
            "native-shortcut-creator",
        ),
        ("diagnostic", "unknown-diagnostic"),
        ("runtime", "unexpected-exception; RuntimeError"),
        ("unknown-type", "unexpected-exception; Exception"),
        (
            "os",
            "os-error; FileNotFoundError; errno=2",
        ),
    ],
)
def test_packaged_inspection_failure_is_attributed_without_secrets_and_cleans(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    category: str,
) -> None:
    """Execute the delivered helper and wrapper, not an echoed error response."""
    # pragma: allowlist nextline secret
    secret = "synthetic-credential-do-not-persist"  # noqa: S105  # Privacy-test marker.
    package = tmp_path / "batocera_gow/runtime"
    package.mkdir(parents=True)
    (package.parent / "__init__.py").write_text("", encoding="utf-8")
    (package / "__init__.py").write_text("", encoding="utf-8")
    module = package / "native_diagnostics.py"
    (package / "native_checks.py").write_bytes(
        files("batocera_gow.runtime").joinpath("native_checks.py").read_bytes(),
    )
    (package / "selection.py").write_bytes(
        files("batocera_gow.runtime").joinpath("selection.py").read_bytes(),
    )
    launcher = tmp_path / "native_checks.py"
    shutil.copyfile(
        Path(__file__).resolve().parents[3] / "build-assets/runtime/native_checks.py",
        launcher,
    )
    monkeypatch.setenv("INSPECTION_SECRET", secret)
    monkeypatch.setenv("INSPECTION_FAILURE", failure)
    shutil.copyfile(FIXTURES / "inspection_diagnostics.py", module)
    module.chmod(0o400)
    # These executable adapters replace only SSH/Docker transport. Both execute
    # the real delivered programs with stdin intact and no native effects.
    install_fixture_tools(
        tmp_path,
        monkeypatch,
        {"ssh": "ssh_payload.py", "docker": "inspection_docker.py"},
    )
    container_record = tmp_path / "container.json"
    monkeypatch.setenv("INSPECTION_CONTAINER", str(container_record))
    monkeypatch.setenv("INSPECTION_LAUNCHER", str(launcher))
    helper = files("batocera_gow.host").joinpath("native_remote.py")
    transport = SSHTransport(
        SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
    )
    uid, gid = os.getuid() or 1000, os.getgid() or 1000
    state = OwnedState(tmp_path, "e" * 32, "fixture-owner", uid, gid)
    pin = state.allocate()
    container_record.write_text(
        json.dumps(
            [
                {
                    "Id": "e" * 64,
                    "Image": "sha256:" + "a" * 64,
                    "Config": {"Labels": {"io.gow.integration.owner": "fixture-owner"}},
                    "Mounts": [
                        {"Destination": "/home/retro", "Source": str(state.path)}
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )

    class InspectionWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return transport.request(
                    {
                        **value,
                        "host_root": str(tmp_path),
                        "case_id": "e" * 32,
                        "token": "fixture-owner",
                        "container_id": "e" * 64,
                        "pin": pin,
                        "uid": uid,
                        "gid": gid,
                    },
                    timeout,
                )
            result = super().request(value, timeout)
            if value.get("action") == "remove_state":
                state.remove(pin)
            return result

    world = InspectionWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert "Packaged inspection failed: " + category in sequence(row["errors"])
    assert row["isolation"] is None
    assert row["report"] is None
    assert "input" not in world.effects
    cleanup = record(row["cleanup"])
    assert cleanup["status"] == "passed"
    assert cleanup["lobby_absent"] is True
    assert cleanup["container_absent"] is True
    assert cleanup["state_removed"] is True
    assert not state.path.exists()
    assert not world.container
    assert not world.lobby
    output = tmp_path / "output" / ("1" * 32)
    assert secret not in json.dumps(public_summary(report))
    assert all(
        secret.encode() not in path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize(
    ("fault", "expected"),
    [
        ("docker-absent", ("NativeError", "External operation failed: docker", None)),
        ("init-gone", ("ProcessLookupError", os.strerror(errno.ESRCH), errno.ESRCH)),
        ("foreign-owner", ("NativeError", "Owned container identity mismatch", None)),
    ],
)
def test_frontend_collection_retains_originals_when_live_keyboard_inspection_refuses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    expected: tuple[str, str, int | None],
) -> None:
    """Real private files and SSH protocol survive a failing live Docker query."""
    install_fixture_tools(
        tmp_path,
        monkeypatch,
        {"ssh": "ssh_payload.py", "docker": "inspection_docker.py"},
    )
    container_record = tmp_path / "container.json"
    monkeypatch.setenv("INSPECTION_CONTAINER", str(container_record))
    container_id = "e" * 64
    if fault == "docker-absent":
        monkeypatch.setenv("INSPECTION_ABSENT_CONTAINER", container_id)
    helper = files("batocera_gow.host").joinpath("native_remote.py")
    transport = SSHTransport(
        SSHConfig("fixture-only"), helper.read_text(encoding="utf-8")
    )
    uid, gid = os.getuid() or 1000, os.getgid() or 1000
    selection = ImageSelection("44", "v3", "stock-labwc")
    definition = get_case("frontend/full@720p120")
    settings = dataclasses.replace(
        config((definition.id,)),
        host_root=str(tmp_path),
        uid=uid,
        gid=gid,
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=120),
    )
    originals = {
        "startup.json": b'{ "uid": %d, "gid": %d }\n' % (uid, gid),
        "frontend-probe.json": (
            b'{ "status": "passed", "keyboard_source": { "phase": "withdrawn" } }\n'
        ),
        "selected.log": b"original frontend observation\n",
    }
    run_id = "e" * 32
    with Artifacts(tmp_path / "evidence", run_id) as artifacts:
        coordinator = Coordinator(settings, transport, FakeClock(), artifacts, run_id)
        coordinator.preflight["root_pin"] = identity(tmp_path.stat())
        case = NativeCase(
            name="frontend",
            case_id=run_id + "-frontend",
            token=uuid4().hex,
            payload={},
            runner={},
            container_id=container_id,
            canonical_id=definition.id,
        )
        coordinator.call("allocate", 10, case)
        home = tmp_path / "test-runs" / case.case_id
        assert (home / ".native-owner").read_text(encoding="utf-8") == case.token
        for name, data in originals.items():
            source = home / ".native-evidence" / name
            source.write_bytes(data)
            source.chmod(0o600)
            os.chown(source, uid, gid)
        owner = "foreign-owner" if fault == "foreign-owner" else case.token
        container_record.write_text(
            json.dumps(
                [
                    {
                        "Id": container_id,
                        "Image": settings.image,
                        "Config": {"Labels": {"io.gow.integration.owner": owner}},
                        "Mounts": [{"Destination": "/home/retro", "Source": str(home)}],
                        "State": {"Pid": 2**31 - 1},  # Outside Linux's PID range.
                    }
                ]
            ),
            encoding="utf-8",
        )
        with pytest.raises(
            NativeError, match=r"^Native keyboard independent root inspection refused$"
        ):
            coordinator.collect(case, 10)
        for name, data in originals.items():
            assert (artifacts.path / ("frontend-" + name)).read_bytes() == data
        assert case.report == json.loads(originals["frontend-probe.json"])
        assert not case.behavior_passed
        assert case.keyboard_observation is None
        assert not (artifacts.path / "frontend-keyboard-root.json").exists()
        (failure,) = case.diagnostic_failures
        assert failure["operation"] == "inspect-keyboard-source"
        assert failure["operands"] == {"case_id": case.case_id}
        error_class, message, error_number = expected
        assert failure["class"] == error_class
        assert failure["errno"] == error_number
        assert message in text(failure["message"])
        retained = artifacts.path / "frontend-keyboard-inspection-failure.json"
        assert json.loads(retained.read_bytes()) == failure
        assert stat.S_IMODE(retained.stat().st_mode) == 0o600


def test_operator_interruption_revokes_input_and_still_cleans(tmp_path: Path) -> None:
    """An interrupted native request cannot open another lease or case."""

    class InterruptedWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "lease":
                msg = "Operator signal"
                raise InterruptedError(msg)
            return super().request(value, timeout)

    world = InterruptedWorld(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert report["interruption"] == "Operator signal"
    assert world.effects.count("create") == 1
    assert "input" not in world.effects
    assert "release" in world.effects
    assert "remove_state" in world.effects


def test_late_allocation_response_retains_unknown_identity(tmp_path: Path) -> None:
    """An effect at a call deadline is not treated as a safe acknowledgement."""

    class LateWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            if value.get("action") == "allocate":
                self.clock.sleep(timeout)
            return result

    world = LateWorld(FakeClock())
    _, report = execute(tmp_path, world)
    assert report["status"] == "failed"
    assert world.effects == ["allocate"]
    first = record(sequence(report["cases"])[0])
    assert record(first["cleanup"])["status"] == "incomplete"
    assert record(sequence(report["cases"])[1])["status"] == "not-run"


def test_local_evidence_collision_cannot_suppress_owned_teardown(
    tmp_path: Path,
) -> None:
    """Real publication failure leaves foreign evidence untouched and fails."""
    world = World(FakeClock())
    run_id = "4" * 32
    artifacts = Artifacts(tmp_path, run_id)
    foreign = b"previous owner's evidence"
    artifacts.put("frontend-startup.json", foreign)
    coordinator = Coordinator(
        config(("frontend/full",)), world, world.clock, artifacts, run_id
    )
    try:
        report = coordinator.run()
    finally:
        artifacts.close()
    assert report["status"] == "failed"
    assert (tmp_path / run_id / "frontend-startup.json").read_bytes() == foreign
    assert "remove_state" in world.effects
    assert world.effects.count("create") == 1


def test_ssh_process_timeout_reaps_only_owned_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise a real hung transport process, never a native-success fixture."""
    pidfile = tmp_path / "ssh.pid"
    install_fixture_tools(tmp_path, monkeypatch, {"ssh": "hung_ssh.py"})
    monkeypatch.setenv("NATIVE_TEST_PID", str(pidfile))
    unrelated = subprocess.Popen(  # noqa: S603 - Owned local sleeper in the selected interpreter.
        [sys.executable, str(FIXTURES / "sleep_child.py")]
    )
    try:
        transport = SSHTransport(SSHConfig("fixture-only"), "unused")
        with pytest.raises(NativeError):
            transport.request({"action": "snapshot"}, 1)
        assert unrelated.poll() is None
        pid = int(pidfile.read_text(encoding="utf-8"))
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    finally:
        unrelated.terminate()
        unrelated.wait(timeout=3)


def test_unavailable_ssh_binary_is_a_bounded_transport_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Missing transport cannot be mistaken for empty native discovery."""
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(NativeError):
        SSHTransport(SSHConfig("fixture-only"), "unused").request(
            {"action": "snapshot"}, 1
        )


def test_incomplete_integrity_observation_cannot_open_input(tmp_path: Path) -> None:
    """A bare success boolean is not evidence of packaged app isolation."""

    class IncompleteWorld(World):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value.get("action") == "integrity":
                return {"verified": True}
            return super().request(value, timeout)

    world = IncompleteWorld(FakeClock())
    _, report = execute(tmp_path, world, selectors=("frontend/full",))
    assert report["status"] == "failed"
    assert "input" not in world.effects
    assert "remove_state" in world.effects


def retain_mismatched_preservation(
    build: Path, build_record: dict[str, object]
) -> None:
    """Publish the selected build with a deliberately different preservation ID."""
    preservation = record(build_record["preservation"])
    preservation["build_id"] = "0" * 32
    build_record["preservation"] = preservation
    build.write_text(json.dumps(build_record), encoding="utf-8")


@pytest.mark.parametrize("release", ["43.1", "44"])
@pytest.mark.parametrize(
    ("selector", "core", "info"),
    [
        ("nes/fceumm", "fceumm", "fceumm"),
        ("snes/snes9x", "snes9x", "snes9x"),
        ("megadrive/genesisplusgx", "genesisplusgx", "genesis_plus_gx"),
        ("atari2600/stella", "stella", "stella"),
    ],
)
def test_stock_inventory_selection_uses_installed_python_inventory(
    tmp_path: Path, selector: str, core: str, info: str, release: str
) -> None:
    """Use exact selected ABI, catalog, launcher and regular core metadata."""
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    contract = StockContract(selection)
    names = (
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        contract.package_root + "/evmapy/controller.py",
        contract.launcher,
        contract.launcher_source,
        "/usr/bin/udevadm",
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        *contract.input_sources,
        *emulator_case(
            {
                "nes/fceumm": "nes-fceumm",
                "snes/snes9x": "snes-snes9x",
                "megadrive/genesisplusgx": "megadrive-genesisplusgx",
                "atari2600/stella": "atari2600-stella",
            }[selector]
        ).inventory_paths(selection),
    )
    canonical_info = "/usr/share/libretro/info/genesis_plus_gx_libretro.info"
    alias_info = "/usr/share/libretro/info/genesisplusgx_libretro.info"
    entries: dict[str, object] = fixture_inventory(*names)
    entries[canonical_info] = {
        **record(fixture_inventory(canonical_info)[canonical_info]),
        "size": 1024,
    }
    entries[alias_info] = {"type": 40960, "target": "genesis_plus_gx_libretro.info"}
    catalog_name = "/usr/share/emulationstation/es_systems.cfg"
    stock, build, runtime = (
        tmp_path / "stock.json",
        tmp_path / "build.json",
        tmp_path / "runtime",
    )
    source, wrapper, catalog = stage_integrity_runtime(runtime)
    (runtime / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    build_record: dict[str, object] = {
        "schema": 2,
        "status": "success",
        "inventory_verified": True,
        **selection.record(),
        "image_id": "sha256:" + "a" * 64,
        "adapter_revision": "worktree",
        "build_id": "c" * 32,
        "input_sha256": "d" * 64,
    }

    def retain_inventory(values: dict[str, object]) -> None:
        stock.write_text(json.dumps({"schema": 2, "entries": values}), encoding="utf-8")
        build_record["preservation"] = {
            "schema": 2,
            "image": "sha256:" + "a" * 64,
            "build_id": "c" * 32,
        }
        build.write_text(json.dumps(build_record), encoding="utf-8")

    retain_inventory(entries)
    image, revision, input_sha256, inventory = load_integrity(build, stock, (selector,))
    assert (image, revision, input_sha256) == (
        "sha256:" + "a" * 64,
        "worktree",
        "d" * 64,
    )
    assert inventory[catalog_name] == entries[catalog_name]
    assert inventory[contract.launcher_source] == entries[contract.launcher_source]
    assert all(inventory[name] == entries[name] for name in names)
    if selector == "megadrive/genesisplusgx":
        assert inventory[canonical_info] == entries[canonical_info]
    else:
        assert canonical_info not in inventory
    assert alias_info not in inventory
    for asset in (wrapper, catalog):
        asset.write_bytes(asset.read_bytes() + b"\n")
        assert load_integrity(build, stock, (selector,))[3] == inventory
    for missing in (
        "/usr/lib/libretro/" + core + "_libretro.so",
        "/usr/share/libretro/info/" + info + "_libretro.info",
        contract.launcher_source,
        contract.package_root + "/evmapy/controller.py",
    ):
        incomplete = dict(entries)
        del incomplete[missing]
        retain_inventory(incomplete)
        with pytest.raises(NativeError, match="inventory is incomplete"):
            load_integrity(build, stock, (selector,))
    retain_inventory(entries)
    stock.write_text(stock.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert load_integrity(build, stock, (selector,))[3] == inventory
    retain_inventory(entries)
    other = (
        ImageSelection("44", "v3", "stock-labwc")
        if release == "43.1"
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    (runtime / "image-selection.json").write_text(
        json.dumps(other.record()), encoding="utf-8"
    )
    retain_mismatched_preservation(build, build_record)
    with pytest.raises(NativeError, match="preservation evidence differs"):
        load_integrity(build, stock, (selector,))
    retain_inventory(entries)
    (runtime / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    (runtime / "batocera_gow/runtime/media_catalog.py").write_bytes(source + b"\n")
    assert load_integrity(build, stock, (selector,))[3] == inventory


def stage_integrity_runtime(runtime: Path) -> tuple[bytes, Path, Path]:
    """Stage synthetic installed files for selected runtime metadata.

    Args:
        runtime: Owned temporary runtime tree to populate.

    Returns:
        Source bytes and the wrapper/catalog paths whose mutations are tested.
    """
    runtime.mkdir()
    source = b'"""Synthetic package source, not native evidence."""\n'
    (runtime / "support.py").write_bytes(source)
    package = runtime / "batocera_gow/runtime"
    package.mkdir(parents=True)
    for name in ("media_catalog.py", "mounted_media.py"):
        (package / name).write_bytes(source)
    for name in ("suite-gamepad.json", "suite-es-input.cfg"):
        (runtime / name).write_bytes(b"synthetic test asset")
    wrapper = runtime / "emulator-wrappers/duckstation-qt"
    wrapper.parent.mkdir()
    wrapper.write_bytes(
        b"""\
#!/bin/sh
exec /usr/bin/python3 /opt/gow-full-x86/duckstation_launcher.py "$@"
""",
    )
    catalog = runtime / "es_systems_gow_duckstation.cfg"
    catalog.write_bytes(b"<systemList/>")
    return source, wrapper, catalog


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


class SlowEmulatorCollectionWorld(EmulatorWorld):
    """Model a live emulator with immutable evidence available before completion."""

    def __init__(self) -> None:
        """Use a controlled clock for a transfer slower than one grant."""
        super().__init__(FakeClock())
        self.grants: list[tuple[float, float]] = []
        self.capture = b'{"original":"' + b"x" * (512 * 1024) + b'"}\n'

    @override
    def scenario_finished(self) -> bool:
        """Finish after the first grant would have expired without a renewal."""
        return bool(self.grants) and self.clock.now() >= self.grants[0][0] + 12

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Refuse a grant gap independently of evidence collection."""
        started = self.clock.now()
        if value["action"] == "lease" and self.grants:
            assert started < self.grants[-1][1], "Input lease expired before renewal"
        result = super().request(value, timeout)
        if value["action"] == "lease" and result.get("confirmed") is True:
            seconds = float(str(value["lease_seconds"]))
            self.grants.append((started, started + seconds))
        return result

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Charge the legal bulk transfer time whenever the evidence is collected."""
        result = super().evidence(request)
        if self.leased:
            self.clock.sleep(10.25)
            files = record(result["files"])
            files["retroarch-metadata-private.json"] = base64.b64encode(
                self.capture
            ).decode()
            result["files"] = files
        return result


def test_live_emulator_renews_before_large_immutable_evidence_transfer(
    tmp_path: Path,
) -> None:
    """A legal bulk delay cannot expire the live grant or lose original evidence."""
    world = SlowEmulatorCollectionWorld()
    selected = dataclasses.replace(
        config(("nes/fceumm",)),
        budgets=Budgets(poll=6, scenario=25),
    )
    coordinator, report = execute(tmp_path, world, native_config=selected)
    assert report["status"] == "passed"
    assert report["cleanup_complete"] is True
    assert world.grants == [(0, 10), (6, 16)]
    case = record(sequence(report["cases"])[0])
    output = coordinator.artifacts.path / text(case["artifact_directory"])
    assert (output / "nes-fceumm-retroarch-metadata-private.json").read_bytes() == (
        world.capture
    )


@pytest.mark.parametrize(
    "media_identity",
    [
        "nes/private-title.nes",
        '{"entry":"nes/private-title.nes"}',
        "not-a-uuid",
        "1" * 64,
    ],
)
def test_private_media_reference_is_refused_without_public_disclosure(
    tmp_path: Path, media_identity: str
) -> None:
    """Malformed producer references fail without leaking into shareable evidence."""

    class PrivateReferenceWorld(EmulatorWorld):
        @override
        def passing_report(self, captures: list[dict[str, str]]) -> dict[str, object]:
            report = super().passing_report(captures)
            media = record(report["media"])
            media["identity"] = media_identity
            report["media"] = media
            consumption = record(report["native_device_consumption"])
            consumption["configured_files"] = {"dvd_identity": media_identity}
            report["native_device_consumption"] = consumption
            transition = record(report["transition"])
            display = record(transition["stock_launch_display"])
            display["disc_format"] = {"media_identity": media_identity}
            transition["stock_launch_display"] = display
            report["transition"] = transition
            return report

    coordinator, report = execute(
        tmp_path, PrivateReferenceWorld(FakeClock()), selectors=("nes/fceumm",)
    )
    assert report["status"] == "failed"
    assert report["cleanup_complete"] is True
    row = record(sequence(report["cases"])[0])
    assert record(row["cleanup"])["status"] == "passed"
    public_probe = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "nes-fceumm-emulator-probe.json"
    )
    assert "private-title" not in json.dumps(public_summary(report))
    assert public_probe.stat().st_mode & 0o777 == 0o600
    assert (
        record(record(json.loads(public_probe.read_bytes()))["media"])["identity"]
        == media_identity
    )
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "nes-fceumm-selection.json"
    )
    assert "private-title" in private.read_text(encoding="utf-8")


class RemainingLibretroWorld(EmulatorWorld):
    """Supply case-specific observations independently of coordinator requests."""

    def __init__(
        self, clock: FakeClock, system: str, core: str, failure: str = "none"
    ) -> None:
        """Select the independent stock system, core and modeled failure."""
        super().__init__(clock, failure)
        self.system: str = system
        self.core: str = core
        self.case_name: str = system + "-" + core

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Supply each remaining libretro core's distinct installed inventory."""
        result = super().request(value, timeout)
        if value["action"] == "integrity":
            inventory = record(result["inventory"])
            inventory.update(
                fixture_inventory(
                    "/usr/lib/libretro/snes9x_libretro.so",
                    "/usr/share/libretro/info/snes9x_libretro.info",
                    "/usr/lib/libretro/genesisplusgx_libretro.so",
                    "/usr/share/libretro/info/genesis_plus_gx_libretro.info",
                    "/usr/lib/libretro/stella_libretro.so",
                    "/usr/share/libretro/info/stella_libretro.info",
                )
            )
            result["inventory"] = inventory
        return result

    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Adapt the generic libretro observations to the selected stock core."""
        result = super().evidence(request)
        files = record(result["files"])
        if "emulator-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["emulator-probe.json"])))
        )
        report.update(
            case=self.system + "-" + self.core,
            system=self.system,
            core=self.core,
        )
        if self.failure not in ("absence", "wrong-case-absence"):
            library = {
                "snes9x": "Snes9x",
                "genesisplusgx": "Genesis Plus GX",
                "stella": "Stella",
            }[self.core]
            declaration = emulator_case(self.case_name)
            backend = record(report["backend_identity"])
            backend.update(
                core=self.core,
                core_path=declaration.core_path,
                core_info=declaration.info_path,
                core_library=library,
            )
            report["backend_identity"] = backend
            if self.failure == "other-system":
                report["system"] = "nes"
            elif self.failure == "other-core":
                report["core"] = "picodrive"
            elif self.failure == "other-case":
                report["case"] = "nes-fceumm"
            elif self.failure == "other-backend-core":
                backend["core"] = "fceumm"
                report["backend_identity"] = backend
            elif self.failure == "other-backend-info":
                backend["core_info"] = "/usr/share/libretro/info/fceumm_libretro.info"
                report["backend_identity"] = backend
            elif self.failure == "unopened-final":
                consumption = record(report["native_device_consumption"])
                consumption["opened_devices"] = [[13, 78]]
                report["native_device_consumption"] = consumption
            files["selection.json"] = base64.b64encode(
                json.dumps(
                    {
                        "schema": 1,
                        "system": self.system,
                        "entry": "private-title",
                        "identity": self.media_reference,
                    }
                ).encode()
            ).decode()
        if self.failure == "wrong-case-absence":
            report = {
                "status": "skipped-no-media",
                "case": "nes-fceumm",
                "system": "nes",
                "backend": "libretro",
                "core": "fceumm",
                "assertions": "stock-native-observed-exit-v3",
                "negative_control": "none",
                "reason": "Skipped: no compatible mounted media",
                "native_device_consumption": {"status": "untested"},
                "stock_integrity": {"unchanged": True},
                "cleanup": {"status": "passed"},
            }
        files["emulator-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        result["files"] = files
        return result


def remaining_libretro_config(selector: str) -> NativeConfig:
    """Pin distinct core inventories so another core's evidence cannot pass."""
    nes = config(("nes/fceumm",))
    return dataclasses.replace(
        nes,
        selectors=(selector,),
        inventory={
            **nes.inventory,
            **fixture_inventory(
                "/usr/lib/libretro/snes9x_libretro.so",
                "/usr/share/libretro/info/snes9x_libretro.info",
                "/usr/lib/libretro/genesisplusgx_libretro.so",
                "/usr/share/libretro/info/genesis_plus_gx_libretro.info",
                "/usr/lib/libretro/stella_libretro.so",
                "/usr/share/libretro/info/stella_libretro.info",
            ),
        },
    )


def missing_provider_fixture() -> dict[str, object]:
    """Model the private-safe response for an absent declared render node."""
    return {
        "status": "unavailable",
        "reason": "render-device-missing",
        "failure": {
            "operation": "provider-prerequisites",
            "class": "FileNotFoundError",
            "errno": errno.ENOENT,
            "filename": "/dev/dri/fixture-missing",
        },
    }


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
                "sources": [{"source": str(FIXTURES), "kind": "fixture-only"}],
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


@pytest.mark.parametrize("diagnostic", ["none", "no-stream"])
def test_duckstation_exit_observations_do_not_replace_provider_evidence(
    tmp_path: Path, diagnostic: str
) -> None:
    """Retain Qt/SDL exit observations without mistaking them for provider proof."""
    world = DuckstationWorld(FakeClock(), diagnostic)
    coordinator, report = execute(tmp_path, world, native_config=duckstation_config())
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    assert rows[0]["case_id"] == "duckstation/opengl"
    assert rows[0]["status"] == "failed"
    assert rows[0]["behavior"] == "passed"
    assert rows[0]["diagnostics"] == "failed"
    assert record(report["counts"])["passed"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert any(
        record(failure)["operation"] == "acquire-renderer-provider"
        for failure in sequence(rows[0]["diagnostic_failures"])
    )
    observed = record(rows[0]["report"])
    backend = record(observed["backend_identity"])
    assert backend["variant"] == "duckstation-qt"
    assert record(backend["reported_version"]) == {
        "argument": "-version",
        "exit_code": 1,
        "output": "DuckStation Version  ()",
        "tag": "",
        "branch": "",
    }
    assert record(backend["package_source"])["version"] == "v0.1-7294"
    assert record(observed["native_device_consumption"])["pad_device"] == [13, 78]
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "psx-duckstation-selection.json"
    )
    assert private.stat().st_mode & 0o777 == 0o600
    capture = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "psx-duckstation-emulator-before-exit.png"
    )
    assert capture.is_file()
    assert "private-title" not in json.dumps(public_summary(report))
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert record(rows[0]["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize("condition", ["absence", "missing-bios"])
def test_duckstation_only_media_absence_is_a_nonblocking_skip(
    tmp_path: Path, condition: str
) -> None:
    """A selected disc lacking operator BIOS is a failure, not an empty library."""
    world = DuckstationWorld(FakeClock(), condition)
    _, report = execute(tmp_path, world, native_config=duckstation_config())
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == "duckstation/opengl"
    assert row["behavior"] == ("blocked" if condition == "absence" else "failed")
    assert report["status"] == ("incomplete" if condition == "absence" else "failed")
    assert row["status"] == ("blocked" if condition == "absence" else "failed")
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["blocked"] == (1 if condition == "absence" else 0)
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    observed = record(row["report"])
    assert record(observed["native_device_consumption"])["status"] == "untested"
    assert "launcher" not in sequence(row["reached_stages"])
    assert "rendered" not in sequence(row["reached_stages"])
    files = record(record(row["evidence"])["files"])
    assert "provider-prerequisites.json" in files
    assert "duckstation-provider-actor.json" not in files
    assert "emulator-before-chord.json" not in files
    if condition == "missing-bios":
        assert record(record(observed["prerequisites"])["bios"])["status"] == "missing"
        assert observed["status"] == "failed"
        assert "selection.json" in files
    else:
        assert observed["status"] == "skipped-no-media"
        assert "selection.json" not in files
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize("damage", ["none", "untyped", "incomplete"])
def test_duckstation_unavailable_provider_blocks_before_owned_actions(
    tmp_path: Path, damage: str
) -> None:
    """Only a typed missing prerequisite blocks, and a later case still runs."""

    class ProviderWorld(MatrixWorld):
        """Alter only the original provider reply at the outer transport boundary."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Model malformed data without altering the reservation or sibling."""
            result = super().request(value, timeout)
            if value["action"] != "provider-preflight":
                return result
            if damage == "untyped":
                result["failure"] = {"class": "PermissionError", "errno": errno.EACCES}
            elif damage == "incomplete":
                return {"status": "available"}
            return result

    world = ProviderWorld(absent=True)
    configuration = matrix_config(("duckstation/opengl", "xemu/stock"))
    coordinator, report = execute(tmp_path, world, native_config=configuration)
    duck, sibling = (record(row) for row in sequence(report["cases"]))
    assert (duck["case_id"], sibling["case_id"]) == ("duckstation/opengl", "xemu/stock")
    assert duck["status"] == ("blocked" if damage == "none" else "failed")
    assert report["status"] == ("incomplete" if damage == "none" else "failed")
    assert duck["report"] is None
    assert duck["child_action_attempted"] is False
    assert duck["cleanup"] == {"status": "passed", "allocation": "not-started"}
    assert report["cleanup_complete"] is True
    assert sibling["status"] == "blocked"
    assert record(sibling["report"])["status"] == "skipped-no-media"
    assert world.allocations == world.removals == ["xbox-xemu"]
    assert world.requests.index(
        next(item for item in world.requests if item["action"] == "provider-preflight")
    ) < world.requests.index(
        next(item for item in world.requests if item["action"] == "allocate")
    )
    if damage == "none":
        failure = record(duck["original_failure"])
        assert failure["message"] == (
            "Required renderer-provider host view is unavailable: render-device-missing"
        )
        evidence = (
            coordinator.artifacts.path
            / text(duck["artifact_directory"])
            / "psx-duckstation-provider-prerequisites.json"
        )
        assert json.loads(evidence.read_bytes()) == missing_provider_fixture()


@pytest.mark.parametrize(
    "failure",
    [
        "other-backend",
        "other-case",
        "wrong-executable",
        "missing-version",
        "unopened-pad",
        "missing-consumption",
        "pre-chord-death",
        "multiple-pads",
        "configured-index-only",
        "dialog-output",
        "wrong-environment",
    ],
)
def test_duckstation_missing_or_mismatched_backend_evidence_fails(
    tmp_path: Path, failure: str
) -> None:
    """A claimed pass cannot replace the selected stock backend's observations."""
    world = DuckstationWorld(FakeClock(), failure)
    _, report = execute(tmp_path, world, native_config=duckstation_config())
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == "duckstation/opengl"
    assert row["status"] == "failed"
    assert row["behavior"] == "failed"
    assert row["report"] is not None
    assert row["isolation"] is not None
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


class XemuWorld(EmulatorWorld):
    """Model independent SDL3/stock-disk observations, not an Xbox boot claim."""

    def __init__(self, clock: FakeClock, failure: str = "none") -> None:
        """Choose the Xbox outcome and public metadata-only disc-format evidence."""
        super().__init__(clock, failure)
        self.case_name: str = "xbox-xemu"
        self.selection_entry: str = "xbox/private-xbox-disc.iso"
        # Public descriptor/extent evidence from the resolved ISO, not the
        # selected archive's suffix, an open CD-ROM FD or rendered BIOS pixels.
        self.disc_format: object = {
            "format": "xdvdfs",
            "sector_size": 2048,
            "volume_offset": 65536,
            "image_size": 73728,
            "root_directory_sector": 34,
            "root_directory_size": 28,
            "media_identity": self.media_reference,
        }

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Observe independent SDL3, stock generator and stock HDD identities."""
        previous_reference = self.media_reference
        result = super().request(value, timeout)
        if value["action"] == "seed_selection" and isinstance(self.disc_format, dict):
            disc_format = record(self.disc_format)
            if disc_format.get("media_identity") == previous_reference:
                disc_format["media_identity"] = self.media_reference
                self.disc_format = disc_format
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
                    "/usr/bin/emulatorlauncher",
                    "/usr/bin/xemu",
                    "/usr/lib/libSDL3.so.0.4.2",
                    "/usr/lib/python3.12/site-packages/configgen/generators/xemu/xemuGenerator.py",
                    "/usr/lib/python3.12/site-packages/configgen/generators/xemu/xemuConfig.py",
                    "/usr/lib/python3.12/site-packages/configgen/generators/xemu/xemuPaths.py",
                    "/usr/share/xemu/data/xbox_hdd.qcow2",
                )
            )
            result["inventory"] = inventory
        return result

    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        """Publish Xbox-specific input, firmware and disc-format observations."""
        result = super().evidence(request)
        files = record(result["files"])
        if "emulator-probe.json" not in files:
            return result
        report = record(
            json.loads(base64.b64decode(text(files["emulator-probe.json"]))),
        )
        report.update(case="xbox-xemu", system="xbox", backend="xemu", core="xemu")
        if self.failure != "absence":
            self.configure_xemu(report)
            files["selection.json"] = base64.b64encode(
                json.dumps(
                    {
                        "schema": 1,
                        "system": "xbox",
                        "entry": self.selection_entry,
                        "identity": self.media_reference,
                    },
                ).encode(),
            ).decode()
            self._damage_xemu(report)
        files["emulator-probe.json"] = base64.b64encode(
            json.dumps(report).encode(),
        ).decode()
        result["files"] = files
        return result

    def configure_xemu(self, report: dict[str, object]) -> None:
        """Add the Xbox-specific input and lifecycle observations to a probe."""
        self._configure_xemu_inputs(report)
        self._configure_xemu_transition(report)

    def _configure_xemu_inputs(self, report: dict[str, object]) -> None:
        """Provide independently pinned executable, firmware and SDL3 inputs."""
        report["backend_identity"] = {
            "variant": "xemu",
            "executable": "/usr/bin/xemu",
            # Successful version-helper metadata is independent of launcher logs.
            "reported_version": {
                "argument": "-version",
                "exit_code": 0,
                "disposable_config": True,
                "version": "0.8.134",
                # pragma: allowlist nextline secret
                "revision": "fc9980d2962cbec656253106ea2e121fab1e68d4",
                "date": "Fri May 29 06:08:30 AM UTC 2026",
            },
            "package_source": {
                "version": "v0.8.134",
                # pragma: allowlist nextline secret
                "revision": "fc9980d2962cbec656253106ea2e121fab1e68d4",
                "recipe": (
                    "https://github.com/batocera-linux/batocera.linux/blob/"
                    "155c2d8d304cbb53db52e9479dcf683392821d5c/"
                    "package/batocera/emulators/xemu/xemu.mk"
                ),
            },
        }
        report["prerequisites"] = {
            "mcpx": {
                "status": "available",
                "readonly": True,
                "path": "/userdata/bios/mcpx_1.0.bin",
            },
            "bios": {
                "status": "available",
                "readonly": True,
                "path": "/userdata/bios/Complex_4627.bin",
            },
            "hdd": {
                "status": "available",
                "route": "stock",
                "source_identity": "/usr/share/xemu/data/xbox_hdd.qcow2",
                "source_readonly": True,
                "use_disposition": "unchanged-stock-private-disposable-use",
                "owned_copy": True,
            },
        }
        report["disposable_state"] = {
            "identity_verified": True,
            "production_state_copied": False,
            "hdd": "/userdata/saves/xbox/xbox_hdd.qcow2",
            "eeprom": "/userdata/saves/xbox/xemu_eeprom.bin",
            "config": "/userdata/system/configs/xemu/xemu.toml",
            "saves": "/userdata/saves/xbox",
            "cache": "/userdata/system/cache",
        }
        report["native_device_consumption"] = {
            "status": "passed",
            "input_source": "SDL3",
            "pad_device": [13, 78],
            "opened_devices": [[13, 78]],
            "stock_exit_context": "xemu",
            "sdl_object": {
                "status": "mapped",
                "inventory_path": "/usr/lib/libSDL3.so.0.4.2",
            },
            "consumer_topology": {
                "guid": "03" * 16,
                "discovered_gamepads": 1,
                "matching_guid_gamepads": 1,
                "suite_device_matched": True,
            },
            "environment": {
                "sdl_mapping_guid": "03" * 16,
                "suite_mapping_consumed": True,
                "XDG_CONFIG_HOME": "/userdata/system/configs",
                "LC_NUMERIC": "C",
            },
            "generated_mapping": {"input.bindings.port1": "03" * 16},
            "config_path": "/userdata/system/configs/xemu/xemu.toml",
            "configured_files": {
                "flashrom_path": "/userdata/bios/Complex_4627.bin",
                "bootrom_path": "/userdata/bios/mcpx_1.0.bin",
                "hdd_path": "/userdata/saves/xbox/xbox_hdd.qcow2",
                "eeprom_path": "/userdata/saves/xbox/xemu_eeprom.bin",
                "dvd_identity": record(report["media"])["identity"],
            },
        }

    def _configure_xemu_transition(self, report: dict[str, object]) -> None:
        """Select Xbox process IDs without repairing injected identity failures."""
        transition = record(report["transition"])
        emulator = record(transition["emulator"])
        if emulator["pid"] == 31:
            emulator.update(pid=91, start=9100)
        transition["emulator"] = emulator
        display = record(transition["stock_launch_display"])
        del display["exact_core_loaded"]
        display.update(
            active_pid=91,
            exact_backend_loaded=True,
            selected_disc_open=True,
            render_window=True,
            non_dialog=True,
        )
        if self.disc_format is not None:
            display["disc_format"] = self.disc_format
        transition["stock_launch_display"] = display
        report["transition"] = transition
        if "termination_observation" in report:
            termination = record(report["termination_observation"])
            ended = record(termination["emulator"])
            if ended["pid"] == 31:
                ended.update(pid=91, start=9100)
            termination["emulator"] = ended
            launcher = record(termination["launcher"])
            if launcher["pid"] == 30:
                launcher.update(pid=90, start=9000)
            termination["launcher"] = launcher
            report["termination_observation"] = termination

    def _damage_xemu(self, report: dict[str, object]) -> None:
        """Damage one selected Xbox prerequisite or consumption observation."""
        changes: dict[str, dict[tuple[str, ...], object]] = {
            "wrong-executable": {("backend_identity", "executable"): "/wrong-xemu"},
            "package-version-only": {
                ("backend_identity", "reported_version"): MISSING_OBSERVATION,
            },
            "metadata-helper-failed": {
                ("backend_identity", "reported_version", "exit_code"): 1,
            },
            "wrong-case": {("case",): "psx-duckstation"},
            "unopened-pad": {("native_device_consumption", "opened_devices"): []},
            "sdl2-only": {
                ("native_device_consumption", "sdl_object"): {
                    "status": "mapped",
                    "inventory_path": "/usr/lib/libSDL2-2.0.so.0.3200.8",
                },
            },
            "wrong-port": {
                ("native_device_consumption", "generated_mapping"): {
                    "input.bindings.port1": "04" * 16,
                },
            },
            "wrong-environment": {
                (
                    "native_device_consumption",
                    "environment",
                    "suite_mapping_consumed",
                ): False,
            },
            "wrong-config-path": {
                ("native_device_consumption", "config_path"): (
                    "/userdata/system/configs/xemu/other.toml"
                ),
            },
            "wrong-disc": {
                (
                    "native_device_consumption",
                    "configured_files",
                    "dvd_identity",
                ): "0" * 64,
            },
            "writable-firmware": {("prerequisites", "bios", "readonly"): False},
            "production-hdd": {("disposable_state", "production_state_copied"): True},
            "wrong-hdd-seed": {
                ("prerequisites", "hdd", "source_identity"): "/wrong-seed.qcow2"
            },
            "unqualified-hdd": {
                ("prerequisites", "hdd", "use_disposition"): "unqualified",
            },
            "missing-sdl3-guid": {
                (
                    "native_device_consumption",
                    "consumer_topology",
                    "guid",
                ): MISSING_OBSERVATION,
            },
            "ambiguous-sdl3-guid": {
                (
                    "native_device_consumption",
                    "consumer_topology",
                    "matching_guid_gamepads",
                ): 2,
            },
            "boot-failed": {
                ("transition", "stock_launch_display", "rendered_content"): False,
                ("transition", "stock_launch_display", "non_dialog"): False,
            },
            "pre-chord-death": {
                ("transition", "stock_launch_display", "rendered_content"): False,
                ("transition", "stock_launch_display", "non_dialog"): False,
                ("transition", "stock_launch_display", "live"): False,
                ("transition", "live_before_chord_seconds"): 0,
            },
        }
        prerequisite = self.failure.removeprefix("missing-")
        if self.failure.startswith("missing-") and prerequisite in (
            "mcpx",
            "bios",
            "hdd",
        ):
            alter_observations(
                report,
                {("prerequisites", prerequisite): {"status": "missing"}},
            )
        else:
            alter_observations(report, changes.get(self.failure, {}))


def xemu_config() -> NativeConfig:
    """Pin xemu and shared input sources without constructing an unrelated NES case."""
    stock = StockContract(LEGACY_SELECTION)
    base = config(("xemu/stock",))
    return dataclasses.replace(
        base,
        inventory={
            **base.inventory,
            **fixture_inventory(
                "/opt/gow-full-x86/suite-gamepad.json",
                "/opt/gow-full-x86/suite-es-input.cfg",
                stock.launcher,
                stock.launcher_source,
                "/usr/bin/udevadm",
                stock.sdl2,
                "/lib/libudev.so.1.6.3",
                *emulator_case("xbox-xemu").inventory_paths(LEGACY_SELECTION),
            ),
        },
    )


@pytest.mark.parametrize("diagnostic", ["no-stream", "signaled-log"])
def test_xemu_observed_exit_retains_its_own_standalone_evidence(
    tmp_path: Path, diagnostic: str
) -> None:
    """Diagnostic classification and final keyboard FDs are not Xbox exit gates."""
    world = XemuWorld(FakeClock(), diagnostic)
    coordinator, report = execute(tmp_path, world, native_config=xemu_config())
    assert report["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    assert rows[0]["case_id"] == "xemu/stock"
    assert rows[0]["status"] == "passed"
    assert record(report["counts"])["passed"] == 1
    observed = record(rows[0]["report"])
    assert record(record(observed["transition"])["emulator"]) == {
        "pid": 91,
        "start": 9100,
    }
    assert record(record(observed["prerequisites"])["hdd"])["route"] == "stock"
    assert record(observed["native_device_consumption"])["input_source"] == "SDL3"
    media_reference = record(observed["media"])["identity"]
    assert media_reference == world.media_reference
    assert (
        record(record(observed["native_device_consumption"])["configured_files"])[
            "dvd_identity"
        ]
        == media_reference
    )
    assert (
        record(
            record(record(observed["transition"])["stock_launch_display"])[
                "disc_format"
            ]
        )["media_identity"]
        == media_reference
    )
    assert report["emulator_exit_coverage"] != "No emulator exit coverage"
    assert (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "xbox-xemu-emulator-before-exit.png"
    ).is_file()
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "xbox-xemu-selection.json"
    )
    assert private.stat().st_mode & 0o777 == 0o600
    assert json.loads(private.read_text())["identity"] == media_reference
    assert "private-xbox-disc" not in json.dumps(public_summary(report))
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert record(rows[0]["cleanup"])["state_removed"] is True


@pytest.mark.parametrize(
    "dvd_identity",
    [
        "0" * 32,
        "1" * 64,
        "xbox/private-xbox-disc.iso",
        None,
    ],
)
def test_xemu_configured_disc_must_match_recorded_selection_reference(
    tmp_path: Path, dvd_identity: object
) -> None:
    """A declared path, old digest or different reference cannot prove consumption."""

    class WrongDiscWorld(XemuWorld):
        """Keep actual-consumer and XISO evidence intact except the TOML disc."""

        @override
        def _configure_xemu_inputs(self, report: dict[str, object]) -> None:
            super()._configure_xemu_inputs(report)
            alter_observations(
                report,
                {
                    (
                        "native_device_consumption",
                        "configured_files",
                        "dvd_identity",
                    ): dvd_identity,
                },
            )

    world = WrongDiscWorld(FakeClock())
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    assert "xemu stock TOML/disc/SDL3 consumer evidence incomplete" in sequence(
        row["errors"]
    )
    observed = record(row["report"])
    display = record(record(observed["transition"])["stock_launch_display"])
    assert (
        record(display["disc_format"])["media_identity"]
        == record(observed["media"])["identity"]
    )
    assert record(observed["native_device_consumption"])["input_source"] == "SDL3"
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


def test_xemu_media_absence_is_nonblocking_and_never_exit_coverage(
    tmp_path: Path,
) -> None:
    """Xbox absence stays an untested skip despite complete owned cleanup."""
    world = XemuWorld(FakeClock(), "absence")
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "incomplete"
    assert row["case_id"] == "xemu/stock"
    assert row["status"] == "blocked"
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["blocked"] == 1
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    probe = record(row["report"])
    assert probe["status"] == "skipped-no-media"
    consumption = record(probe["native_device_consumption"])
    assert consumption["status"] == "untested"
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize("extension", [".iso", ".squashfs"])
@pytest.mark.parametrize(
    ("root_sector", "root_size", "image_size"),
    [
        (33, 28, 71680),
        (264, 2048, 544768),
        (47, 4097, 102400),
        (0, 0, 67584),
        (10, 0, 67584),
        (33, 0, 67584),
        (34, 28, 69660),
    ],
)
def test_xemu_xiso_structure_accepts_supported_extents_on_stock_media_routes(
    tmp_path: Path,
    extension: str,
    root_sector: int,
    root_size: int,
    image_size: int,
) -> None:
    """The host accepts public extent evidence without private paths or bytes.

    For stock squashfs this is evidence about its already resolved inner ISO,
    not the compressed archive. This models host validation only, not a mount,
    emulator launch, executable image or successful guest boot.
    """
    world = XemuWorld(FakeClock())
    world.selection_entry = "xbox/private-xbox-disc" + extension
    world.disc_format = {
        **record(world.disc_format),
        "root_directory_sector": root_sector,
        "root_directory_size": root_size,
        "image_size": image_size,
    }
    coordinator, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "passed"
    assert row["status"] == "passed"
    display = record(
        record(record(row["report"])["transition"])["stock_launch_display"]
    )
    assert display["disc_format"] == world.disc_format
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "xbox-xemu-selection.json"
    )
    assert json.loads(private.read_text())["entry"] == world.selection_entry
    assert "private-xbox-disc" not in json.dumps(public_summary(report))
    assert record(row["cleanup"])["state_removed"] is True


@pytest.mark.parametrize("extension", [".iso", ".squashfs"])
@pytest.mark.parametrize(
    "missing",
    [
        "disc_format",
        "format",
        "sector_size",
        "volume_offset",
        "image_size",
        "root_directory_sector",
        "root_directory_size",
        "media_identity",
    ],
)
def test_xemu_xiso_structure_missing_evidence_cannot_pass_or_be_media_absence(
    tmp_path: Path, extension: str, missing: str
) -> None:
    """An open selected CD and render booleans do not establish Xbox format."""
    world = XemuWorld(FakeClock())
    world.selection_entry = "xbox/private-xbox-disc" + extension
    if missing == "disc_format":
        world.disc_format = None
    else:
        evidence = record(world.disc_format)
        del evidence[missing]
        world.disc_format = evidence
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    observed = record(row["report"])
    display = record(record(observed["transition"])["stock_launch_display"])
    assert all(
        display[key] is True
        for key in (
            "selected_disc_open",
            "render_window",
            "non_dialog",
            "rendered_content",
        )
    )
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("disc_format", True),
        ("disc_format", {}),
        ("format", "iso9660"),
        ("format", True),
        ("media_identity", "0" * 64),
        ("media_identity", "0" * 32),
        ("media_identity", "xbox/private-xbox-disc.iso"),
        ("sector_size", 2352),
        ("sector_size", "2048"),
        ("sector_size", 2048.0),
        ("sector_size", True),
        ("volume_offset", 67584),
        ("volume_offset", True),
        ("volume_offset", 65536.0),
        ("image_size", 67583),
        ("image_size", -1),
        ("image_size", False),
        ("image_size", 73728.0),
        ("root_directory_sector", -1),
        ("root_directory_sector", True),
        ("root_directory_sector", 0x100000000),
        ("root_directory_sector", 34.0),
        ("root_directory_sector", "34"),
        ("root_directory_sector", 36),
        ("root_directory_size", -1),
        ("root_directory_size", True),
        ("root_directory_size", "28"),
        ("root_directory_size", 28.0),
        ("root_directory_size", 0x100000000),
        ("root_directory_size", 4097),
    ],
)
def test_xemu_xiso_structure_invalid_evidence_cannot_pass_or_be_media_absence(
    tmp_path: Path, field: str, value: object
) -> None:
    """Validate format, integer units, supported offset, extent and selection."""
    world = XemuWorld(FakeClock())
    if field == "disc_format":
        world.disc_format = value
    else:
        world.disc_format = {**record(world.disc_format), field: value}
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["status"] == "failed"
    display = record(
        record(record(row["report"])["transition"])["stock_launch_display"]
    )
    assert all(
        display[key] is True
        for key in (
            "selected_disc_open",
            "render_window",
            "non_dialog",
            "rendered_content",
        )
    )
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    "failure",
    [
        "missing-mcpx",
        "missing-bios",
        "missing-hdd",
        "wrong-executable",
        "package-version-only",
        "metadata-helper-failed",
        "wrong-case",
        "unopened-pad",
        "sdl2-only",
        "wrong-port",
        "wrong-environment",
        "wrong-config-path",
        "wrong-disc",
        "writable-firmware",
        "production-hdd",
        "wrong-hdd-seed",
        "unqualified-hdd",
        "missing-sdl3-guid",
        "ambiguous-sdl3-guid",
        "boot-failed",
        "pre-chord-death",
    ],
)
def test_xemu_eligible_backend_or_prerequisite_failure_cannot_pass_or_skip(
    tmp_path: Path, failure: str
) -> None:
    """A nominal pass must not hide missing Xbox inputs or ineffective stock setup."""
    world = XemuWorld(FakeClock(), failure)
    _, report = execute(tmp_path, world, native_config=xemu_config())
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["case_id"] == "xemu/stock"
    assert row["status"] == "failed"
    assert row["report"] is not None
    assert row["isolation"] is not None
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "system", "core"),
    [
        ("snes/snes9x", "snes", "snes9x"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx"),
        ("atari2600/stella", "atari2600", "stella"),
    ],
)
def test_remaining_libretro_smoke_retains_only_selected_observed_exit(
    tmp_path: Path, selector: str, system: str, core: str
) -> None:
    """A selected backend gets its own accepted evidence, never NES coverage."""
    world = RemainingLibretroWorld(FakeClock(), system, core)
    _, report = execute(
        tmp_path, world, native_config=remaining_libretro_config(selector)
    )
    assert report["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    row = rows[0]
    assert row["case_id"] == selector
    assert row["status"] == "passed"
    assert record(row["report"])["core"] == core
    assert record(report["counts"])["passed"] == 1
    assert report["emulator_exit_coverage"] != "No emulator exit coverage"
    output = tmp_path / "output" / ("1" * 32) / str(row["artifact_directory"])
    assert (output / (system + "-" + core + "-emulator-before-exit.png")).is_file()
    assert not (output / "nes-fceumm-emulator-before-exit.png").exists()
    assert "private-title" not in json.dumps(public_summary(report))
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.count("create") == 1
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "system", "core"),
    [
        ("snes/snes9x", "snes", "snes9x"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx"),
        ("atari2600/stella", "atari2600", "stella"),
    ],
)
def test_remaining_libretro_absence_never_claims_exit_or_native_consumption(
    tmp_path: Path, selector: str, system: str, core: str
) -> None:
    """Only the selected row skips, without borrowing another core's success."""
    world = RemainingLibretroWorld(FakeClock(), system, core, "absence")
    _, report = execute(
        tmp_path, world, native_config=remaining_libretro_config(selector)
    )
    assert report["status"] == "incomplete"
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    assert rows[0]["case_id"] == selector
    assert rows[0]["status"] == "blocked"
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 1
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    observed = record(rows[0]["report"])
    assert record(observed["native_device_consumption"])["status"] == "untested"
    assert record(rows[0]["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "system", "core", "failure"),
    [
        ("snes/snes9x", "snes", "snes9x", "other-system"),
        ("snes/snes9x", "snes", "snes9x", "wrong-case-absence"),
        ("snes/snes9x", "snes", "snes9x", "other-backend-core"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx", "other-core"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx", "other-backend-info"),
        ("atari2600/stella", "atari2600", "stella", "other-case"),
        ("atari2600/stella", "atari2600", "stella", "unopened-final"),
        ("snes/snes9x", "snes", "snes9x", "launcher-error"),
        ("megadrive/genesisplusgx", "megadrive", "genesisplusgx", "cleanup-forced"),
        ("atari2600/stella", "atari2600", "stella", "no-chord"),
    ],
)
def test_remaining_libretro_eligible_failure_cannot_pass_or_become_media_skip(
    tmp_path: Path, selector: str, system: str, core: str, failure: str
) -> None:
    """Valid receiver/profile evidence cannot repair wrong consumers or exit."""
    world = RemainingLibretroWorld(FakeClock(), system, core, failure)
    _, report = execute(
        tmp_path, world, native_config=remaining_libretro_config(selector)
    )
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == selector
    assert row["status"] == "failed"
    assert row["report"] is not None
    assert row["isolation"] is not None
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert "input" in world.effects
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects.count("create") == 1
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "case"),
    [
        ("snes/snes9x", "snes-snes9x"),
        ("megadrive/genesisplusgx", "megadrive-genesisplusgx"),
        ("atari2600/stella", "atari2600-stella"),
    ],
)
def test_remaining_libretro_plan_is_separate_and_target_independent(
    selector: str,
    case: str,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real CLI advertises one implemented subset without remote permission."""
    monkeypatch.delenv("BATOCERA_GOW_SSH_TARGET", raising=False)
    assert main(["list", selector]) == 0
    plan = record(json.loads(capsys.readouterr().out))
    declarations = sequence(plan["cases"])
    assert len(declarations) == 1
    assert record(declarations[0])["id"] == selector
    assert record(declarations[0])["legacy_name"] == case
    assert plan["native_effects"] is False


def test_remaining_libretro_refuses_another_system_reproduction_before_run() -> None:
    """A NES selection cannot start a SNES lifecycle or be treated as absence."""
    with pytest.raises(NativeError, match="Reproduction system"):
        dataclasses.replace(
            remaining_libretro_config("snes/snes9x"),
            selection={"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
        )


@pytest.mark.parametrize("diagnostic", ["none", "signaled-log", "no-stream"])
def test_nes_smoke_keeps_native_evidence_and_cleanup_separate(
    tmp_path: Path, diagnostic: str
) -> None:
    """Observed exit passes without log classification or a replacement frontend."""
    world = EmulatorWorld(FakeClock(), diagnostic)
    _, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    assert record(report["counts"])["passed"] == 1
    assert "private-title" not in json.dumps(public_summary(report))
    assert world.effects.count("input") == 1
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert world.effects[-1] == "remove_state"


def test_nes_media_absence_is_nonblocking_but_never_exit_coverage(
    tmp_path: Path,
) -> None:
    """NES absence cannot contribute emulator exit coverage."""
    world = EmulatorWorld(FakeClock(), "absence")
    _, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "incomplete"
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 1
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    ("selector", "failure"),
    [
        ("nes/fceumm", failure)
        for failure in (
            "wrong-process",
            "forced",
            "receiver-only",
            "no-chord",
            "unreleased-chord",
            "old-assertion",
            "cleanup-forced",
            "cleanup-failed",
            "no-profile-consumption",
            "launcher-error",
            "capture-loss",
            "wrong-asset",
            "wrong-backend",
            "missing-termination",
            "wrong-termination-process",
            "wrong-termination-source",
            "emulator-live",
            "launcher-pending",
            "wrong-launcher",
            "missing-classification",
            "wrong-classifier",
            "unknown-mode",
            "fallback-mode",
            "wrong-sdl",
            "wrong-udev",
        )
    ]
    + [
        (selector, failure)
        for failure in (
            "no-chord",
            "unreleased-chord",
            "no-profile-consumption",
            "launcher-error",
            "emulator-live",
            "wrong-termination-process",
            "cleanup-forced",
            "capture-loss",
        )
        for selector in ("duckstation/opengl", "xemu/stock")
    ],
)
def test_incomplete_emulator_evidence_fails_and_still_cleans_owned_state(
    tmp_path: Path, selector: str, failure: str
) -> None:
    """Each backend rejects incomplete evidence while retaining owned cleanup."""
    world: EmulatorWorld
    if selector == "nes/fceumm":
        world = EmulatorWorld(FakeClock(), failure)
        selected_config = config(("nes/fceumm",))
    elif selector == "duckstation/opengl":
        world = DuckstationWorld(FakeClock(), failure)
        selected_config = duckstation_config()
    else:
        world = XemuWorld(FakeClock(), failure)
        selected_config = xemu_config()
    _, report = execute(
        tmp_path,
        world,
        native_config=selected_config,
    )
    assert report["status"] == "failed"
    assert record(report["counts"])["passed"] == 0
    case = record(sequence(report["cases"])[0])
    assert case["isolation"] is not None
    assert case["report"] is not None
    assert "input" in world.effects
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize("mismatch", ["changed", "missing", "additional"])
def test_nes_integrity_mismatch_prevents_selection_seed_and_input(
    tmp_path: Path, mismatch: str
) -> None:
    """Independent file observations must reject incompatible expected inventory."""
    world = EmulatorWorld(FakeClock())
    world.reproducing = True
    configuration = config(("nes/fceumm",))
    inventory = dict(configuration.inventory)
    if mismatch == "changed":
        inventory["/usr/bin/retroarch"] = {"size": 999}
    elif mismatch == "missing":
        del inventory["/opt/gow-full-x86/suite-es-input.cfg"]
    else:
        inventory["/opt/gow-full-x86/unobserved.py"] = {}
    configuration = dataclasses.replace(
        configuration,
        inventory=inventory,
        selection={"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
    )
    _, report = execute(tmp_path, world, native_config=configuration)
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    assert case["isolation"] is None
    assert case["report"] is None
    assert "reproduction" not in world.effects
    assert "input" not in world.effects
    assert world.effects[-1] == "remove_state"


def test_media_mount_failure_prevents_eligibility_and_input(tmp_path: Path) -> None:
    """Writable content mounts prevent eligibility checks and native input."""
    world = EmulatorWorld(FakeClock(), "writable-media")
    _, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    assert "input" not in world.effects
    assert world.effects[-1] == "remove_state"


def test_reproduction_is_seeded_only_after_inspection_and_before_input(
    tmp_path: Path,
) -> None:
    """Reproduction is inspected before seeding and seeded before input leases."""
    world = EmulatorWorld(FakeClock())
    world.reproducing = True
    configuration = dataclasses.replace(
        config(("nes/fceumm",)),
        selection={"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
    )
    _, report = execute(tmp_path, world, native_config=configuration)
    assert report["status"] == "passed"
    actions = [request["action"] for request in world.requests]
    assert actions.index("integrity") < actions.index("seed_selection")
    assert world.effects.index("reproduction") < world.effects.index("input")


def test_private_reproduction_reader_preserves_only_the_owned_record(
    tmp_path: Path,
) -> None:
    """An owner-only reproduction record survives reading without extra fields."""
    tmp_path.chmod(0o700)
    path = tmp_path / "selection.json"
    document = {"schema": 1, "system": "nes", "entry": "nes/private-title.nes"}
    path.write_text(json.dumps(document))
    path.chmod(0o600)
    assert read_reproduction_record(path) == document


@pytest.mark.parametrize(
    "failure", ["symlink", "public-file", "public-parent", "oversize", "special"]
)
def test_private_reproduction_reader_refuses_unsafe_files(
    tmp_path: Path, failure: str
) -> None:
    """Unsafe reproduction files cannot supply authority for a selected run."""
    tmp_path.chmod(0o700)
    path = tmp_path / "selection.json"
    path.write_text('{"schema":1,"system":"nes"}')
    path.chmod(0o600)
    if failure == "symlink":
        target = tmp_path / "target.json"
        path.rename(target)
        path.symlink_to(target)
    elif failure == "public-file":
        path.chmod(0o644)
    elif failure == "public-parent":
        tmp_path.chmod(0o755)
    elif failure == "oversize":
        path.write_bytes(b" " * (1024 * 1024 + 1))
    else:
        path.unlink()
        os.mkfifo(path, 0o600)
    with pytest.raises((NativeError, OSError)):
        read_reproduction_record(path)


def test_failed_probe_keeps_already_published_private_selection(tmp_path: Path) -> None:
    """Final probe loss does not discard the already published private selection."""
    world = EmulatorWorld(FakeClock(), "report-loss")
    coordinator, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    assert world.effects[-1] == "remove_state"
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "nes-fceumm-selection.json"
    )
    assert record(json.loads(private.read_text()))["entry"] == "nes/private-title.nes"
    assert private.stat().st_mode & 0o777 == 0o600
    assert "private-title" not in json.dumps(public_summary(report))


class InterruptedEmulatorTeardown(EmulatorProbe):
    """Inject distinct startup and teardown failures around real publication."""

    @override
    def run(self) -> None:
        """Fail before an emulator is pinned, with an original private operand."""
        self.boundary = "emulator-startup"
        message = "Original startup test failure"
        raise OSError(errno.EIO, message, "private-startup-operand")

    @override
    def close(self) -> list[str]:
        """Interrupt teardown and make the final report's exclusive write fail."""
        (self.directory / "emulator-probe.json.partial").touch(mode=0o600)
        message = "Secondary teardown test failure"
        raise OSError(errno.EBUSY, message)


class FilesystemEmulatorWorld(EmulatorWorld):
    """Collect real atomic publications through the helper before real removal."""

    def __init__(self, root: Path, report_failure: str) -> None:
        """Stage atomic filesystem evidence for a controlled final-report failure."""
        super().__init__(FakeClock())
        self.root: Path
        self.report_failure: str
        self.root, self.report_failure = root, report_failure
        self.state: OwnedState | None = None
        self.published: bool = False

    def _publish_damaged_evidence(self, directory: Path) -> None:
        """Publish the selected bad report or replace the failure capture."""
        if self.report_failure == "malformed":
            resources.publish_bytes(directory / "emulator-probe.json", b"{broken")
        elif self.report_failure == "unsafe-report":
            (directory / "emulator-probe.json").symlink_to("absent-target")
        elif self.report_failure in ("symlink", "hardlink", "public", "fifo"):
            capture = directory / "emulator-failure.png"
            capture.unlink()
            foreign = self.root / "foreign.png"
            foreign.write_bytes(fixture_png())
            foreign.chmod(0o600)
            if self.report_failure == "symlink":
                capture.symlink_to(foreign)
            elif self.report_failure == "hardlink":
                os.link(foreign, capture)
            elif self.report_failure == "fifo":
                os.mkfifo(capture, 0o600)
            else:
                capture.write_bytes(fixture_png())
                capture.chmod(0o644)

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Use actual helper collection and owned removal around modeled input."""
        action = value["action"]
        if action == "collect":
            # Docker attribution has its separate delivered-helper seam above.
            # This fixture owns filesystem collection, not a native Docker host.
            return Operations(
                dict(value, host_root=str(self.root), observe_incomplete=False)
            ).dispatch()
        result = super().request(value, timeout)
        if action == "allocate":
            self.state = OwnedState(
                self.root,
                text(value["case_id"]),
                text(value["token"]),
                os.getuid(),
                os.getgid(),
            )
            pin = self.state.allocate()
            directory = self.state.path / ".native-evidence"
            if self.report_failure == "missing":
                assert execute_probe(InterruptedEmulatorTeardown(directory)) == 1
                assert not (directory / "emulator-probe.json").exists()
            else:
                resources.publish_json(
                    directory / "startup.json", {"uid": 1000, "gid": 1000}
                )
            return {"pin": pin}
        if action == "lease" and not self.published:
            assert self.state is not None
            directory = self.state.path / ".native-evidence"
            resources.publish_bytes(
                directory / "emulator-before-exit.png", fixture_png()
            )
            resources.publish_bytes(directory / "emulator-failure.png", fixture_png())
            if self.report_failure != "missing":
                diagnostics.publish_selected_log(
                    directory, ["owned failure observation"]
                )
            resources.publish_json(
                directory / "emulator-chord-released.json",
                {
                    "status": "incomplete",
                    "boundary": "chord-released",
                    "observations": {"chord": {"pressed": True, "released": True}},
                },
            )
            resources.publish_json(
                directory / "selection.json",
                {"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
            )
            # A killed encoder leaves only the nonpublished name. Arbitrary
            # owned files are not selected evidence, even if they are valid PNGs.
            (directory / "emulator-failure.png.partial").write_bytes(fixture_png()[:30])
            (directory / "render-sample.png").write_bytes(fixture_png())
            self._publish_damaged_evidence(directory)
            self.published = True
        elif action == "remove_state":
            assert self.state is not None
            self.state.remove(record(value["pin"]))
        return result


@pytest.mark.parametrize("report_failure", ["missing", "malformed", "unsafe-report"])
def test_complete_failure_captures_survive_missing_report_and_real_owned_cleanup(
    tmp_path: Path, report_failure: str
) -> None:
    """Missing, corrupt or unsafe final proof cannot discard safe sibling bytes."""
    world = FilesystemEmulatorWorld(tmp_path, report_failure)
    coordinator, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    assert record(report["counts"])["passed"] == 0
    case = record(sequence(report["cases"])[0])
    assert case["isolation"] is not None
    assert case["report"] is None
    assert record(case["cleanup"])["status"] == "passed"
    assert world.state is not None
    assert not world.state.path.exists()
    assert world.effects.count("input") == 1
    assert world.effects[-1] == "remove_state"
    output = coordinator.artifacts.path / str(case["artifact_directory"])
    for name in ("emulator-before-exit.png", "emulator-failure.png"):
        path = output / ("nes-fceumm-" + name)
        assert path.read_bytes() == fixture_png()
        assert path.stat().st_mode & 0o777 == 0o600
    assert (output / "nes-fceumm-selection.json").is_file()
    boundary = output / "nes-fceumm-emulator-chord-released.json"
    assert record(json.loads(boundary.read_text(encoding="utf-8")))["status"] == (
        "incomplete"
    )
    assert boundary.stat().st_mode & 0o777 == 0o600
    if report_failure == "missing":
        assert "Completed owned container lacks its final report" in sequence(
            case["errors"]
        )
        for name in ("failure", "cleanup-start"):
            checkpoint_path = output / f"nes-fceumm-emulator-{name}.json"
            checkpoint = record(json.loads(checkpoint_path.read_bytes()))
            assert checkpoint["status"] == "incomplete"
            assert checkpoint["boundary"] == name
            assert record(checkpoint["observations"])["original_failure"] == {
                "operation": "emulator-startup",
                "class": "OSError",
                "errno": errno.EIO,
                "message": "[Errno 5] Original startup test failure: "
                "'private-startup-operand'",
            }
            assert checkpoint_path.stat().st_mode & 0o777 == 0o600
        assert not (output / "nes-fceumm-emulator-cleanup-returned.json").exists()
        assert "private-startup-operand" not in json.dumps(public_summary(report))
        selected_log = (output / "nes-fceumm-selected.log").read_text(encoding="utf-8")
        assert "Owned emulator cleanup did not complete" in selected_log
        assert "private-startup-operand" not in selected_log
    assert not any(
        ".partial" in path.name or "render-sample" in path.name
        for path in output.iterdir()
    )


@pytest.mark.parametrize("unsafe", ["symlink", "hardlink", "public", "fifo"])
def test_unsafe_capture_is_not_read_and_does_not_discard_safe_owned_evidence(
    tmp_path: Path, unsafe: str
) -> None:
    """An unsafe capture is refused without losing other complete owned evidence."""
    world = FilesystemEmulatorWorld(tmp_path, unsafe)
    coordinator, report = execute(tmp_path, world, selectors=("nes/fceumm",))
    assert report["status"] == "failed"
    case = record(sequence(report["cases"])[0])
    assert any(
        "Selected evidence unavailable" in text(error)
        for error in sequence(case["errors"])
    )
    assert record(case["cleanup"])["status"] == "passed"
    assert world.state is not None
    assert not world.state.path.exists()
    assert (tmp_path / "foreign.png").read_bytes() == fixture_png()
    output = coordinator.artifacts.path / str(case["artifact_directory"])
    assert (
        output / "nes-fceumm-emulator-before-exit.png"
    ).read_bytes() == fixture_png()
    assert not (output / "nes-fceumm-emulator-failure.png").exists()


@pytest.mark.parametrize("renderer", ["OpenGL", "Vulkan"])
@pytest.mark.parametrize(
    "failure",
    [
        "none",
        "wrong-renderer",
        "missing-active-renderer",
        "wrong-active-renderer",
        "wrong-renderer-pid",
        "wrong-visual",
        "wrong-discovery",
    ],
)
def test_duckstation_variants_require_their_own_active_mode_and_correction(
    tmp_path: Path,
    renderer: str,
    failure: str,
) -> None:
    """Each renderer needs its own active mode and applicable visual correction."""
    world = DuckstationWorld(clock=FakeClock(), failure=failure, renderer=renderer)
    native_config = dataclasses.replace(
        duckstation_config(),
        selectors=(
            "duckstation/vulkan" if renderer == "Vulkan" else "duckstation/opengl",
        ),
    )
    coordinator, report = execute(tmp_path, world, native_config=native_config)
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["case_id"] == (
        "duckstation/vulkan" if renderer == "Vulkan" else "duckstation/opengl"
    )
    assert row["status"] == "failed"
    assert row["behavior"] == ("passed" if failure == "none" else "failed")
    assert row["diagnostics"] == "failed"
    if failure != "none":
        assert any(
            "selected/active renderer or Qt correction evidence differs" in text(error)
            for error in sequence(row["errors"])
        )
    assert record(row["cleanup"])["status"] == "passed"
    assert world.effects[-1] == "remove_state"
    assert (
        coordinator.artifacts.path
        / str(row["artifact_directory"])
        / (str(row["legacy_name"]) + "-selection.json")
    ).is_file()


@pytest.mark.parametrize("active", ["OpenGL", "OpenGLES", "Vulkan"])
@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "fallback",
        "xcb",
        "missing-plugin",
        "missing-fastboot",
        "visual",
        "discovery",
        "wrong-display",
        "no-surface",
        "two-surfaces",
    ],
)
def test_native_duckstation_renderer_requires_its_actual_wayland_contract(
    tmp_path: Path, active: str, fault: str
) -> None:
    """Native Qt requires its own backend and surface, not an X11 visual handoff."""
    selected = "Vulkan" if active == "Vulkan" else "OpenGL"
    clock = FakeClock()
    world = DuckstationWorld(clock, renderer=selected)
    probe = world.passing_report([])
    probe["case"] = world.case_name
    world.configure_duckstation(probe)
    backend = record(probe["backend_identity"])
    backend["package_source"] = None
    probe["backend_identity"] = backend
    bios = record(record(probe["prerequisites"])["bios"])
    bios["fast_boot"] = fault != "missing-fastboot"
    probe["prerequisites"] = {"bios": bios}
    renderer = record(probe["renderer"])
    renderer.update(
        active=active,
        visual_argument=None,
        discovery="not-run",
        qt_platform="wayland",
        qt_platform_plugin="/usr/lib/qt6/plugins/platforms/libqwayland.so",
    )
    display = record(record(probe["transition"])["stock_launch_display"])
    display.update(protocol="wayland", active_toplevel_count=1)
    if fault == "fallback":
        renderer["active"] = "OpenGL" if selected == "Vulkan" else "Vulkan"
    elif fault == "xcb":
        renderer["qt_platform"] = "xcb"
    elif fault == "missing-plugin":
        del renderer["qt_platform_plugin"]
    elif fault == "visual":
        renderer["visual_argument"] = "0x125"
    elif fault == "discovery":
        renderer["discovery"] = "live-egl-x11"
    elif fault == "wrong-display":
        display["protocol"] = "x11"
    elif fault in ("no-surface", "two-surfaces"):
        display["active_toplevel_count"] = 0 if fault == "no-surface" else 2
    probe["renderer"] = renderer
    identifier = uuid4().hex
    selection = ImageSelection("44", "v3", "stock-labwc")
    coordinator = Coordinator(
        dataclasses.replace(
            duckstation_config(),
            image_selection=selection,
            catalog=load_catalog(
                Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
            ),
            inventory=fixture_inventory(
                *emulator_case(world.case_name).inventory_paths(selection)
            ),
        ),
        world,
        clock,
        Artifacts(tmp_path, identifier),
        identifier,
    )
    try:
        if fault == "none":
            coordinator.validate_duckstation(
                probe,
                record(probe["profile"]),
                record(probe["native_device_consumption"]),
                display,
            )
        else:
            with pytest.raises(NativeError):
                coordinator.validate_duckstation(
                    probe,
                    record(probe["profile"]),
                    record(probe["native_device_consumption"]),
                    display,
                )
    finally:
        coordinator.artifacts.close()


def test_full_matrix_keeps_absent_media_separate_from_failed_run_evidence() -> None:
    """Six absent backends can pass eligibility, never failed evidence or coverage."""
    rows: list[dict[str, object]] = [
        {"name": "frontend", "status": "passed"},
        {"name": "receivers", "status": "passed"},
    ]
    rows.extend(
        {
            "name": name,
            "status": "skipped-no-media",
            "reason": "Skipped: no compatible mounted media",
        }
        for name in (
            "nes-fceumm",
            "snes-snes9x",
            "megadrive-genesisplusgx",
            "atari2600-stella",
            "psx-duckstation",
            "psx-duckstation-vulkan",
            "xbox-xemu",
        )
    )
    receivers: list[dict[str, object]] = [
        {"name": name, "status": "passed"} for name in RECEIVER_CASES
    ]
    result = native_matrix.aggregate_regression(
        rows, receivers, evidence_complete=False, cleanup_complete=True
    )
    assert result["status"] == "failed"
    assert result["emulator_exit_coverage"] == "No emulator exit coverage"
    assert result["backend_counts"] == {
        "passed": 0,
        "failed": 0,
        "skipped-no-media": 6,
        "blocked": 0,
        "interrupted": 0,
        "not-run": 2,
    }
    assert len(sequence(result["regression_matrix"])) == 8
    assert record(result["counts"])["passed"] == 2


def matrix_config(
    selectors: tuple[str, ...] = (
        "frontend/full",
        "transport/lifecycle",
        "nes/fceumm",
        "snes/snes9x",
        "megadrive/genesisplusgx",
        "atari2600/stella",
        "duckstation/opengl",
        "duckstation/vulkan",
        "xemu/stock",
        "mrboom/x11",
        "xenia/canary",
    ),
) -> NativeConfig:
    """Combine independent installed-inventory fixtures without native claims."""
    return dataclasses.replace(
        config(("nes/fceumm",)),
        selectors=selectors,
        inventory={
            **remaining_libretro_config("snes/snes9x").inventory,
            **duckstation_config().inventory,
            **xemu_config().inventory,
            **fixture_inventory(
                *(path for case in LEGACY_CASES for path in case.inventory_paths())
            ),
        },
    )


class MatrixWorld(World):
    """Run existing lifecycle/behavior models as separate sequential owners."""

    def __init__(
        self,
        *,
        absent: bool = False,
        fail_case: str = "",
        unsafe_cleanup: bool = False,
        changed_qualified_input: bool = False,
        cleanup_failure_case: str = "",
    ) -> None:
        """Select independent case owners and optional lifecycle-failure controls."""
        super().__init__(FakeClock())
        self.current: World | None = None
        self.absent: bool = absent
        self.fail_case: str = fail_case
        self.unsafe_cleanup: bool = unsafe_cleanup
        self.cleanup_failure_case: str = cleanup_failure_case
        self.changed_qualified_input: bool = changed_qualified_input
        self.allocations: list[str] = []
        self.removals: list[str] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch sequential modeled owners without sharing owned case state."""
        action = text(value["action"])
        if action == "provider-preflight":
            self.requests.append(value)
            return missing_provider_fixture()
        if action == "allocate":
            self._allocate_case(value)
        if action == "create" and isinstance(self.current, EmulatorWorld):
            runner = record(record(value["payload"])["runner"])
            self.current.reproducing = "GOW_EMULATOR_REPRODUCE=1" in sequence(
                runner["env"]
            )
            self.current.negative_control = next(
                (
                    item.removeprefix("GOW_EMULATOR_NEGATIVE_CONTROL=")
                    for item in sequence(runner["env"])
                    if isinstance(item, str)
                    and item.startswith("GOW_EMULATOR_NEGATIVE_CONTROL=")
                ),
                "none",
            )
        if action == "verify_qualified":
            assert self.current is not None
            assert not self.current.leased
            self.effects.append("qualified-input-check")
            self.requests.append(value)
            return {"matched": not self.changed_qualified_input}
        result = (
            self.current.request(value, timeout)
            if self.current is not None
            else super().request(value, timeout)
        )
        if action == "integrity":
            result["inventory"] = matrix_config().inventory
        if action == "remove_state":
            self.removals.append(self.allocations[-1])
        if action == "collect":
            files = record(result["files"])
            if "selection.json" in files and "emulator-probe.json" in files:
                probe = record(
                    json.loads(base64.b64decode(text(files["emulator-probe.json"])))
                )
                selection = record(
                    json.loads(base64.b64decode(text(files["selection.json"])))
                )
                selection["identity"] = record(probe["media"])["identity"]
                selection["members"] = [["private-title", [1, 2, 3, 4], 1]]
                files["selection.json"] = base64.b64encode(
                    json.dumps(selection).encode()
                ).decode()
                result["files"] = files
        return result

    def _allocate_case(self, value: dict[str, object]) -> None:
        """Create a case-specific owner only after the prior owner was removed."""
        assert len(self.allocations) == len(self.removals), (
            "previous owner still exists"
        )
        name = text(value["case_id"]).split("-", 2)[2]
        self.allocations.append(name)
        failure = (
            "wrong-process"
            if name == self.fail_case
            else "absence"
            if self.absent
            else "none"
        )
        if name == "nes-fceumm":
            self.current = EmulatorWorld(self.clock, failure)
        elif name.startswith(("snes-", "megadrive-", "atari2600-")):
            system, core = name.split("-", 1)
            self.current = RemainingLibretroWorld(self.clock, system, core, failure)
        elif name.startswith("psx-"):
            self.current = DuckstationWorld(
                self.clock,
                failure,
                "Vulkan" if name.endswith("-vulkan") else "OpenGL",
            )
        elif name == "xbox-xemu":
            self.current = XemuWorld(self.clock, failure)
        else:
            self.current = World(self.clock)
        self.current.debug = self.debug
        self.current.effects = self.effects
        self.current.requests = self.requests
        if self.unsafe_cleanup or name == self.cleanup_failure_case:
            self.current.fail_stop = True


def passing_matrix_rows() -> list[dict[str, object]]:
    """Supply validated dispositions at the approved aggregation seam."""
    return [
        {"name": name, "status": "passed"}
        for name in (
            "frontend",
            "receivers",
            *(case.identifier for case in LEGACY_CASES),
        )
    ]


def test_legacy_regression_refuses_receiver_summaries_without_transport() -> None:
    """Five passing summaries cannot replace independent eight-phase receipts."""
    result = native_matrix.aggregate_regression(
        cases=passing_matrix_rows(),
        receivers=[{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["full_regression_gate"] is False
    assert "Eight independent native input diagnostics incomplete" in sequence(
        result["aggregation_errors"]
    )


def test_required_media_skip_never_satisfies_complete_regression() -> None:
    """An eligible subset cannot qualify a required emulator that never ran."""
    rows = passing_matrix_rows()
    rows[4].update(
        status="skipped-no-media", reason="Skipped: no compatible mounted media"
    )
    result = native_matrix.aggregate_regression(
        cases=rows,
        receivers=[{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["full_regression_gate"] is False
    assert result["status"] == "failed"
    assert record(result["counts"])["skipped-no-media"] == 1
    assert "megadrive-genesisplusgx" not in sequence(result["emulator_exit_cases"])


@pytest.mark.parametrize(
    "missing", ["frontend", "receivers", *(case.identifier for case in LEGACY_CASES)]
)
def test_regression_cannot_pass_a_missing_required_case(missing: str) -> None:
    """A missing Vulkan result cannot be supplied by OpenGL or another backend."""
    result = native_matrix.aggregate_regression(
        [row for row in passing_matrix_rows() if row["name"] != missing],
        [{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["status"] == "failed"
    assert record(result["counts"])["not-run"] == 1
    assert result["full_regression_gate"] is False


@pytest.mark.parametrize(
    "outcome", ["failed", "blocked", "interrupted", "not-run", "unknown"]
)
def test_regression_preserves_nonpassing_backend_dispositions(outcome: str) -> None:
    """Nominal passing neighbors do not hide an independently failed variant."""
    rows = passing_matrix_rows()
    next(row for row in rows if row["name"] == "psx-duckstation-vulkan")["status"] = (
        outcome
    )
    result = native_matrix.aggregate_regression(
        rows,
        [{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["status"] == "failed"
    duck = next(
        record(row)
        for row in sequence(result["regression_matrix"])
        if any(
            record(variant)["name"] == "psx-duckstation-vulkan"
            for variant in sequence(record(row)["variants"])
        )
    )
    assert duck["status"] != "passed"
    assert (
        next(
            record(variant)
            for variant in sequence(duck["variants"])
            if record(variant)["name"] == "psx-duckstation-vulkan"
        )["status"]
        == outcome
    )


@pytest.mark.parametrize(
    "failure",
    ["duplicate", "receiver", "evidence", "cleanup", "interruption", "false-skip"],
)
def test_regression_run_level_and_assertion_failures_veto_success(failure: str) -> None:
    """Behavior counts cannot override independent report, isolation or cleanup loss."""
    rows = passing_matrix_rows()
    receivers: list[dict[str, object]] = [
        {"name": name, "status": "passed"} for name in RECEIVER_CASES
    ]
    if failure == "duplicate":
        rows.append(dict(rows[-1]))
    if failure == "receiver":
        receivers.pop()
    if failure == "false-skip":
        rows[-1]["status"] = "skipped-no-media"
        rows[-1]["reason"] = "Eligible input failed to launch"
    result = native_matrix.aggregate_regression(
        rows,
        receivers,
        evidence_complete=failure != "evidence",
        cleanup_complete=failure != "cleanup",
        interrupted=failure == "interruption",
    )
    assert result["status"] == "failed"
    assert result["full_regression_gate"] is False


def test_full_regression_runs_all_owners_and_honest_zero_media_coverage(
    tmp_path: Path,
) -> None:
    """Private-media absences cannot qualify shipped-ROM or unrun required owners."""
    world = MatrixWorld(absent=True)
    _, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    rows = {record(row)["case_id"]: record(row) for row in sequence(report["cases"])}
    assert rows["frontend/full"]["status"] == "visual review pending"
    assert rows["transport/lifecycle"]["status"] == "passed"
    assert report["full_frontend_receiver_gate"] is False
    assert all(
        rows[identifier]["status"] == "blocked"
        for identifier in (
            "nes/fceumm",
            "snes/snes9x",
            "megadrive/genesisplusgx",
            "atari2600/stella",
            "duckstation/opengl",
            "duckstation/vulkan",
            "xemu/stock",
        )
    )
    assert rows["mrboom/x11"]["status"] != "blocked"
    assert rows["xenia/canary"]["status"] != "passed"
    for identifier in ("duckstation/opengl", "duckstation/vulkan"):
        assert rows[identifier]["report"] is None
        assert rows[identifier]["child_action_attempted"] is False
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert (
        world.allocations
        == world.removals
        == [
            "frontend",
            "receivers",
            *(
                case.identifier
                for case in LEGACY_CASES
                if case.system not in ("psx", "xbox360")
            ),
        ]
    )
    assert len(sequence(report["receiver_checks"])) == 5


def test_full_regression_cleanup_barrier_preserves_all_unrun_rows(
    tmp_path: Path,
) -> None:
    """A failed owned stop prevents the next allocation and cannot produce a gate."""
    world = MatrixWorld(absent=True, unsafe_cleanup=True)
    _, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    assert report["cleanup_complete"] is False
    assert world.allocations == ["frontend"]
    assert record(report["counts"])["not-run"] == 10
    cases = [record(row) for row in sequence(report["cases"])]
    assert [(row["case_id"], row["status"]) for row in cases[1:]] == [
        (selector, "not-run") for selector in matrix_config().selectors[1:]
    ]


def test_explicit_non_emulator_selectors_refuse_unknown_rpcs3_without_allocation(
    tmp_path: Path,
) -> None:
    """Explicit non-emulator selection allocates no emulator and rejects RPCS3."""
    configuration = matrix_config(("frontend/full", "transport/lifecycle"))
    with pytest.raises(ValueError, match="Unknown integration selector"):
        dataclasses.replace(configuration, selectors=("ps3/rpcs3",))
    world = MatrixWorld()
    _, report = execute(tmp_path, world, native_config=configuration)
    assert report["status"] == "visual review pending"
    assert report["full_regression_gate"] is False
    assert world.allocations == ["frontend", "receivers"]
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"


@pytest.mark.parametrize(
    "change",
    [
        "none",
        "evidence",
        "image",
        "firmware",
        "profile",
        "media",
        "image_profile",
        "build_id",
    ],
)
def test_expanded_qualification_revalidates_retained_exact_inputs(
    tmp_path: Path, change: str
) -> None:
    """Real coordinator artifacts are required, not a hand-written qualified flag."""
    world = MatrixWorld()
    configuration = dataclasses.replace(matrix_config(), selectors=("nes/fceumm",))
    first, report = execute(tmp_path / "first", world, native_config=configuration)
    assert report["status"] == "passed"
    proof_path = first.artifacts.path / "nes-fceumm-qualification.json"
    if change == "evidence":
        (
            first.artifacts.path
            / str(record(sequence(report["cases"])[0])["artifact_directory"])
            / "nes-fceumm-emulator-before-exit.png"
        ).unlink()
    elif change != "none":
        proof = json.loads(proof_path.read_text(encoding="utf-8"))
        proof["qualification"]["identity"][change] = {
            "image_profile": "batocera-v44-v3",
            "build_id": "f" * 32,
        }.get(change, "different-input")
        proof_path.write_text(json.dumps(proof), encoding="utf-8")
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    try:
        target = Coordinator(
            matrix_config(
                (
                    "frontend/full",
                    "transport/lifecycle",
                )
            ),
            MatrixWorld(),
            FakeClock(),
            artifacts,
            "2" * 32,
        )
        if change != "none":
            with pytest.raises((NativeError, OSError, ValueError)):
                target.load_qualification(proof_path)
        else:
            qualified = target.load_qualification(proof_path)
            assert qualified.identity.case == "nes-fceumm"
            assert qualified.selection["identity"] == qualified.identity.media
            assert qualified.identity.image_profile == "batocera-v43.1-generic"
            assert qualified.identity.build_id == "e" * 32
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "damage", ["health", "invalid-health", "context", "under-lock"]
)
def test_current_qualification_requires_original_shared_proof_before_effects(
    tmp_path: Path,
    damage: str,
) -> None:
    """Real producer qualifications cannot bypass saved-run shared admission."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(),
        native_config=dataclasses.replace(matrix_config(), selectors=("nes/fceumm",)),
    )
    assert report["status"] == "passed"
    proof = first.artifacts.path / "nes-fceumm-qualification.json"
    world = MatrixWorld()
    with Artifacts(tmp_path / "next", "2" * 32) as artifacts:
        target = Coordinator(
            matrix_config(("nes/fceumm",)),
            FixtureTransport(world),
            world.clock,
            artifacts,
            "2" * 32,
        )
        qualified = target.load_qualification(proof)
        if damage == "context":
            (proof.parent / "run-context.json").unlink()
        else:
            health = sequence(report["service_health_observations"])
            assert len(health) >= 2
            health_path = proof.parent / text(health[0])
            if damage == "invalid-health":
                health_path.write_bytes(b'{"pulse_audio":{"status":"unavailable"}}')
            else:
                health_path.unlink()
        if damage == "under-lock":
            target.config = dataclasses.replace(
                target.config,
                qualified_inputs={"nes-fceumm": qualified},
            )
            with pytest.raises((NativeError, OSError)):
                target.run()
        else:
            with pytest.raises((NativeError, OSError)):
                target.load_qualification(proof)
    assert world.effects == []
    assert world.allocations == []


def test_qualified_complete_case_from_behavior_failed_run_keeps_valid_shared_proof(
    tmp_path: Path,
) -> None:
    """An unrelated behavioral failure is not an aggregate-pass prerequisite."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(fail_case="snes-snes9x"),
        native_config=matrix_config(("nes/fceumm", "snes/snes9x")),
    )
    assert report["status"] == "failed"
    assert report["cleanup_complete"] is True
    original = (first.artifacts.path / "report.json").read_bytes()
    with Artifacts(tmp_path / "next", "2" * 32) as artifacts:
        world = MatrixWorld()
        target = Coordinator(
            matrix_config(("nes/fceumm",)),
            FixtureTransport(world),
            world.clock,
            artifacts,
            "2" * 32,
        )
        qualified = target.load_qualification(
            first.artifacts.path / "nes-fceumm-qualification.json",
        )
        assert qualified.identity.case == "nes-fceumm"
        assert world.effects == []
    assert (first.artifacts.path / "report.json").read_bytes() == original


class SelectedEnvironmentWorld(MatrixWorld):
    """Supply required selected consumer fields beside nonsecret privacy controls."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Add privacy controls beside the selected standalone input environment."""
        result = super().request(value, timeout)
        if value["action"] == "collect":
            files = record(result["files"])
            if "emulator-probe.json" in files:
                probe = record(
                    json.loads(base64.b64decode(text(files["emulator-probe.json"])))
                )
                consumption = record(probe["native_device_consumption"])
                environment = record(consumption["environment"])
                environment["UNSELECTED_PRIVATE_VALUE"] = (
                    "synthetic-replay-private-marker"
                )
                consumption["environment"] = environment
                probe["native_device_consumption"] = consumption
                probe["argv"] = ["synthetic-replay-private-marker"]
                probe["wrapper"] = {"data": "synthetic-replay-private-marker"}
                probe["authorization"] = "synthetic-replay-private-marker"
                files["emulator-probe.json"] = base64.b64encode(
                    json.dumps(probe).encode()
                ).decode()
                result["files"] = files
        return result


@pytest.mark.parametrize(
    ("case_name", "selector"),
    [
        ("psx-duckstation", "duckstation/opengl"),
        ("psx-duckstation-vulkan", "duckstation/vulkan"),
        ("xbox-xemu", "xemu/stock"),
    ],
)
def test_expanded_standalone_round_trip_preserves_selected_environment(
    tmp_path: Path, case_name: str, selector: str
) -> None:
    """Serialized private proof replays real SDL fields without retaining secrets."""
    first, report = execute(
        tmp_path / "first",
        SelectedEnvironmentWorld(),
        native_config=matrix_config((selector,)),
    )
    assert report["status"] == "passed"
    proof_path = first.artifacts.path / (case_name + "-qualification.json")
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld()
    target = Coordinator(
        matrix_config(("frontend/full", "transport/lifecycle", selector)),
        FixtureTransport(world),
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        qualified = target.load_qualification(proof_path)
        assert "synthetic-replay-private-marker" not in json.dumps(
            public_summary(report)
        )
        selected = record(qualified.probe["native_device_consumption"])
        environment = record(selected["environment"])
        assert "UNSELECTED_PRIVATE_VALUE" not in environment
        assert environment["sdl_mapping_guid"] == "03" * 16
        assert environment["suite_mapping_consumed"] is True
        assert environment["XDG_CONFIG_HOME"] == "/userdata/system/configs"
        if case_name == "xbox-xemu":
            assert environment["LC_NUMERIC"] == "C"
        else:
            assert environment["SDL_JOYSTICK_HIDAPI"] == "0"
        proof = record(json.loads(proof_path.read_text(encoding="utf-8")))
        assert (
            dataclasses.asdict(qualified.identity)
            == record(proof["qualification"])["identity"]
        )
        assert qualified.selection["identity"] == qualified.identity.media
        private_probe = (
            first.artifacts.path
            / str(record(sequence(report["cases"])[0])["artifact_directory"])
            / (case_name + "-emulator-probe.json")
        )
        assert b"synthetic-replay-private-marker" in private_probe.read_bytes()
        assert private_probe.stat().st_mode & 0o777 == 0o600
        target.config = dataclasses.replace(
            target.config, qualified_inputs={case_name: qualified}
        )
        result = target.run()
    finally:
        artifacts.close()
    assert result["status"] == "visual review pending"
    assert world.allocations == world.removals == ["frontend", "receivers", case_name]
    assert world.effects.count("qualified-input-check") == 1
    assert record(result["counts"])["passed"] == 3


@pytest.mark.parametrize(
    "selector", ["duckstation/opengl", "duckstation/vulkan", "xemu/stock"]
)
def test_standalone_invalid_selected_environment_is_not_persisted_as_private_data(
    tmp_path: Path, selector: str
) -> None:
    """Known field names do not permit arbitrary values into retained evidence."""

    class InvalidEnvironmentWorld(SelectedEnvironmentWorld):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = super().request(value, timeout)
            files = record(result.get("files", {}))
            if "emulator-probe.json" in files:
                probe = record(
                    json.loads(base64.b64decode(text(files["emulator-probe.json"])))
                )
                consumption = record(probe["native_device_consumption"])
                environment = record(consumption["environment"])
                consumption["environment"] = dict.fromkeys(
                    environment, "synthetic-replay-private-marker"
                )
                probe["native_device_consumption"] = consumption
                files["emulator-probe.json"] = base64.b64encode(
                    json.dumps(probe).encode()
                ).decode()
                result["files"] = files
            return result

    first, report = execute(
        tmp_path, InvalidEnvironmentWorld(), native_config=matrix_config((selector,))
    )
    assert report["status"] == "failed"
    assert record(sequence(report["cases"])[0])["status"] == "failed"
    assert not list(first.artifacts.path.glob("*-qualification.json"))
    private_probe = (
        first.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / (
            str(record(sequence(report["cases"])[0])["legacy_name"])
            + "-emulator-probe.json"
        )
    )
    assert b"synthetic-replay-private-marker" in private_probe.read_bytes()
    assert private_probe.stat().st_mode & 0o777 == 0o600
    assert "synthetic-replay-private-marker" not in json.dumps(public_summary(report))


@pytest.mark.parametrize(
    ("case_name", "selector"),
    [
        ("psx-duckstation", "duckstation/opengl"),
        ("psx-duckstation-vulkan", "duckstation/vulkan"),
        ("xbox-xemu", "xemu/stock"),
    ],
)
@pytest.mark.parametrize(
    "damage",
    [
        "unlisted",
        "missing",
        "corrupt",
        "malformed",
        "wrong-case",
        "summary-mismatch",
        "lossy-environment",
        "invalid-environment",
        "stale-identity",
    ],
)
def test_expanded_standalone_incomplete_or_inconsistent_proof_refuses_before_transport(
    tmp_path: Path, case_name: str, selector: str, damage: str
) -> None:
    """Even rehashed synthetic proof cannot replace missing native observations."""
    first, report = execute(
        tmp_path / "first", MatrixWorld(), native_config=matrix_config((selector,))
    )
    assert report["status"] == "passed"
    directory = first.artifacts.path
    proof_path = directory / (case_name + "-qualification.json")
    report_path = directory / "report.json"
    capture_name = case_name + "-emulator-probe.json"
    capture_path = (
        directory
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / capture_name
    )
    persisted = record(json.loads(report_path.read_bytes()))
    row = record(sequence(persisted["cases"])[0])
    damage_replay_evidence(row, capture_path, damage)
    persisted["cases"] = [row]
    report_bytes = json.dumps(persisted).encode()
    report_path.write_bytes(report_bytes)
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld()
    target = Coordinator(
        matrix_config(
            (
                "frontend/full",
                "transport/lifecycle",
            )
        ),
        world,
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        with pytest.raises((NativeError, OSError, ValueError)) as failure:
            target.load_qualification(proof_path)
        if damage == "lossy-environment":
            assert "selected native-consumption environment" in str(failure.value)
        assert world.requests == []
        assert world.allocations == []
        assert world.effects == []
    finally:
        artifacts.close()


def damage_replay_evidence(
    row: dict[str, object],
    capture_path: Path,
    damage: str,
) -> None:
    """Damage retained proof while keeping each independent failure observable.

    Args:
        row: Mutable case summary from a real modeled coordinator run.
        capture_path: Persisted complete probe artifact for that case.
        damage: Selected absence, corruption or inconsistent observation scenario.
    """
    captures = record(row["captures"])
    probe = record(json.loads(capture_path.read_bytes()))
    if damage == "unlisted":
        del captures[capture_path.name]
    elif damage == "missing":
        capture_path.unlink()
    elif damage == "corrupt":
        capture_path.write_bytes(b"changed after publication")
    else:
        changes: dict[str, dict[tuple[str, ...], object]] = {
            "wrong-case": {("case",): "nes-fceumm"},
            "lossy-environment": {
                ("native_device_consumption", "environment"): MISSING_OBSERVATION,
            },
            "invalid-environment": {
                (
                    "native_device_consumption",
                    "environment",
                    "suite_mapping_consumed",
                ): False,
            },
            "stale-identity": {("profile", "template"): "/different-template.cfg"},
        }
        alter_observations(probe, changes.get(damage, {}))
        if damage == "summary-mismatch":
            alter_observations(
                row,
                {("report", "negative_control"): "withheld-chord"},
            )
        elif damage == "stale-identity":
            row["report"] = sanitize(probe)
        data = b"{incomplete" if damage == "malformed" else json.dumps(probe).encode()
        capture_path.write_bytes(data)
        captures[capture_path.name] = capture_path.name
    row["captures"] = captures


def test_expanded_changed_current_input_never_opens_emulator_lease(
    tmp_path: Path,
) -> None:
    """A stale mounted input fails before assertion input but still owns cleanup."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(),
        native_config=dataclasses.replace(matrix_config(), selectors=("nes/fceumm",)),
    )
    assert report["status"] == "passed"
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld(changed_qualified_input=True)
    target = Coordinator(
        matrix_config(("frontend/full", "transport/lifecycle", "nes/fceumm")),
        FixtureTransport(world),
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        qualified = target.load_qualification(
            first.artifacts.path / "nes-fceumm-qualification.json"
        )
        target.config = dataclasses.replace(
            target.config, qualified_inputs={"nes-fceumm": qualified}
        )
        result = target.run()
    finally:
        artifacts.close()
    assert result["status"] == "failed"
    assert (
        world.allocations == world.removals == ["frontend", "receivers", "nes-fceumm"]
    )
    assert world.effects.count("input") == 2
    assert world.effects.count("qualified-input-check") == 1
    assert record(sequence(result["cases"])[-1])["status"] == "failed"


def test_full_regression_failed_eligible_case_is_not_an_absence_skip(
    tmp_path: Path,
) -> None:
    """Wrong pinned processes veto the gate even when later rows clean up safely."""
    world = MatrixWorld(absent=True, fail_case="nes-fceumm")
    _, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    nes = next(
        record(row)
        for row in sequence(report["cases"])
        if record(row)["case_id"] == "nes/fceumm"
    )
    assert nes["status"] == "failed"
    assert record(nes["report"])["status"] == "passed"
    assert record(record(nes["report"])["transition"])["emulator"] == {
        "pid": -1,
        "start": 3100,
    }
    assert record(nes["cleanup"])["status"] == "passed"
    assert len(world.allocations) == len(world.removals) == 10
    assert record(report["backend_counts"])["failed"] == 2
    assert record(report["backend_counts"])["not-run"] == 1
    assert record(report["backend_counts"])["skipped-no-media"] == 5
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"


def test_seven_exit_proofs_do_not_qualify_the_required_nine_variants(
    tmp_path: Path,
) -> None:
    """Seven reusable exits cannot supply missing MrBoom or Canary observations."""
    world = MatrixWorld()
    coordinator, report = execute(tmp_path, world, native_config=matrix_config())
    assert report["status"] == "failed"
    assert report["full_regression_gate"] is False
    assert record(report["counts"])["passed"] == 9
    assert record(report["counts"])["failed"] == 1
    assert record(report["counts"])["not-run"] == 1
    assert record(report["backend_counts"])["passed"] == 6
    assert len(sequence(report["emulator_exit_cases"])) == 7
    for case in (
        case for case in LEGACY_CASES if case.system not in ("mrboom", "xbox360")
    ):
        path = coordinator.artifacts.path / (case.identifier + "-qualification.json")
        assert not path.exists()
    assert world.allocations == world.removals


def test_expanded_executes_only_current_qualified_replay_and_retains_gaps(
    tmp_path: Path,
) -> None:
    """An exact NES proof never authorizes RPCS3 or any other current definition."""
    first, report = execute(
        tmp_path / "first",
        MatrixWorld(),
        native_config=dataclasses.replace(matrix_config(), selectors=("nes/fceumm",)),
    )
    assert report["status"] == "passed"
    artifacts = Artifacts(tmp_path / "next", "2" * 32)
    world = MatrixWorld()
    target = Coordinator(
        matrix_config(("frontend/full", "transport/lifecycle", "nes/fceumm")),
        FixtureTransport(world),
        world.clock,
        artifacts,
        "2" * 32,
    )
    try:
        qualified = target.load_qualification(
            first.artifacts.path / "nes-fceumm-qualification.json"
        )
        target.config = dataclasses.replace(
            target.config, qualified_inputs={"nes-fceumm": qualified}
        )
        result = target.run()
    finally:
        artifacts.close()
    assert result["status"] == "visual review pending"
    assert result["full_regression_gate"] is False
    assert (
        world.allocations == world.removals == ["frontend", "receivers", "nes-fceumm"]
    )
    assert world.effects.count("qualified-input-check") == 1
    assert record(result["counts"])["passed"] == 3


def test_matrix_inventory_missing_backend_refuses_before_allocation() -> None:
    """A full matrix cannot silently degrade into the existing RetroArch-only gate."""
    complete = matrix_config()
    for case in LEGACY_CASES:
        inventory = dict(complete.inventory)
        del inventory[case.inventory_paths()[-1]]
        with pytest.raises(NativeError, match="inventory is incomplete"):
            dataclasses.replace(complete, inventory=inventory)


def test_regression_mixed_pass_and_actual_absence_counts_remain_separate() -> None:
    """Five executed backend passes do not turn absent Mega Drive into an exit."""
    rows = passing_matrix_rows()
    absent = next(row for row in rows if row["name"] == "megadrive-genesisplusgx")
    absent.update(
        status="skipped-no-media", reason="Skipped: no compatible mounted media"
    )
    result = native_matrix.aggregate_regression(
        rows,
        [{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
    )
    assert result["status"] == "failed"
    assert result["full_regression_gate"] is False
    assert record(result["backend_counts"])["passed"] == 7
    assert record(result["backend_counts"])["skipped-no-media"] == 1
    assert len(sequence(result["emulator_exit_cases"])) == 8
    assert "megadrive-genesisplusgx" not in sequence(result["emulator_exit_cases"])


@pytest.mark.parametrize("selector", ["nes/fceumm", "all"])
def test_emulator_cleanup_failure_cannot_publish_qualification(
    tmp_path: Path, selector: str
) -> None:
    """Validated emulator behavior is not reusable proof before owned cleanup passes."""
    world = MatrixWorld(cleanup_failure_case="nes-fceumm")
    coordinator, report = execute(
        tmp_path, world, native_config=matrix_config((selector,))
    )
    row = next(
        record(value)
        for value in sequence(report["cases"])
        if record(value)["case_id"] == "nes/fceumm"
    )
    assert row["status"] == "failed"
    assert row["behavior"] == "passed"
    assert record(row["cleanup"])["status"] == "incomplete"
    assert report["status"] == "failed"
    assert not (coordinator.artifacts.path / "nes-fceumm-qualification.json").exists()
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    if selector == "all":
        unallocated = [
            record(row)
            for row in sequence(report["cases"])
            if record(row).get("legacy_name") not in world.allocations
            and record(row)["status"] != "inapplicable"
        ]
        assert unallocated
        assert all(row["status"] == "not-run" for row in unallocated)


@pytest.mark.parametrize("collision", ["report.json", "nes-fceumm-qualification.json"])
def test_failed_qualification_publication_cannot_be_reused(
    tmp_path: Path, collision: str
) -> None:
    """Publication collisions fail coverage and cannot authorize expanded input."""
    run_id = "5" * 32
    artifacts = Artifacts(tmp_path, run_id)
    original = b'{"status":"failed"}\n'
    artifacts.put(collision, original)
    world = MatrixWorld()
    coordinator = Coordinator(
        matrix_config(("nes/fceumm",)),
        FixtureTransport(world),
        world.clock,
        artifacts,
        run_id,
    )
    try:
        report = coordinator.run()
        assert report["status"] == "failed"
        assert report["evidence_complete"] is False
        assert report["publication_error"]
        assert (artifacts.path / collision).read_bytes() == original
        with pytest.raises((NativeError, OSError, ValueError)):
            coordinator.load_qualification(
                artifacts.path / "nes-fceumm-qualification.json"
            )
    finally:
        artifacts.close()
    assert world.allocations == world.removals


def test_failed_full_run_does_not_qualify_an_earlier_passing_emulator(
    tmp_path: Path,
) -> None:
    """A valid NES result stays diagnostic when another eligible row fails the run."""
    coordinator, report = execute(
        tmp_path, MatrixWorld(fail_case="snes-snes9x"), native_config=matrix_config()
    )
    rows = [record(row) for row in sequence(report["cases"])]
    assert report["status"] == "failed"
    assert (
        next(row for row in rows if row["case_id"] == "nes/fceumm")["status"]
        == "passed"
    )
    assert (
        next(row for row in rows if row["case_id"] == "snes/snes9x")["status"]
        == "failed"
    )
    assert "nes-fceumm" in sequence(report["emulator_exit_cases"])
    assert not (coordinator.artifacts.path / "nes-fceumm-qualification.json").exists()


@pytest.mark.parametrize("target", ["report.json", "nes-fceumm-qualification.json"])
def test_report_sync_failure_leaves_no_reusable_passing_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    """A complete buffered JSON write is not a committed qualification report."""
    sync = os.fsync

    def fail_report_sync(descriptor: int) -> None:
        path = Path("/proc/self/fd", str(descriptor)).readlink()
        if path.name == target or path.name.startswith("." + target + "-"):
            msg = "Injected report durability failure"
            raise OSError(msg)
        sync(descriptor)

    monkeypatch.setattr(os, "fsync", fail_report_sync)
    coordinator, report = execute(
        tmp_path, MatrixWorld(), native_config=matrix_config(("nes/fceumm",))
    )
    assert report["status"] == "failed"
    assert report["publication_error"]
    assert not (coordinator.artifacts.path / "report.json").exists()
    proof = coordinator.artifacts.path / "nes-fceumm-qualification.json"
    assert proof.is_file() is (target == "report.json")
    with pytest.raises(NativeError):
        coordinator.load_qualification(proof)
    assert not any(
        path.name.startswith(".") for path in coordinator.artifacts.path.iterdir()
    )


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "empty-action-only",
        "empty-inactive-no-output",
        "linked",
        "inheritable",
        "capability-growth",
        "wrong-alias",
        "wrong-parent",
        "wrong-start",
        "unknown-key",
        "bounding-capability",
        "unknown-root-creator",
        "unknown-app-creator",
        "inactive-creator",
        "stopped-creator",
        "raw-authority",
        "child-exit",
        "wrong-command",
        "state-owner",
        "state-mode",
        "constructing",
        "unknown-other-root-creator",
        "creator-growth-during-inspection",
        "extra-link",
        "route-missing",
        "route-generation",
        "route-final-identity",
        "final-capability-loss",
        "stock-missing-source",
        "stock-active-diff",
        "stock-wrong-daemon",
    ],
)
def test_shortcut_role_uses_independent_process_alias_and_kernel_observations(  # noqa: C901, PLR0912, PLR0915 - one independent baseline checks every closed-set mutation without weakening assertions.
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    """Real child lifetime/deleted FD, modeled kernel boundary, never UInput proof."""
    runtime_files.native(monkeypatch)
    original_descriptors = {path.name for path in Path("/proc/self/fd").iterdir()}
    state = runtime_files.shortcut(monkeypatch, damage)
    runtime = runtime_files.root / "run/gow-full-x86-native"
    publication = runtime / "shortcut-state.json"
    original_status = (
        runtime_files.root / "run/gow-full-x86-input-transport.json"
    ).read_bytes()
    if damage == "wrong-alias":
        state["grant_identity"] = [1, 999999, os.makedev(10, 223)]
    elif damage in ("wrong-parent", "wrong-start"):
        child_identity = record(state["child"])
        child_identity["parent" if damage == "wrong-parent" else "start"] = 999
        state["child"] = child_identity
    elif damage == "unknown-key":
        state["app_provided_creator"] = True
    elif damage == "constructing":
        state = {
            "schema": 1,
            "generation": 1,
            "phase": "constructing",
            "uid": 1000,
            "gid": 1000,
        }
    elif damage in ("state-owner", "state-mode"):
        values = list(runtime_files.devices[publication])
        if damage == "state-owner":
            values[4] = 1000
        else:
            values[0] = stat.S_IFREG | 0o666
        runtime_files.devices[publication] = os.stat_result(values)
    elif damage == "bounding-capability":
        status = runtime_files.root / "proc/42/status"
        status.write_text(
            status.read_text(encoding="utf-8").replace(
                "CapBnd:\t0000000000000000", "CapBnd:\t0000000000000001"
            ),
            encoding="utf-8",
        )
    elif damage in ("unknown-root-creator", "unknown-app-creator"):
        pid = 1 if damage == "unknown-root-creator" else 24
        extra = runtime_files.root / f"proc/{pid}/fd/77"
        extra.touch()
        runtime_files.devices[extra] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    elif damage == "unknown-other-root-creator":
        runtime_files.process(
            70,
            1,
            [],
            "/usr/bin/unrelated",
            fields={"Uid": "0\t0\t0\t0", "Gid": "0\t0\t0\t0"},
        )
        extra = runtime_files.root / "proc/70/fd/77"
        extra.parent.mkdir()
        extra.touch()
        runtime_files.devices[extra] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    elif damage in ("inactive-creator", "stopped-creator"):
        state = {
            "schema": 1,
            "generation": 1,
            "uid": 1000,
            "gid": 1000,
            "phase": damage.removesuffix("-creator"),
        }
    elif damage == "raw-authority":
        node = runtime_files.root / "dev/uinput"
        info = runtime_files.devices[node]
        values = list(info)
        values[0] = info.st_mode | 0o006
        runtime_files.devices[node] = os.stat_result(values, {"st_rdev": info.st_rdev})
    elif damage == "child-exit":
        child = runtime_files.children[42]
        child.terminate()
        child.wait(timeout=5)
    elif damage == "wrong-command":
        (runtime_files.root / "proc/42/cmdline").write_bytes(b"python3\0untrusted.py\0")
    publication.write_text(json.dumps(state), encoding="utf-8")
    if damage in ("none", "empty-action-only", "empty-inactive-no-output"):
        observed = runtime_files.inspect({"shortcut_input": {"creator": 99999}})
        assert record(observed["shortcut_input"]) == state
        assert [
            record(item)["pid"] for item in sequence(observed["uinput_actors"])
        ] == [22]
        assert record(observed["native_input"]) == runtime_files.status
    elif damage == "route-missing":
        with pytest.raises(FileNotFoundError):
            runtime_files.inspect({"shortcut_input": {"creator": 99999}})
    else:
        with pytest.raises((DiagnosticError, ProcessLookupError)):
            runtime_files.inspect({"shortcut_input": {"creator": 99999}})
    assert (
        runtime_files.root / "run/gow-full-x86-input-transport.json"
    ).read_bytes() == original_status
    runtime_files.close()
    assert {
        path.name for path in Path("/proc/self/fd").iterdir()
    } == original_descriptors


def test_shortcut_transition_lock_precedes_the_complete_inspection_snapshot(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A constructor transition cannot expose a partial role as a ready snapshot."""
    runtime_files.native(monkeypatch)
    runtime_files.shortcut(monkeypatch, "none")
    monkeypatch.setattr(diagnostics, "_KEYBOARD_LOCK_TIMEOUT", 0.0)
    with (
        diagnostics.stock_shortcut_inspection(),
        pytest.raises(DiagnosticError, match="shortcut creator observation refused"),
    ):
        runtime_files.inspect()
    assert record(runtime_files.inspect()["shortcut_input"])["phase"] == "running"


def test_shortcut_schema_failure_has_a_bounded_nonprivate_reader_error(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A root publication error never copies arbitrary state into the envelope."""
    runtime_files.native(monkeypatch)
    state = runtime_files.shortcut(monkeypatch, "none")
    state["private-invalid-key"] = "private-untrusted-state-value"
    publication = runtime_files.root / "run/gow-full-x86-native/shortcut-state.json"
    publication.write_text(json.dumps(state), encoding="utf-8")
    result = native_checks.inspection(
        {
            "uid": 1000,
            "gid": 1000,
            "inventory": runtime_files.inventory,
            "native_init": runtime_files.init_identity,
        }
    )
    assert result == {
        "ok": False,
        "inspection_failure": {"code": "native-shortcut-creator"},
    }


def transport_integer(value: object) -> int:
    """Reject accidental noninteger fixture construction rather than coercing it."""
    assert type(value) is int
    return value


def transport_pin(pid: int, start: int, *, parent: int = 1) -> dict[str, object]:
    """Model literal proc identities at the external observation boundary."""
    return {
        "pid": pid,
        "start": start,
        "parent": parent,
        "pid_namespace_device": 17,
        "pid_namespace_inode": 18,
        "executable_device": 19,
        "executable_inode": pid + 100,
    }


def transport_removal_fixture(
    begin: int,
    target: dict[str, object],
    admission: list[dict[str, object]],
) -> dict[str, object]:
    """Supply independent before/after kernel facts, not a production response."""
    creator = record(target["creator"])
    paths = {
        "node": text(target["event"]),
        "sysfs": "/sys/devices/virtual/input/" + text(target["sysname"]),
        "metadata": (
            f"/run/udev/data/c{os.major(transport_integer(target['devt']))}:"
            f"{os.minor(transport_integer(target['devt']))}"
        ),
        "publication": text(target["publication"]),
    }
    return {
        "creator": creator,
        "signal": 9,
        "returncode": -9,
        "creator_descriptors_before": [
            {
                "pid": 1,
                "start": 100,
                "fd": 100,
                "identity": [7, 8, 2783],
                "sysname": target["sysname"],
            },
            {
                "pid": creator["pid"],
                "start": creator["start"],
                "fd": 15,
                "identity": [7, 8, 2783],
                "sysname": target["sysname"],
            },
        ],
        "creator_descriptors_after": [],
        "creator_duplicates_closed": [100],
        "enodev": True,
        "reader_result": {"descriptor": 90, "errno": 19, "name": "ENODEV"},
        "disappeared_monotonic_ns": begin + 1_000_000,
        "disappearance_seconds": 0.001,
        "kernel_before": {
            name: {
                "path": path,
                "identity": [
                    *sequence(target["node_identity"]),
                    stat.S_IFCHR,
                    0,
                    0,
                ]
                if name == "node"
                else [1, 100 + index, 0, stat.S_IFREG, 0, 0],
            }
            for index, (name, path) in enumerate(paths.items())
        },
        "kernel_after": {
            name: {"path": path, "identity": None} for name, path in paths.items()
        },
        "input_fds_before": admission,
        "input_fds_after": [] if target["sysname"] == "input103" else admission,
        "log_lines": ["removed batocera hotkeys event77 from libinput"],
    }


def transport_root_fixture(
    binding: dict[str, object],
    source: dict[str, object],
) -> dict[str, object]:
    """Describe the original literal eight observations independently of reducers."""
    final = {
        "source": source,
        "creator": transport_pin(23, 2300),
        "creator_fd": 15,
        "node_identity": [1, 77, os.makedev(13, 77)],
        "devt": os.makedev(13, 77),
        "metadata_identity": [1, 700],
    }
    compositor = transport_pin(24, 2400)
    admission: list[dict[str, object]] = [
        {"fd": 7, "node_identity": final["node_identity"]}
    ]
    shortcut = {
        "schema": 1,
        "generation": 1,
        "phase": "running",
        "uid": 1000,
        "gid": 1000,
        "child": transport_pin(30, 3000),
        "creator": 18,
        "sysname": "input104",
        "event": "/dev/input/event78",
        "events": {"1": [139, 174, 148], "2": [0, 1]},
        "devt": os.makedev(13, 78),
        "node_identity": [1, 78, os.makedev(13, 78)],
    }
    prepared = {
        "phase": "prepared",
        "binding": binding,
        "final": final,
        "admission": admission,
        "compositor": compositor,
        "context": ["ES", {"menu": [57]}],
        "context_file": None,
        "shortcut": shortcut,
    }
    observations = [
        ("normal-native-initial", [1, 0], [1, 0], [], [], False, False),
        ("normal-x11-active", [1, 0], [1, 0], [], [], False, False),
        ("normal-native-return", [1, 0], [1, 0], [], [], False, False),
        ("hold-source", [1], [1], [139], [57], False, False),
        ("remove-source", [], [0], [], [], True, False),
        ("hold-final", [], [1], [], [57], True, False),
        ("remove-final", [], [], [], [], True, True),
        ("complete", [], [], [], [], True, True),
    ]
    rows: list[dict[str, object]] = []
    for index, (
        name,
        menu,
        space,
        held_menu,
        held_space,
        sem_removed,
        final_removed,
    ) in enumerate(observations):
        begin = (20, 40, 50, 52, 54, 56, 58, 62)[index] * 1_000_000_000
        row: dict[str, object] = {
            "name": name,
            "status": "passed",
            "begin_monotonic_ns": begin,
            "end_monotonic_ns": begin + 10_000_000,
            "final": final,
            "compositor": compositor,
            "admission": admission,
            "events": {
                "shortcut": [[1, 139, value] for value in menu],
                "final": [[1, 57, value] for value in space],
            },
            "pending_events": {"shortcut": [], "final": []},
            "active_keys": {"shortcut": held_menu, "final": held_space},
            "device_removed": {"shortcut": sem_removed, "final": final_removed},
        }
        if name in ("remove-source", "remove-final"):
            target: dict[str, object] = (
                {
                    "creator": shortcut["child"],
                    "sysname": "input104",
                    "event": "/dev/input/event78",
                    "devt": shortcut["devt"],
                    "node_identity": shortcut["node_identity"],
                    "publication": "/run/gow-full-x86-native/shortcut-ordinary.json",
                }
                if name == "remove-source"
                else {
                    "creator": final["creator"],
                    "sysname": "input103",
                    "event": source["node"],
                    "devt": final["devt"],
                    "node_identity": final["node_identity"],
                    "publication": "/run/udev/data/c13:77",
                }
            )
            removal = transport_removal_fixture(begin, target, admission)
            if name == "remove-final":
                removal["observation_completed_monotonic_ns"] = begin + 2_000_000
            row["removal"] = removal
        rows.append(row)
    return {
        "schema": 1,
        "status": "passed",
        "binding": binding,
        "peer": transport_pin(22, 2200, parent=24),
        "preparation": prepared,
        "cases": rows,
    }


def transport_consumer_snapshot(
    role: str,
    index: int,
    root: dict[str, object],
    start: int,
) -> dict[str, object]:
    """Keep focused events and independently modeled held/focus observations apart."""
    focused = role == ("x11" if index == 1 else "wayland")
    actions = (
        (
            ["press", "release"]
            if index < 3
            else ["press"]
            if index in (3, 5)
            else ["release"]
            if index in (4, 6)
            else []
        )
        if focused
        else []
    )
    pid, began, window = (40, 4000, 701) if role == "wayland" else (41, 4100, 702)
    root_begin = transport_integer(root["begin_monotonic_ns"])
    sampled = (
        root_begin - 50
        if index == 7
        else transport_integer(root["end_monotonic_ns"]) + 10_000_000
    )
    identity = transport_pin(pid, began, parent=22)
    return {
        "schema": 1,
        "status": "ready",
        "pid": pid,
        "start": began,
        "backend_actual": role,
        "window_id": window,
        "focused": focused,
        "space_held": focused and index in (3, 5),
        "sampled_ns": sampled,
        "credentials": {"uid": [1000] * 3, "gid": [1000] * 3, "groups": [1000]},
        "process": {
            "pid": pid,
            "start": began,
            "parent": 22,
            "ancestor": 22,
            "uid": 1000,
            "gid": 1000,
            "groups": [1000],
            "capability_free": True,
            "no_new_privileges": True,
        },
        "identity": identity,
        "producer": {"width": 1280, "height": 720, "refresh": 60},
        "window_dimensions": [1280, 720],
        "drawable_dimensions": [1280, 720],
        "color_rgba": [26, 179, 51, 255] if role == "wayland" else [179, 26, 153, 255],
        "readback_rgba": [29, 176, 51, 0] if role == "wayland" else [182, 23, 153, 0],
        "readback_gl_error": 0,
        "frames_submitted": (index + 1) * 10,
        "gl": {
            "vendor": "fixture GPU vendor",
            "renderer": "fixture hardware renderer",
            "version": "4.6 fixture",
        },
        "gpu": {
            "render": "/dev/dri/renderD128",
            "devt": os.makedev(226, 128),
            "opened": [os.makedev(226, 128)],
        },
        "events": [
            {
                "kind": "key",
                "key": "SPACE",
                "window_id": window,
                "action": action,
                "repeat": False,
                "focused": True,
                "index": start + offset,
                "monotonic_ns": root_begin + 1_000_000 + offset,
            }
            for offset, action in enumerate(actions)
        ],
        "sequence_start": start,
        "sequence_end": start + len(actions),
    }


def transport_focus_fixture(
    index: int,
    root: dict[str, object],
    snapshots: dict[str, object],
) -> list[dict[str, object]]:
    """Exercise the exact original ten/three/five-second limits, not a looser flag."""
    shapes = (
        [("wayland", True, 10_000_000_000)]
        if index == 0
        else [("x11", True, 10_000_000_000), ("wayland", False, 3_000_000_000)]
        if index == 1
        else [("wayland", True, 5_000_000_000)]
        if index == 2
        else []
    )
    stages: list[dict[str, object]] = []
    for offset, (role, focused, budget) in enumerate(shapes):
        end = transport_integer(root["begin_monotonic_ns"]) - (
            4_000_000_000 if index == 1 and offset == 0 else 220
        )
        snapshot = copy.deepcopy(record(snapshots[role]))
        snapshot.update(
            focused=focused,
            space_held=False,
            events=[],
            sequence_end=snapshot["sequence_start"],
            sampled_ns=end - 40,
        )
        stages.append(
            {
                "backend": role,
                "focused": focused,
                "status": "passed",
                "before_ns": end - budget,
                "after_ns": end,
                "snapshot": snapshot,
            }
        )
    return stages


def transport_consumers_fixture(root: dict[str, object]) -> dict[str, object]:
    """Model complete native/X11/native focus returns and zero child reaping."""
    rows: list[dict[str, object]] = []
    sequences = {"wayland": 0, "x11": 0}
    for index, value in enumerate(sequence(root["cases"])):
        phase = record(value)
        snapshots: dict[str, object] = {}
        for role in ("wayland", "x11") if index == 1 else ("wayland",):
            snapshot = transport_consumer_snapshot(role, index, phase, sequences[role])
            snapshots[role] = snapshot
            sequences[role] = transport_integer(snapshot["sequence_end"])
        rows.append(
            {
                "name": phase["name"],
                "status": "passed",
                "root_phase": copy.deepcopy(phase),
                "consumers": snapshots,
                "focus": transport_focus_fixture(index, phase, snapshots),
                "phase_boundary": {
                    "before_ns": transport_integer(phase["begin_monotonic_ns"]) - 100,
                    "after_ns": transport_integer(phase["end_monotonic_ns"])
                    + 20_000_000,
                },
            }
        )
    x11_return = transport_integer(record(rows[2]["root_phase"])["begin_monotonic_ns"])
    completion = transport_integer(record(rows[7]["root_phase"])["begin_monotonic_ns"])
    return {
        "schema": 1,
        "status": "passed",
        "binding": root["binding"],
        "prepare": copy.deepcopy(root["preparation"]),
        "receiver": {
            "pid": 22,
            "start": 2200,
            "parent": 24,
            "ancestor": 24,
            "uid": 1000,
            "gid": 1000,
            "groups": [1000],
            "capability_free": True,
            "no_new_privileges": True,
        },
        "cases": rows,
        "not_run_cases": [],
        "errors": [],
        "cleanup": {"status": "passed"},
        "exits": {
            "x11": {
                "pid": 41,
                "start": 4100,
                "returncode": 0,
                "forced_kill": False,
                "begin_ns": x11_return - 6_001_000_000,
                "end_ns": x11_return - 6_000_000_000,
            },
            "wayland": {
                "pid": 40,
                "start": 4000,
                "returncode": 0,
                "forced_kill": False,
                "begin_ns": completion - 40,
                "end_ns": completion - 30,
            },
        },
    }


def damage_transport_creator(
    rows: list[dict[str, object]],
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Model actual single-creator ownership independently of kernel removal."""
    removal = record(rows[4]["removal"])
    if fault != "unclosed-copy":
        removal["creator_descriptors_before"] = [
            item
            for item in sequence(removal["creator_descriptors_before"])
            if record(item)["pid"] != 1
        ]
    if fault == "missing-closure-observation":
        removal.pop("creator_duplicates_closed")
    else:
        removal["creator_duplicates_closed"] = []
    rows[4]["removal"] = removal
    app_rows[4]["root_phase"] = copy.deepcopy(rows[4])


def damage_transport_kernel_paths(removal: dict[str, object]) -> None:
    """Keep both kernel path observations consistently bound to a foreign node."""
    for key in ("kernel_before", "kernel_after"):
        paths = record(removal[key])
        paths["node"] = dict(record(paths["node"]), path="/dev/input/event999")
        removal[key] = paths


def damage_transport_completion(
    *,
    row: dict[str, object],
    app_row: dict[str, object],
    removal: dict[str, object],
    fault: str,
) -> None:
    """Mutate only completion timing while retaining independent root/app joins."""
    if fault == "missing-complete-proof":
        removal.pop("observation_completed_monotonic_ns")
    elif fault == "early-complete-proof":
        removal["observation_completed_monotonic_ns"] = (
            transport_integer(removal["disappeared_monotonic_ns"]) - 1
        )
    else:
        begin = transport_integer(row["begin_monotonic_ns"])
        end = begin + 3_000_000_000
        removal["observation_completed_monotonic_ns"] = (
            begin + 2_000_000_000 + (1 if fault == "late-complete-proof" else 0)
        )
        row["end_monotonic_ns"] = end
        app_row["phase_boundary"] = dict(
            record(app_row["phase_boundary"]), after_ns=end + 20_000_000
        )
        states = record(app_row["consumers"])
        states["wayland"] = dict(record(states["wayland"]), sampled_ns=end + 10_000_000)
        app_row["consumers"] = states


def damage_transport_kernel(
    rows: list[dict[str, object]],
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Keep destructive kernel faults independent from application snapshots."""
    if fault in ("single-creator", "missing-closure-observation", "unclosed-copy"):
        damage_transport_creator(rows=rows, app_rows=app_rows, fault=fault)
        return
    if fault not in (
        "extra-final-fd",
        "retained-creator",
        "retained-node",
        "missing-enodev",
        "late-removal",
        "kernel-path",
        "missing-complete-proof",
        "early-complete-proof",
        "late-complete-proof",
        "exact-complete-bound",
    ):
        return
    index = 4 if fault == "missing-enodev" else 6
    removal = record(rows[index]["removal"])
    if fault == "extra-final-fd":
        removal["input_fds_after"] = [
            {"fd": 99, "node_identity": [1, 99, os.makedev(13, 99)]},
        ]
    elif fault == "retained-creator":
        removal["creator_descriptors_after"] = [{"pid": 1, "fd": 100}]
    elif fault == "retained-node":
        after = record(removal["kernel_after"])
        after["node"] = copy.deepcopy(record(removal["kernel_before"])["node"])
        removal["kernel_after"] = after
    elif fault == "missing-enodev":
        removal["reader_result"] = {"descriptor": 90, "errno": 11, "name": "EAGAIN"}
    elif fault == "late-removal":
        removal["disappeared_monotonic_ns"] = (
            transport_integer(rows[index]["begin_monotonic_ns"]) + 3_000_000_000
        )
    elif fault in (
        "missing-complete-proof",
        "early-complete-proof",
        "late-complete-proof",
        "exact-complete-bound",
    ):
        damage_transport_completion(
            row=rows[index], app_row=app_rows[index], removal=removal, fault=fault
        )
    else:
        damage_transport_kernel_paths(removal)
    rows[index]["removal"] = removal
    app_rows[index]["root_phase"] = copy.deepcopy(rows[index])


def damage_transport_render(
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Damage frame facts without replacing the actual public reducer."""
    faults: dict[str, dict[str, object]] = {
        "render-error": {"readback_gl_error": 1280},
        "frame-zero": {"frames_submitted": 0},
        "frame-bool": {"frames_submitted": True},
        "frame-history": {"frames_submitted": 15},
        "readback": {"readback_rgba": [30, 179, 51, 0]},
        "color": {"color_rgba": [179, 26, 153, 255]},
        "color-float": {"color_rgba": [26.0, 179, 51, 255]},
        "geometry": {"window_dimensions": [2, 1]},
        "drawable": {"drawable_dimensions": [2, 1]},
        "geometry-bool": {"window_dimensions": [True, 1]},
        "producer-bool": {"producer": {"width": True, "height": 720, "refresh": 60}},
        "software": {
            "gl": {
                "vendor": "fixture vendor",
                "renderer": "Google SwiftShader",
                "version": "4.6 fixture",
            }
        },
    }
    patch = faults.get(fault)
    if patch is None:
        return
    index = 1 if fault == "frame-history" else 0
    states = record(app_rows[index]["consumers"])
    state = record(states["wayland"])
    state.update(patch)
    states["wayland"] = state
    app_rows[index]["consumers"] = states


def damage_transport_consumer(
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Damage actual-snapshot fields while leaving independent root facts intact."""
    if fault not in (
        "repeat",
        "stuck",
        "leak",
        "bad-gpu",
        "bad-uid",
        "replay-sequence",
    ):
        return
    index = 1 if fault == "leak" else 0
    states = record(app_rows[index]["consumers"])
    state = record(states["wayland"])
    if fault == "stuck":
        state["space_held"] = True
    elif fault == "leak":
        state["focused"] = True
    elif fault == "bad-gpu":
        state["gpu"] = dict(record(state["gpu"]), opened=[])
    elif fault == "bad-uid":
        state["credentials"] = dict(record(state["credentials"]), uid=[0, 0, 0])
    elif fault == "replay-sequence":
        state["sequence_start"], state["sequence_end"] = 1, 3
        state["events"] = [
            dict(record(event), index=offset + 1)
            for offset, event in enumerate(sequence(state["events"]))
        ]
    else:
        events = [record(value) for value in sequence(state["events"])]
        events[0]["repeat"] = True
        state["events"] = events
    states["wayland"] = state
    app_rows[index]["consumers"] = states


def damage_transport_focus(
    app_rows: list[dict[str, object]],
    fault: str,
) -> None:
    """Keep raw focus timing, process and event faults independent from root proof."""
    locations = {
        "late-focus-acquire": (0, 0),
        "late-focus-loss": (1, 1),
        "late-focus-return": (2, 0),
    }
    if fault in locations:
        phase, offset = locations[fault]
        stages = sequence(app_rows[phase]["focus"])
        stage = record(stages[offset])
        stage["before_ns"] = transport_integer(stage["before_ns"]) - 1
        stages[offset] = stage
        app_rows[phase]["focus"] = stages
        return
    if fault == "missing-focus":
        app_rows[1]["focus"] = sequence(app_rows[1]["focus"])[:1]
        return
    if fault == "reordered-focus":
        app_rows[1]["focus"] = list(reversed(sequence(app_rows[1]["focus"])))
        return
    if fault not in (
        "stale-focus",
        "wrong-focus",
        "wrong-focus-window",
        "focus-repeat",
        "unready-focus",
        "wrong-focus-schema",
    ):
        return
    stages = sequence(app_rows[0]["focus"])
    stage = record(stages[0])
    snapshot = record(stage["snapshot"])
    if fault == "stale-focus":
        snapshot["sampled_ns"] = transport_integer(stage["before_ns"]) - 1
    elif fault == "wrong-focus":
        snapshot["focused"] = False
    elif fault == "wrong-focus-window":
        snapshot["window_id"] = 999
    elif fault == "unready-focus":
        snapshot["status"] = "failed"
    elif fault == "wrong-focus-schema":
        snapshot["schema"] = True
    else:
        initial = record(record(app_rows[0]["consumers"])["wayland"])
        snapshot["events"] = [dict(record(sequence(initial["events"])[0]), repeat=True)]
    stage["snapshot"] = snapshot
    stages[0] = stage
    app_rows[0]["focus"] = stages


def damage_transport_evidence(
    root: dict[str, object],
    consumer: dict[str, object],
    fault: str,
) -> None:
    """Damage independent external facts, not production validators or methods."""
    rows = [record(value) for value in sequence(root["cases"])]
    app_rows = [record(value) for value in sequence(consumer["cases"])]
    damage_transport_kernel(rows, app_rows, fault)
    damage_transport_consumer(app_rows, fault)
    damage_transport_focus(app_rows, fault)
    damage_transport_render(app_rows, fault)
    if fault == "missing-phase":
        rows.pop()
    elif fault == "phase-order":
        rows[1], rows[2] = rows[2], rows[1]
    elif fault == "stale-build-id":
        root["binding"] = dict(
            record(root["binding"]),
            build_id="f" * 32,
        )
    elif fault == "wrong-peer":
        root["peer"] = dict(record(root["peer"]), start=9999)
    elif fault == "incomplete-peer":
        root["peer"] = {
            key: value for key, value in record(root["peer"]).items() if key != "start"
        }
        consumer["receiver"] = {
            key: value
            for key, value in record(consumer["receiver"]).items()
            if key != "start"
        }
    elif fault == "initial-fds":
        prepared = record(root["preparation"])
        admission = sequence(prepared["admission"])
        admission.append({"fd": 88, "node_identity": [1, 88, os.makedev(13, 88)]})
        prepared["admission"] = admission
        root["preparation"] = prepared
        consumer["prepare"] = copy.deepcopy(prepared)
        for index, row in enumerate(rows):
            row["admission"] = admission
            app_rows[index]["root_phase"] = copy.deepcopy(row)
    elif fault == "early-reap":
        exits = record(consumer["exits"])
        exits["wayland"] = dict(record(exits["wayland"]), returncode=-15)
        consumer["exits"] = exits
    elif fault == "timestamp":
        begin = transport_integer(rows[0]["begin_monotonic_ns"])
        app_rows[0]["phase_boundary"] = {
            "before_ns": begin + 100_000_000,
            "after_ns": begin + 200_000_000,
        }
    root["cases"] = rows
    consumer["cases"] = app_rows


class NativeTransportWorld(NativeReceiversWithoutDiagnosticsWorld):
    """Model root/kernel and app/SDL planes independently for public reduction."""

    def __init__(self, fault: str) -> None:
        """Choose one external evidence fault without modifying source behavior."""
        super().__init__()
        self.fault = fault
        self.native_input["final_source_start"] = 2300
        self.native_input["input_fds"] = [7]

    @override
    def _start(self, value: dict[str, object]) -> dict[str, object]:
        result = super()._start(value)
        if value["action"] == "allocate":
            result["pin"] = dict(record(result["pin"]), control=[1, 3, 16384, 0, 0])
        return result

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        result = super().request(value, timeout)
        if value["action"] == "seed_transport":
            self.transport_binding["init"] = {
                "start_time_ticks": 100,
                "pid_namespace_device": 17,
                "pid_namespace_inode": 18,
                "executable_device": 19,
                "executable_inode": 20,
            }
        return result

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        result = super().evidence(request)
        files = record(result["files"])
        if "transport-probe.json" not in files:
            return result
        root = transport_root_fixture(self.transport_binding, self.final_source)
        consumers = transport_consumers_fixture(root)
        damage_transport_evidence(root, consumers, self.fault)
        data = (
            b"not-json"
            if self.fault == "malformed-app"
            else json.dumps(consumers).encode()
        )
        probe = record(
            json.loads(base64.b64decode(text(files["transport-probe.json"])))
        )
        probe["native_transport"] = {
            "path": "native-transport-consumers.json",
            "bytes": len(data) + (1 if self.fault == "reference-bytes" else 0),
            "binding": self.transport_binding,
            "status": "passed",
        }
        files["transport-probe.json"] = base64.b64encode(
            json.dumps(probe).encode()
        ).decode()
        files["native-transport-consumers.json"] = base64.b64encode(data).decode()
        raw = (
            b"not-json" if self.fault == "malformed-root" else json.dumps(root).encode()
        )
        receipt = copy.deepcopy(root)
        if self.fault == "receipt-mismatch":
            receipt["binding"] = dict(self.transport_binding, build_id="f" * 32)
        result["transport_root"] = {
            "binding": self.transport_binding,
            "receipt": None if self.fault == "malformed-root" else receipt,
            "bytes_base64": base64.b64encode(raw).decode(),
            "observation": {
                "source": "root-owned-durable-control",
                "control": [1, 3, 16384, 0, 0],
                "current_compositor": "unobserved",
            },
        }
        result["files"] = files
        return result


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "single-creator",
        "missing-closure-observation",
        "unclosed-copy",
        "missing-phase",
        "phase-order",
        "stale-build-id",
        "wrong-peer",
        "extra-final-fd",
        "retained-creator",
        "retained-node",
        "missing-enodev",
        "late-removal",
        "repeat",
        "stuck",
        "leak",
        "bad-gpu",
        "bad-uid",
        "early-reap",
        "timestamp",
        "malformed-root",
        "receipt-mismatch",
        "incomplete-peer",
        "initial-fds",
        "kernel-path",
        "replay-sequence",
        "malformed-app",
        "reference-bytes",
        "late-focus-acquire",
        "late-focus-loss",
        "late-focus-return",
        "missing-focus",
        "reordered-focus",
        "stale-focus",
        "wrong-focus",
        "wrong-focus-window",
        "focus-repeat",
        "unready-focus",
        "wrong-focus-schema",
        "missing-complete-proof",
        "early-complete-proof",
        "late-complete-proof",
        "exact-complete-bound",
        "render-error",
        "frame-zero",
        "frame-bool",
        "frame-history",
        "readback",
        "color",
        "color-float",
        "geometry",
        "drawable",
        "geometry-bool",
        "producer-bool",
        "software",
    ],
)
def test_public_native_gate_reduces_independent_eight_kernel_and_consumer_observations(
    tmp_path: Path,
    fault: str,
) -> None:
    """Five captures never mask bad focus, hold, destruction, identity or raw proof."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    world = NativeTransportWorld(fault)
    _, report = execute(tmp_path, world, native_config=settings)
    expected_root = transport_root_fixture(world.transport_binding, world.final_source)
    expected_consumers = transport_consumers_fixture(expected_root)
    damage_transport_evidence(expected_root, expected_consumers, fault)
    passed = fault in ("none", "exact-complete-bound", "single-creator")
    assert report["status"] == ("visual review pending" if passed else "failed")
    assert report["cleanup_complete"] is True
    assert report["full_frontend_receiver_gate"] is passed
    rows = [record(value) for value in sequence(report["cases"])]
    receiver = rows[1]
    assert len(sequence(record(receiver["report"])["cases"])) == 5
    retained = record(receiver["captures"])
    roots = [
        name for name in retained if name.startswith("receivers-native-transport-root-")
    ]
    assert len(roots) == 1
    raw = (
        tmp_path
        / "output"
        / ("1" * 32)
        / str(receiver["artifact_directory"])
        / roots[0]
    ).read_bytes()
    assert retained[roots[0]] == roots[0]
    assert roots[0] == "receivers-native-transport-root-0-raw.json"
    assert raw == (
        b"not-json" if fault == "malformed-root" else json.dumps(expected_root).encode()
    )
    if fault in ("stale-build-id", "malformed-root", "receipt-mismatch"):
        assert record(receiver["native_transport"])["root"] is None
    if passed:
        assert [
            record(value)["status"]
            for value in sequence(report["native_transport_checks"])
        ] == ["passed"] * 8
        assert report["acceptance_complete"] is False
    elif fault == "malformed-root":
        assert raw == b"not-json"
    consumer_key = "receivers-native-transport-consumers-raw.json"
    consumer_raw = (
        tmp_path
        / "output"
        / ("1" * 32)
        / str(receiver["artifact_directory"])
        / consumer_key
    ).read_bytes()
    assert retained[consumer_key] == consumer_key
    assert consumer_raw == (
        b"not-json"
        if fault == "malformed-app"
        else json.dumps(expected_consumers).encode()
    )
    if fault == "malformed-app":
        assert consumer_raw == b"not-json"


def test_native_matrix_reduces_retained_eight_not_five_or_carried_pass_flags(
    tmp_path: Path,
) -> None:
    """Later matrix/visual review cannot bypass raw root and consumer joins."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    settings = dataclasses.replace(
        config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=selection,
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )
    _, report = execute(tmp_path, NativeTransportWorld("none"), native_config=settings)
    assert report["status"] == "visual review pending"
    for fault in (
        "none",
        "missing",
        "carried-pass",
        "raw-path",
        "consumer-raw",
        "consumer-path",
        "consumer-binding",
        "owner",
    ):
        rows = [record(value) for value in sequence(copy.deepcopy(report["cases"]))]
        receiver = rows[1]
        evidence = record(receiver["native_transport"])
        if fault == "missing":
            receiver["native_transport"] = None
        elif fault == "carried-pass":
            root = record(evidence["root"])
            receipt = record(root["receipt"])
            receipt["cases"] = []
            root["receipt"] = receipt
            evidence["root"] = root
            receiver["native_transport"] = evidence
        elif fault == "raw-path":
            receiver["captures"] = {}
        elif fault == "consumer-raw":
            captures = record(receiver["captures"])
            captures.pop("receivers-native-transport-consumers-raw.json")
            receiver["captures"] = captures
        elif fault in ("consumer-path", "consumer-binding"):
            probe = record(receiver["report"])
            reference = record(probe["native_transport"])
            if fault == "consumer-path":
                reference["path"] = "unrelated-consumers.json"
            else:
                reference["binding"] = {}
            probe["native_transport"] = reference
            receiver["report"] = probe
        elif fault == "owner":
            receiver["ownership"] = dict(
                record(receiver["ownership"]), container_id="f" * 64
            )
        reduced = native_matrix.aggregate_regression(
            rows,
            [record(value) for value in sequence(report["receiver_checks"])],
            evidence_complete=True,
            cleanup_complete=True,
            selection=selection,
        )
        diagnostic_error = "Eight independent native input diagnostics incomplete"
        assert (diagnostic_error in sequence(reduced["aggregation_errors"])) is (
            fault != "none"
        )


def fixture_record(value: object) -> dict[str, object]:
    """Keep external fixture mutation on the retained observation, not a copy."""
    assert isinstance(value, dict)
    assert all(isinstance(key, str) for key in value)
    return value


def fixture_rows(value: object) -> list[dict[str, object]]:
    """Borrow the retained rows so each fault reaches the public reducer."""
    assert isinstance(value, list)
    return [fixture_record(row) for row in value]


def legacy_consumer_observations(
    *,
    application: dict[str, object],
    producer: dict[str, object],
    rename: dict[str, str],
) -> None:
    """Convert retained consumers and focus snapshots to Worker-owned X11 facts."""
    dimensions = [producer["width"], producer["height"]]
    states = fixture_record(application["consumers"])
    application["consumers"] = {rename[role]: state for role, state in states.items()}
    observations = list(states.items())
    for stage in fixture_rows(application["focus"]):
        role = str(stage["backend"])
        stage["role"] = rename[role]
        stage["backend"] = "x11"
        observations.append((role, stage["snapshot"]))
    for role, value in observations:
        state = fixture_record(value)
        state.update(
            backend_actual="x11",
            role=rename[role],
            producer_source="gamescope-environment",
            display=":0",
        )
        state.update(
            producer=producer,
            window_dimensions=dimensions,
            drawable_dimensions=dimensions,
        )


def legacy_terminal_model(
    *,
    phase: dict[str, object],
    application: dict[str, object],
    removal: dict[str, object],
) -> None:
    """Model the terminal branch, never a surviving Worker acknowledgment."""
    removal.pop("input_fds_after", None)
    removal["lifecycle"] = "required-daemon-terminal-fault"
    phase.update(
        lifecycle="required-daemon-terminal-fault",
        status="terminal-fault",
        release_origin="consumer-observation-required",
    )
    application.update(status="terminal-fault", held_release="observed")
    began = transport_integer(record(application["phase_boundary"])["before_ns"])
    application["terminal_observation"] = {
        "before_ns": began,
        "deadline_ns": began + 2_000_000_000,
        "release_observed_ns": max(
            transport_integer(record(state)["sampled_ns"])
            for state in record(application["consumers"]).values()
        ),
        "parent_stopped_ns": transport_integer(
            record(application["phase_boundary"])["after_ns"]
        ),
    }


def legacy_required_hotkeys_fixture() -> dict[str, object]:
    """Model independent live HOST command/namespace joins, not log inference."""
    return {
        "source": "root-host-proc-inspection",
        "init": {
            "start_time_ticks": 100,
            "pid_namespace_device": 17,
            "pid_namespace_inode": 18,
            "executable_device": 19,
            "executable_inode": 20,
        },
        "creator": {**transport_pin(23, 2300, parent=8), "host_pid": 1023},
        "session": {
            **transport_pin(8, 800),
            "host_pid": 1008,
            "executable_inode": 123,
        },
        "creator_role": "runtime-hotkeys",
        "session_role": "runtime-session",
        "required_relation": "LegacySession-required-hotkeys",
    }


def legacy_transport_planes(
    *, binding: dict[str, object], source: dict[str, object], ancestor: int
) -> tuple[dict[str, object], dict[str, object]]:
    """Keep the actual session, receiver and creator ancestry on both planes."""
    root = transport_root_fixture(binding, source)
    final = fixture_record(fixture_record(root["preparation"])["final"])
    fixture_record(final["creator"])["parent"] = 8
    fixture_record(root["peer"])["parent"] = 8
    withdrawal = fixture_record(fixture_rows(root["cases"])[6]["removal"])
    withdrawal["creator"] = copy.deepcopy(final["creator"])
    app = transport_consumers_fixture(root)
    fixture_record(app["receiver"])["ancestor"] = ancestor
    fixture_record(app["receiver"])["parent"] = 8
    return root, app


def legacy_transport_receipts(
    *,
    binding: dict[str, object] | None = None,
    source: dict[str, object] | None = None,
    producer: dict[str, object] | None = None,
    ancestor: int = 24,
) -> tuple[dict[str, object], dict[str, object]]:
    """Retain the same kernel observations with truthful X11/Worker ownership."""
    binding = (
        binding
        if binding is not None
        else {
            "run_id": "legacy-reducer",
            "image": "stock43",
            "build_id": "b",
            "container_id": "owned",
            "home": "/owned",
            "control": [1, 3, 16384, 0, 0],
            "init": {
                "start_time_ticks": 100,
                "pid_namespace_device": 17,
                "pid_namespace_inode": 18,
                "executable_device": 19,
                "executable_inode": 20,
            },
        }
    )
    source = (
        source
        if source is not None
        else {
            "source_pid": 23,
            "node": "/dev/input/event77",
            "sysname": "input103",
            "name": "batocera hotkeys",
            "role": "final",
        }
    )
    producer = (
        producer if producer is not None else {"width": 1, "height": 1, "refresh": 120}
    )
    dimensions = [producer["width"], producer["height"]]
    root, app = legacy_transport_planes(
        binding=binding, source=source, ancestor=ancestor
    )
    worker = transport_pin(25, 2500)
    facts: dict[str, object] = {
        "release": "43.1",
        "backend": "x11",
        "observer_kind": "worker-xtest",
        "admission_observation": "prepare-retained",
        "worker": worker,
        "native_subfacts": {
            "wayland": "not-applicable",
            "labwc_admission": "not-applicable",
            "labwc_removal_log": "not-applicable",
        },
    }
    prepared = fixture_record(root["preparation"])
    prepared.pop("compositor")
    prepared.update(copy.deepcopy(facts))
    prepared["context"] = ["default", {"menu": [57]}]
    prepared["readers"] = {"shortcut": 90, "final": 91, "broker_final": 92}
    app["producer_observation"] = {
        "source": "gamescope-environment",
        "producer": producer,
        "display": ":0",
        "dimensions": dimensions,
    }
    root.update(copy.deepcopy(facts))
    root["removals"] = {
        "helper": {
            "returncode": -15,
            "root_reaped": True,
            "creator_absent": True,
            "broker_reader_closed": True,
            "creator": {"pid": 31, "start": 3100},
            "sysname": "input105",
            "devt": os.makedev(13, 79),
        }
    }
    root_rows = fixture_rows(root["cases"])
    app_rows = fixture_rows(app["cases"])
    rename = {"wayland": "foreground", "x11": "cover"}
    for index, (phase, application) in enumerate(zip(root_rows, app_rows, strict=True)):
        phase.pop("compositor")
        phase.update(copy.deepcopy(facts))
        if index in (4, 6):
            removal = fixture_record(phase["removal"])
            fixture_record(removal["reader_result"])["descriptor"] = (
                90 if index == 4 else 91
            )
            removal.pop("returncode")
            removal.pop("log_lines", None)
            removal.update(
                worker=worker,
                creator_absent=True,
                root_wait="not-child",
                root_reaped=False,
            )
            if index == 4:
                removal["app_wait_required"] = True
                removal["admission_observation"] = "prepare-retained"
                for field in ("kernel_before", "kernel_after"):
                    fixture_record(removal[field])["publication"] = None
                application["source_wait"] = {
                    "pid": 30,
                    "start": 3000,
                    "returncode": -9,
                    "forced_kill": False,
                }
            else:
                legacy_terminal_model(
                    phase=phase, application=application, removal=removal
                )
        if index == 5:
            phase["api"] = {
                "injection_kind": "stock43-send-helper-source",
                "argv": ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"],
                "process": transport_pin(31, 3100),
                "helper_source": {
                    "sysname": "input105",
                    "node": "/dev/input/event79",
                    "devt": os.makedev(13, 79),
                    "node_identity": [1, 79, os.makedev(13, 79)],
                    "creator": transport_pin(31, 3100),
                },
            }
        application["root_phase"] = copy.deepcopy(phase)
        legacy_consumer_observations(
            application=application, producer=producer, rename=rename
        )
    root["cases"] = root_rows[:-1]
    app["cases"] = app_rows[:-1]
    root["status"] = "terminal-fault"
    app["status"] = "terminal-fault"
    app["not_run_cases"] = ["complete"]
    app["prepare"] = copy.deepcopy(prepared)
    app["exits"] = {
        rename[role]: value for role, value in fixture_record(app["exits"]).items()
    }
    expected: dict[str, object] = {
        **binding,
        "release": "43.1",
        "backend": "x11",
        "worker": worker,
        "required_hotkeys": legacy_required_hotkeys_fixture(),
        "receiver_ancestor": ancestor,
        "final_source": source,
        "final_creator_start": 2300,
        "initial_input_fds": [7],
        "uid": 1000,
        "gid": 1000,
        "groups": [1000],
        "producer": producer,
        "display": ":0",
        "render_node": "/dev/dri/renderD128",
    }
    evidence: dict[str, object] = {
        "binding": binding,
        "consumers": app,
        "root": {
            "binding": binding,
            "receipt": root,
            "terminal_lifecycle": {"container": "absent"},
            "terminal_kernel": {
                "sysname": source["sysname"],
                "devt": fixture_record(prepared["final"])["devt"],
                "sysfs_absent": True,
                "metadata_absent": True,
            },
            "observation": {
                "source": "root-owned-durable-control",
                "control": binding["control"],
            },
        },
    }
    return evidence, expected


def legacy_receiver_row() -> dict[str, object]:
    """Retain both modeled private planes at the public aggregate/replay seam."""
    evidence, expected = legacy_transport_receipts()
    binding = fixture_record(evidence["binding"])
    root = fixture_record(evidence["root"])
    raw_name = "receivers-native-transport-root-0.json"
    consumer_name = "receivers-native-transport-consumers-raw.json"
    root["raw_path"] = raw_name
    evidence["expected"] = expected
    evidence["checks"] = [
        {
            "name": name,
            "status": "passed",
            "lifecycle": "required-daemon-terminal-fault",
            **(
                {"held_release": "observed"}
                if name in ("remove-final", "complete")
                else {}
            ),
        }
        for name in TRANSPORT_CASES
    ]
    return {
        "name": "receivers",
        "status": "passed",
        "native_transport": evidence,
        "report": {
            "native_transport": {
                "path": "native-transport-consumers.json",
                "status": "terminal-fault",
                "binding": binding,
                "bytes": len(json.dumps(evidence["consumers"]).encode()),
            }
        },
        "captures": {raw_name: raw_name, consumer_name: consumer_name},
        "ownership": {
            "case_id": binding["run_id"],
            "container_id": binding["container_id"],
        },
    }


@pytest.mark.parametrize("projected", [False, True])
@pytest.mark.parametrize(
    "missing", [None, "mrboom-mrboom", "xbox360-xenia-canary", "psx-duckstation-vulkan"]
)
def test_legacy_full_aggregate_requires_nine_exits_and_private_eight_diagnostics(
    missing: str | None,
    *,
    projected: bool,
) -> None:
    """Every selected emulator variant and the independently joined receivers matter."""
    rows = [
        {**row, "visual_acceptance": "accepted"}
        for row in passing_matrix_rows()
        if row["name"] != missing
    ]
    rows[1] = legacy_receiver_row()
    if projected:
        rows[1] = record(sanitize(rows[1]))
    result = native_matrix.aggregate_regression(
        cases=rows,
        receivers=[{"name": name, "status": "passed"} for name in RECEIVER_CASES],
        evidence_complete=True,
        cleanup_complete=True,
        selection=LEGACY_SELECTION,
    )
    assert result["full_regression_gate"] is (missing is None)
    assert len(sequence(result["regression_matrix"])) == 8
    assert len(sequence(result["emulator_exit_cases"])) == (9 if missing is None else 8)


@pytest.mark.parametrize("legacy", [True, False])
def test_xenia_failure_pair_collection_is_private_and_legacy_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, legacy: bool
) -> None:
    """Collect partial diagnostic artifacts without upgrading a failed case."""
    settings = config()
    if not legacy:
        selection = ImageSelection("44", "v3", "stock-labwc")
        settings = dataclasses.replace(
            settings,
            image_selection=selection,
            catalog=load_catalog(
                Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
            ),
        )
    clock = FakeClock()
    world = World(clock)
    requested: list[str] = []
    metadata = {
        "status": "partial",
        "stage": "selected",
        "guards": [{"live": False, "valid": False}],
        "environment": {"PRIVATE": "discard"},
    }
    names = (
        "emulator-failure-selected.png",
        "xenia-failure-captures.json",
        "xenia-failure-log-private.json",
        "xenia-failure-setup-leaf-private.json",
    )
    private_payload = b"private-title.iso\n!> unknown private failure\n"
    private_log = {
        "schema": 1,
        "metadata": {"status": "partial-head-tail", "read_bytes": len(private_payload)},
        "segments": [
            {
                "offset": 0,
                "bytes": len(private_payload),
                "content_base64": base64.b64encode(private_payload).decode(),
            }
        ],
    }
    payloads = {
        names[0]: fixture_png(),
        names[1]: json.dumps(metadata).encode(),
        names[2]: json.dumps(private_log).encode(),
        names[3]: json.dumps(
            {
                "schema": 1,
                "argv_nul_base64": base64.b64encode(private_payload + b"\0").decode(),
                "executable_base64": base64.b64encode(b"/private/executable").decode(),
            }
        ).encode(),
    }
    assert all(name in native_remote.SELECTED_EVIDENCE for name in names)
    with closing(Artifacts(tmp_path / "artifacts", "2" * 32)) as artifacts:
        coordinator = Coordinator(settings, world, clock, artifacts, "2" * 32)
        case = NativeCase("xbox360-xenia-canary", "3" * 32, "owner", {}, {})

        def collect(
            _action: str, _deadline: float, _case: NativeCase, **values: object
        ) -> dict[str, object]:
            requested.extend(text(value) for value in sequence(values["files"]))
            return {
                "files": {
                    name: base64.b64encode(payloads[name]).decode()
                    for name in names
                    if name in requested
                }
            }

        monkeypatch.setattr(coordinator, "call", collect)
        assert not coordinator.collect(case, 10)
        assert all((name in requested) is legacy for name in names)
        if legacy:
            prefix = artifacts.path / "xbox360-xenia-canary-"
            sidecar = Path(str(prefix) + names[1])
            retained = record(json.loads(sidecar.read_text()))
            assert retained["status"] == "partial"
            assert retained["guards"] == [{"live": False, "valid": False}]
            assert "environment" not in retained
            assert sidecar.stat().st_mode & 0o777 == 0o600
            assert Path(str(prefix) + names[0]).read_bytes() == fixture_png()
            private = Path(str(prefix) + names[2])
            saved = record(json.loads(private.read_bytes()))
            segment = record(sequence(saved["segments"])[0])
            assert base64.b64decode(text(segment["content_base64"])) == private_payload
            assert private.stat().st_mode & 0o777 == 0o600
            leaf = Path(str(prefix) + names[3])
            assert json.loads(leaf.read_bytes()) == json.loads(payloads[names[3]])
            assert leaf.stat().st_mode & 0o777 == 0o600


def test_xenia_canary_retains_required_original_winebus_receipts(
    tmp_path: Path,
) -> None:
    """The host requests and keeps the three declared reached-stage objects."""
    clock = FakeClock()
    originals = {
        f"winebus-{phase}-private.json": json.dumps({"phase": phase}).encode() + b"\n"
        for phase in ("fresh-warm", "cold-warm", "settled-cold")
    }

    class WinebusWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            return {
                "files": {
                    name: base64.b64encode(data).decode()
                    for name, data in originals.items()
                    if name in sequence(request["files"])
                }
            }

    with closing(Artifacts(tmp_path / "artifacts", "2" * 32)) as artifacts:
        coordinator = Coordinator(
            config=config(),
            transport=WinebusWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id="2" * 32,
        )
        case = NativeCase(
            name="xbox360-xenia-canary",
            case_id="3" * 32,
            token=uuid4().hex,
            payload={},
            runner={},
            canonical_id="xenia/canary",
        )
        assert not coordinator.collect(case, 10)
        for name, data in originals.items():
            key = case.name + "-" + name
            assert case.captures[key] == key
            artifact = artifacts.path / key
            assert artifact.read_bytes() == data
            assert stat.S_IMODE(artifact.stat().st_mode) == 0o600


@pytest.mark.parametrize("oversize", [False, True])
def test_private_transport_stderr_is_retained_exactly_with_its_original_byte_bound(
    tmp_path: Path, *, oversize: bool
) -> None:
    """Retain exact private binary bytes, never a decoded summary."""
    prefix = b"\xffprivate child stderr\x00\n"
    payload = prefix + b"x" * (65536 - len(prefix))
    if oversize:
        payload += b"x"

    class StderrWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            response = super().evidence(request)
            if self.leased and text(request["case_id"]).endswith("-receivers"):
                files = record(response["files"])
                files["native-transport-foreground-stderr.log"] = base64.b64encode(
                    payload
                ).decode("ascii")
                response["files"] = files
            return response

    coordinator, result = execute(tmp_path, StderrWorld(FakeClock()))
    private = (
        coordinator.artifacts.path
        / str(record(sequence(result["cases"])[-1])["artifact_directory"])
        / "receivers-native-transport-foreground-stderr.log"
    )
    if oversize:
        assert result["status"] == "failed"
        assert not private.exists()
    else:
        assert result["status"] == "visual review pending"
        assert private.read_bytes() == payload
        assert private.stat().st_mode & 0o777 == 0o600


def test_postterminal_kernel_failure_retains_typed_facts_without_qualifying_case(
    tmp_path: Path,
) -> None:
    """A failed independent join stays failed while its exact stage survives reports."""
    inspection = {
        "operation": "metadata-directory-identity",
        "exception_class": "NativeError",
        "errno": None,
        "expected_metadata_directory": [1, 2, 16384, 0, 0],
        "observed_metadata_directory": [1, 3, 16384, 0, 0],
    }

    class FailedKernelWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            response = super().evidence(request)
            if "transport_root" in response:
                root = record(response["transport_root"])
                root["terminal_kernel_inspection"] = inspection
                root.pop("terminal_kernel", None)
                response["transport_root"] = root
                response["transport_inspection_failure"] = True
            return response

    _coordinator, result = execute(tmp_path, FailedKernelWorld(FakeClock()))
    assert result["status"] == "failed"
    cases = sequence(result["cases"])
    receiver = record(cases[-1])
    assert receiver["status"] == "failed"
    assert "Independent root transport proof unavailable" in sequence(
        receiver["errors"]
    )
    root = record(record(receiver["native_transport"])["root"])
    assert root["terminal_kernel_inspection"] == inspection


class LegacyReceiverGroupsWorld(World):
    """Keep inspected receiver credentials independent of Worker and SDL claims."""

    def __init__(self, groups: list[int], fault: str) -> None:
        """Select external credential evidence without changing host validation."""
        super().__init__(FakeClock())
        self.groups = groups
        self.fault = fault

    @override
    def _prerequisites(self, action: str) -> dict[str, object]:
        result = super()._prerequisites(action)
        if "legacy_input" not in result:
            return result
        credentials = fixture_rows(result["credentials"])
        receiver = credentials[0]
        receiver["Groups"] = " ".join(map(str, self.groups))
        if self.fault == "missing-credential":
            credentials.pop(0)
        elif self.fault == "malformed-groups":
            receiver["Groups"] = "not-a-group"
        elif self.fault == "empty-groups":
            receiver["Groups"] = ""
        elif self.fault == "ambiguous-credential":
            credentials.append(dict(receiver))
        elif self.fault in ("missing-actor", "actor-start", "ambiguous-actor"):
            actors = fixture_rows(result["uinput_actors"])
            actor = next(row for row in actors if row["pid"] == 22)
            if self.fault == "missing-actor":
                actors.remove(actor)
            elif self.fault == "actor-start":
                actor["start_time_ticks"] = 2201
            else:
                actors.append(dict(actor))
            result["uinput_actors"] = actors
        elif self.fault == "credential-mismatch":
            receiver["Groups"] = "1000"
        result["credentials"] = credentials
        return result

    @override
    def evidence(self, request: dict[str, object]) -> dict[str, object]:
        result = super().evidence(request)
        files = fixture_record(result["files"])
        if "native-transport-consumers.json" not in files:
            return result
        app = fixture_record(
            json.loads(base64.b64decode(text(files["native-transport-consumers.json"])))
        )
        observed = fixture_record(result["transport_root"])
        root = fixture_record(observed["receipt"])
        peer = fixture_record(root["peer"])
        if self.fault == "missing-association":
            root.pop("peer")
        elif self.fault == "malformed-association":
            peer["pid"] = "22"
        elif self.fault == "worker-association":
            peer["pid"] = 25
        elif self.fault == "unrelated-association":
            peer["pid"] = 999
        elif self.fault == "peer-start":
            peer["start"] = 2201
        elif self.fault == "consumer-start":
            fixture_record(app["receiver"])["start"] = 2201
        observed["bytes_base64"] = base64.b64encode(json.dumps(root).encode()).decode()
        fixture_record(app["receiver"])["groups"] = self.groups
        for phase in fixture_rows(app["cases"]):
            states = list(fixture_record(phase["consumers"]).values())
            states.extend(stage["snapshot"] for stage in fixture_rows(phase["focus"]))
            for value in states:
                state = fixture_record(value)
                fixture_record(state["credentials"])["groups"] = self.groups
                fixture_record(state["process"])["groups"] = self.groups
        data = json.dumps(app).encode()
        files["native-transport-consumers.json"] = base64.b64encode(data).decode()
        report = fixture_record(
            json.loads(base64.b64decode(text(files["transport-probe.json"])))
        )
        fixture_record(report["native_transport"])["bytes"] = len(data)
        files["transport-probe.json"] = base64.b64encode(
            json.dumps(report).encode()
        ).decode()
        return result


@pytest.mark.parametrize("groups", [[26, 1000], [303, 1000]])
@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "missing-credential",
        "malformed-groups",
        "empty-groups",
        "ambiguous-credential",
        "missing-association",
        "malformed-association",
        "worker-association",
        "unrelated-association",
        "credential-mismatch",
        "missing-actor",
        "actor-start",
        "ambiguous-actor",
        "peer-start",
        "consumer-start",
    ],
)
def test_legacy_receiver_authorization_uses_independent_receiver_not_worker_groups(
    tmp_path: Path, groups: list[int], fault: str
) -> None:
    """Only the inspected receiver can authorize its consumers' input outcomes."""
    world = LegacyReceiverGroupsWorld(groups, fault)
    _coordinator, result = execute(tmp_path, world)
    passed = fault == "none"
    assert result["status"] == ("visual review pending" if passed else "failed")
    assert result["full_frontend_receiver_gate"] is passed
    assert result["cleanup_complete"] is True
    assert world.container is False
    assert world.lobby is False
    receiver = fixture_record(sequence(result["cases"])[1])
    assert receiver["status"] == ("passed" if passed else "failed")
    if passed:
        assert [
            fixture_record(row)["status"]
            for row in sequence(result["native_transport_checks"])
        ] == ["passed"] * 8
        assert result["acceptance_complete"] is False
    else:
        assert result["acceptance_complete"] is False
        assert receiver["errors"]


@pytest.mark.parametrize(
    "damage",
    [
        None,
        ("legacy_required_hotkeys",),
        ("legacy_required_hotkeys", "creator", "start"),
        ("legacy_required_hotkeys", "creator", "parent"),
        ("legacy_required_hotkeys", "session", "start"),
        ("legacy_required_hotkeys", "session", "pid"),
        ("legacy_required_hotkeys", "session", "pid_namespace_inode"),
        ("legacy_required_hotkeys", "creator_role"),
        ("legacy_required_hotkeys", "init"),
    ],
)
def test_public_legacy_terminal_requires_independent_live_role_and_actor_association(
    tmp_path: Path, damage: tuple[str, ...] | None
) -> None:
    """Absence and complete input alone cannot authenticate the required role."""

    class RoleWorld(World):
        @override
        def _prerequisites(self, action: str) -> dict[str, object]:
            result = super()._prerequisites(action)
            if damage is not None and "legacy_required_hotkeys" in result:
                alter_observations(result, {damage: MISSING_OBSERVATION})
            return result

    world = RoleWorld(FakeClock())
    _coordinator, result = execute(tmp_path, world)
    passed = damage is None
    assert result["status"] == ("visual review pending" if passed else "failed")
    assert result["full_frontend_receiver_gate"] is passed
    assert result["acceptance_complete"] is False
    assert result["cleanup_complete"] is True
    assert world.container is False
    assert world.lobby is False
