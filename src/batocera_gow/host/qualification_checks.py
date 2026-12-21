"""Qualification behavioral checks and owned exact-candidate process boundaries."""

import base64
import importlib.util
import io
import json
import os
import re
import signal
import subprocess
import sys
import tarfile
import time
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from batocera_gow.host.common import docker_command
from batocera_gow.host.execution_context import qualify_host_context
from batocera_gow.host.integration_results import failure_record
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_freshness import admit_packaged_manifest
from batocera_gow.host.native_matrix import validate_stock_game_stop
from batocera_gow.host.native_remote import NativeError, number, record, sequence, text
from batocera_gow.host.native_request import (
    SAMPLE_BYTES,
    Exchange,
    RequestError,
    exchange,
    sample,
)
from batocera_gow.host.packaged_check import (
    ROOT_CAPABILITIES,
    STARTUP_CASES,
    installed_command,
    installed_definition,
)
from batocera_gow.host.parent_input_remote import (
    PARENT_PRODUCER_IMAGE,
    validate_resources,
)
from batocera_gow.runtime.integration_cases import (
    PARENT_INPUT_CASES,
    admit_manifest_case,
    resolve_selectors,
)
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.system_probe import validate_system_probe


class ParentInputTarget(Protocol):
    """Borrow only the selected native resources needed by the parent fixture."""

    @property
    def render_node(self) -> str | None:
        """Return the authorized render path, absent for image-only preparation."""
        ...

    @property
    def host_root(self) -> str:
        """Return the authorized installed native resource root."""
        ...

    @property
    def wolf_container(self) -> str | None:
        """Return the existing Wolf identity, absent for image-only preparation."""
        ...

    @property
    def execution_mode(self) -> str:
        """Return explicit packaged or development admission."""
        ...

    @property
    def development_snapshot(self) -> str | None:
        """Return the frozen development identity, never a source path."""
        ...

    @property
    def development_mounts(self) -> tuple[dict[str, str], ...]:
        """Return the complete generated read-only mount set."""
        ...


class ParentInputTransport(Protocol):
    """Deliver the bounded stdlib-only parent fixture request."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Return the validated response without exposing private diagnostics."""
        ...


class Processes(Protocol):
    """External process boundary; argv and captured output never enter reports."""

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout: float,
        data: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run bounded trusted argv with explicit borrowed settings and stdin."""
        ...


class ProcessCleanupError(NativeError):
    """Report an unresolved owned supervisor without raw argv or diagnostics."""

    def __init__(self, group: int) -> None:
        """Retain its owned session identifier for deliberate descendant recovery."""
        self.group: int = group
        super().__init__("Owned local process cleanup unresolved")


class SystemProcesses:
    """Run finite host children through the canonical owned stream boundary."""

    def __init__(self) -> None:
        """Retain original private exchange facts for the owning caller."""
        self.last_exchange: Exchange | None = None

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout: float,
        data: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Require independent target exit, both pipe EOFs and descendant cleanup."""
        self.last_exchange = None
        try:
            completed = exchange(
                command,
                b"" if data is None else data.encode(),
                cwd=cwd,
                environment=environment,
                timeout=timeout,
                max_response_bytes=1024**2,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            original = error.__cause__
            if isinstance(original, (TimeoutError, subprocess.TimeoutExpired)):
                raise subprocess.TimeoutExpired(
                    command,
                    timeout,
                    output=error.exchange.stdout,
                    stderr=error.exchange.stderr,
                ) from error
            if isinstance(original, OSError) and original.errno is not None:
                raise OSError(
                    original.errno,
                    "Owned local command could not start",
                    command[0],
                ) from error
            if error.exchange.facts.get("settled") is not True:
                role = record(error.exchange.facts.get("supervisor_role"))
                raise ProcessCleanupError(int(str(role.get("pid")))) from error
            raise
        self.last_exchange = completed
        return subprocess.CompletedProcess(
            command,
            int(str(completed.facts["returncode"])),
            completed.stdout.decode(errors="replace"),
            completed.stderr.decode(errors="replace"),
        )


class LocalChecks:
    """Run behavioral tests without optional coverage instrumentation or receipts."""

    def __init__(
        self, root: Path, processes: Processes, environment: Mapping[str, str]
    ) -> None:
        """Borrow one settings snapshot and process boundary, never synchronize uv."""
        self.root: Path = root
        self.processes: Processes = processes
        self.environment: dict[str, str] = dict(environment)

    def run(self, artifacts: Artifacts) -> dict[str, object]:  # noqa: ARG002 - shared check interface.
        """Run the configured behavioral selection under owned process supervision."""
        # A parent coverage session must not inject historical/root measurement.
        environment = {
            key: value
            for key, value in self.environment.items()
            if not key.startswith(("COVERAGE_", "COV_CORE_"))
        }
        environment["UV_PYTHON_DOWNLOADS"] = "never"
        environment.pop("PYTEST_ADDOPTS", None)
        result: dict[str, object] = {
            "status": "failed",
            "cleanup_complete": True,
            "pytest": {"status": "not-run"},
        }
        active = "pytest"
        result[active] = {"status": "running"}
        try:
            suite = self.processes.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                ],
                cwd=self.root,
                environment=environment,
                timeout=1800,
            )
            result["pytest"] = {
                "status": "passed" if suite.returncode == 0 else "failed",
                "exit_code": suite.returncode,
            }
            if suite.returncode:
                return result
            result["status"] = "passed"
        except ProcessCleanupError as error:
            result[active] = {"status": "failed", "failure": "cleanup-unresolved"}
            result.update(
                failure="owned-local-process-cleanup-unresolved",
                cleanup_complete=False,
                owned_process_group=error.group,
            )
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            result[active] = {"status": "failed", "failure": type(error).__name__}
            result["failure"] = "bounded-local-check-failed"
        return result


PARENT_HELPER = "/opt/gow-full-x86/native-parent-input/parent-pointer.so"
PARENT_SUITE = "tests/integration/runtime/test_parent_input.py"
PARENT_MENU_ACTIONS = 2
MAX_PARENT_FILES = 10000


def validate_parent_combined(directory: Path) -> None:
    """Require retained stock actions, independent callback and both withdrawals."""
    combined = record(
        json.loads(read_private_artifact(directory / "combined-outcome.json"))
    )
    source = record(
        json.loads(read_private_artifact(directory / "source-withdrawal.json"))
    )
    terminal = record(
        json.loads(read_private_artifact(directory / "final-withdrawal.json"))
    )
    probe = record(
        json.loads(
            read_private_artifact(directory / "stock-evidence/emulator-probe.json")
        )
    )
    receipt = record(
        json.loads(
            read_private_artifact(
                directory / "stock-evidence/stock-game-stop-receipt.json"
            )
        )
    )
    admission = record(combined.get("producer_admission"))
    checkpoint = record(probe.get("parent_input_checkpoint"))
    transition = record(probe.get("transition"))
    menus = [record(item) for item in sequence(probe.get("menu_chords"))]
    final = record(
        json.loads(
            read_private_artifact(directory / "held-source/final-observation.json")
        )
    )
    owner = record(
        json.loads(
            read_private_artifact(directory / "held-source/probe-owner-loss.json")
        )
    )
    session = record(
        json.loads(read_private_artifact(directory / "held-source/session-exit.json"))
    )
    cleanup = record(
        json.loads(
            read_private_artifact(directory / "held-source/consumer-cleanup.json")
        )
    )
    before = record(source.get("parent_before"))
    after = record(source.get("parent_after"))
    if (
        any(
            item.get("schema") != 1 or item.get("status") != "passed"
            for item in (combined, source, terminal)
        )
        or combined.get("parent_final_events") != []
        or admission.get("input_fds") != []
        or admission.get("configured_evdev") is not False
        or combined.get("final_pointer_events") != [[2, 0, 7], [2, 1, -4]]
        or combined.get("stock_result") != "stock-evidence/emulator-probe.json"
        or combined.get("source_withdrawal") != source
        or combined.get("terminal_parent_disconnect") is not True
        or source.get("held_guide") is not True
        or source.get("parent_keys_preserved") is not True
        or before.get("held") not in ([30], [4])
        or before.get("buttons") != 1
        or after.get("held") != before.get("held")
        or after.get("buttons") != 1
        or terminal.get("held_parent") != {"held": after.get("held"), "buttons": 1}
        or final.get("schema") != 1
        or final.get("events") != [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
        or owner.get("schema") != 1
        or owner.get("returncode") != -signal.SIGKILL
        or owner.get("release_sent_by_fixture") is not False
        or session.get("schema") != 1
        or session.get("parent_terminal_requested") is not True
        or type(session.get("returncode")) is not int
        or session.get("returncode") not in (0, 1)
        or cleanup.get("returncode") != session.get("returncode")
        or cleanup.get("absent") is not True
        or cleanup.get("forced_stop") is not False
        or any(
            item.get(key) is not True
            for item in (source, terminal)
            for key in ("reader_enodev", "node_absent", "sysfs_absent")
        )
        or terminal.get("scope")
        != "terminal parent display teardown after successful stock lifecycle"
        or probe.get("status") != "passed"
        or probe.get("system") != "mrboom"
        or checkpoint.get("status") != "passed"
        or checkpoint.get("original_emulator_live") is not True
        or len(menus) != PARENT_MENU_ACTIONS
        or any(
            menu.get("events") != [[1, 42, 1], [1, 59, 1], [1, 42, 0], [1, 59, 0]]
            or menu.get("shortcut_api_used") is not False
            or menu.get("neutral") is not True
            for menu in menus
        )
        or transition.get("same_emulator_exited") is not True
        or type(transition.get("launcher_code")) is not int
        or transition.get("launcher_code") != 0
        or transition.get("forced_teardown") is not False
    ):
        message = "Combined parent/stock input evidence incomplete"
        raise NativeError(message)
    validate_stock_game_stop(
        probe,
        receipt,
        arguments=[
            "gameStop",
            "mrboom",
            "libretro",
            "mrboom",
            "/userdata/roms/mrboom/MrBoom.libretro",
        ],
    )


def parent_test_cases(xml: bytes) -> list[dict[str, object]]:
    """Parse bounded pytest output without accepting skipped or failed cases."""
    try:
        document = ET.fromstring(xml)  # noqa: S314 - local bounded pytest output, no entity resolver.
    except ET.ParseError as error:
        message = "Invalid parent-input pytest evidence"
        raise NativeError(message) from error
    return [
        {
            "name": item.get("name"),
            "status": (
                "failed"
                if item.find("failure") is not None or item.find("error") is not None
                else "skipped"
                if item.find("skipped") is not None
                else "passed"
            ),
        }
        for item in document.iter("testcase")
    ]


def _parent_resource_admitted(
    directory: Path,
    raw: dict[str, object],
    path: Path,
    expected: tuple[str, object, str],
) -> bool:
    """Retain raw proof, then join the expected role, owned name and exact image."""
    role, name, image = expected
    try:
        proof = record(json.loads(read_private_artifact(path)))
        raw[path.relative_to(directory).as_posix()] = proof
        if not isinstance(name, str):
            return False
        validate_resources(proof, role=role, name=name, image=image)
        return role == "driver" or proof.get("gate_released") is True
    except (NativeError, OSError, ValueError, RuntimeError):
        return False


def _parent_driver_evidence(
    directory: Path, raw: dict[str, object], *, image: str, build_id: str
) -> tuple[bool, bool, bool]:
    """Retain optional remote-driver identity, cleanup and effective resources."""
    remote_path = directory / "remote-runner.json"
    if not remote_path.exists():
        return True, True, True
    remote = record(json.loads(read_private_artifact(remote_path)))
    raw["remote-runner.json"] = remote
    runner = record(remote.get("runner"))
    normal = runner.get("image") == image and runner.get("build_id") == build_id
    cleanup = remote.get("cleanup_complete") is True and runner.get("absent") is True
    resources = _parent_resource_admitted(
        directory=directory,
        raw=raw,
        path=directory / "driver-resources.json",
        expected=("driver", runner.get("name"), image),
    )
    return normal, cleanup, resources


def _parent_development_matches(
    proof: dict[str, object],
    *,
    execution_mode: str,
    development_snapshot: str | None,
    development_mounts: tuple[dict[str, str], ...],
) -> bool:
    """Compare retained actual Docker mounts with the admitted immutable snapshot."""
    if execution_mode == "packaged":
        return (
            proof.get("execution_mode", "packaged") == "packaged"
            and proof.get("development_snapshot") is None
            and proof.get("development_mounts", []) == []
            and proof.get("actual_development_mounts", []) == []
        )
    if (
        execution_mode != "development"
        or not development_snapshot
        or not development_mounts
        or any(mount.get("mode") != "ro" for mount in development_mounts)
        or proof.get("execution_mode") != execution_mode
        or proof.get("development_snapshot") != development_snapshot
        or proof.get("development_mounts") != list(development_mounts)
    ):
        return False
    actual = [
        record(value) for value in sequence(proof.get("actual_development_mounts"))
    ]
    expected = sorted(
        (mount["source"], mount["destination"]) for mount in development_mounts
    )
    if any(
        mount.get("Type") != "bind" or mount.get("RW") is not False for mount in actual
    ):
        return False
    return (
        sorted(
            (text(mount.get("Source")), text(mount.get("Destination")))
            for mount in actual
        )
        == expected
    )


def parent_input_evidence(  # noqa: PLR0913, PLR0915 - explicit expected context joins pytest, candidates, mounts and cleanup once.
    directory: Path,
    *,
    image: str,
    build_id: str,
    exit_code: int,
    required_cases: tuple[str, ...] = PARENT_INPUT_CASES,
    execution_mode: str = "packaged",
    development_snapshot: str | None = None,
    development_mounts: tuple[dict[str, str], ...] = (),
) -> dict[str, object]:
    """Reduce actual pytest XML and independently retained candidate/cleanup bytes.

    The returned raw-evidence map is compared again during retained review.
    Missing, skipped, duplicate and unexpected test identities never qualify.
    """
    raw: dict[str, object] = {}
    if execution_mode not in ("packaged", "development"):
        message = "Unknown parent-input execution mode"
        raise NativeError(message)
    if (
        not required_cases
        or len(required_cases) != len(set(required_cases))
        or not set(required_cases).issubset(PARENT_INPUT_CASES)
    ):
        message = "Unknown or duplicate parent-input recipe"
        raise NativeError(message)
    xml = read_private_artifact(directory / "parent-input.xml")
    raw["parent-input.xml"] = xml.decode()
    cases = parent_test_cases(xml)
    names = [row["name"] for row in cases]
    exact = len(names) == len(required_cases) and set(names) == set(required_cases)
    candidates: dict[str, dict[str, object]] = {}
    cleanup = True
    normal = True
    overlay = False
    clean_exit = True
    combined_complete = True
    resources_complete = True

    for path in sorted((directory / "cases").rglob("candidate.json")):
        candidate = record(json.loads(read_private_artifact(path)))
        relative = path.relative_to(directory).as_posix()
        raw[relative] = candidate
        nodeid = candidate.get("nodeid")
        name = (
            nodeid.removeprefix(PARENT_SUITE + "::") if isinstance(nodeid, str) else ""
        )
        if name in candidates or name not in required_cases:
            normal = False
        candidates[name] = candidate
        overlay = (
            overlay
            or candidate.get("source_overlay") is True
            or candidate.get("helper_overlay") is True
        )
        normal = normal and (
            candidate.get("schema") == 1
            and nodeid == PARENT_SUITE + "::" + name
            and candidate.get("image") == image
            and candidate.get("build_id") == build_id
            and candidate.get("source_overlay") is (execution_mode == "development")
            and candidate.get("mode", "packaged") == execution_mode
            and candidate.get("development_snapshot") == development_snapshot
            and candidate.get("helper_overlay") is False
            and candidate.get("helper_path") == PARENT_HELPER
        )
        for kind in ("producer", "consumer"):
            receipt_path = path.with_name(kind + "-cleanup.json")
            receipt = record(json.loads(read_private_artifact(receipt_path)))
            raw[receipt_path.relative_to(directory).as_posix()] = receipt
            cleanup = cleanup and (
                receipt.get("absent") is True and type(receipt.get("returncode")) is int
            )
            clean_exit = clean_exit and receipt.get("returncode") == 0
            resource_ok = _parent_resource_admitted(
                directory=directory,
                raw=raw,
                path=path.with_name(kind + "-resources.json"),
                expected=(
                    kind,
                    receipt.get("name"),
                    PARENT_PRODUCER_IMAGE if kind == "producer" else image,
                ),
            )
            if kind == "consumer":
                resource = record(
                    raw.get(
                        path.with_name(kind + "-resources.json")
                        .relative_to(directory)
                        .as_posix()
                    )
                )
                resource_ok = resource_ok and _parent_development_matches(
                    resource,
                    execution_mode=execution_mode,
                    development_snapshot=development_snapshot,
                    development_mounts=development_mounts,
                )
            resources_complete = resource_ok and resources_complete
        outcome = path.with_name("outcome.json")
        raw[outcome.relative_to(directory).as_posix()] = record(
            json.loads(read_private_artifact(outcome))
        )
        for evidence_path in sorted(path.parent.rglob("*.json")):
            raw[evidence_path.relative_to(directory).as_posix()] = record(
                json.loads(read_private_artifact(evidence_path))
            )
        if name.startswith("test_parent_and_stock_gamepad_"):
            try:
                validate_parent_combined(path.parent)
            except (NativeError, OSError, ValueError):
                combined_complete = False
            held = path.parent / "held-source"
            held_cleanup = record(
                json.loads(read_private_artifact(held / "consumer-cleanup.json"))
            )
            resource_ok = _parent_resource_admitted(
                directory=directory,
                raw=raw,
                path=held / "consumer-resources.json",
                expected=("consumer", held_cleanup.get("name"), image),
            )
            resource = record(
                raw.get(
                    (held / "consumer-resources.json").relative_to(directory).as_posix()
                )
            )
            resource_ok = resource_ok and _parent_development_matches(
                resource,
                execution_mode=execution_mode,
                development_snapshot=development_snapshot,
                development_mounts=development_mounts,
            )
            resources_complete = resource_ok and resources_complete
    complete = set(candidates) == set(required_cases)
    driver_normal, driver_cleanup, driver_resources = _parent_driver_evidence(
        directory=directory, raw=raw, image=image, build_id=build_id
    )
    normal = normal and complete and driver_normal
    cleanup = cleanup and complete and driver_cleanup
    resources_complete = driver_resources and resources_complete
    passed = (
        exit_code == 0
        and exact
        and normal
        and cleanup
        and clean_exit
        and combined_complete
        and resources_complete
        and all(row["status"] == "passed" for row in cases)
    )
    return {
        "schema": 1,
        "status": "passed" if passed else "failed",
        "image": image,
        "build_id": build_id,
        "normal_candidate": normal and execution_mode == "packaged",
        "mode": execution_mode,
        "development_snapshot": development_snapshot,
        "experimental_overlay": overlay,
        "exit_code": exit_code,
        "cases": cases,
        "evidence_complete": (
            exact and complete and combined_complete and resources_complete
        ),
        "resource_admission_complete": resources_complete,
        "cleanup_complete": cleanup,
        "raw_evidence": raw,
    }


def bound_parent_root(
    directory: Path, binding: Mapping[str, object]
) -> dict[str, object]:
    """Return the original remote parent root from its bound cleanup report."""
    name = "parent-input-report.json"
    if binding.get("path") != name or not isinstance(binding.get("pin"), dict):
        message = "Original parent root report binding required"
        raise NativeError(message)
    report = record(
        json.loads(read_private_artifact(directory / name, pin=record(binding["pin"])))
    )
    raw = record(report.get("raw_evidence"))
    remote_name = "remote-runner.json"
    remote = record(raw.get(remote_name))
    if remote != record(json.loads(read_private_artifact(directory / remote_name))):
        message = "Original parent root runner receipt differs"
        raise NativeError(message)
    launch = record(
        json.loads(read_private_artifact(directory / "parent-input-launch.json"))
    )
    runner = record(remote.get("runner"))
    pin = record(runner.get("root_pin"))
    owner = text(launch.get("owner"))
    cases = sequence(report.get("cases"))
    if (
        report.get("cleanup_complete") is not True
        or remote.get("cleanup_complete") is not True
        or remote.get("retained_remote_root") is not None
        or runner.get("absent") is not True
        or re.fullmatch(r"[a-f0-9]{32}", owner) is None
        or runner.get("name") != "gow-parent-pytest-" + owner
        or runner.get("name") != launch.get("runner_name")
        or re.fullmatch(r"sha256:[a-f0-9]{64}", text(report.get("image"))) is None
        or not text(report.get("build_id"))
        or any(
            runner.get(key) != report.get(key)
            or pin.get(key) != report.get(key)
            or launch.get(key) != report.get(key)
            for key in ("image", "build_id")
        )
        or pin.get("owner") != owner
        or launch.get("remote_root_prefix") != "/tmp/gp-"  # noqa: S108 - fixed producer prefix.
        or re.fullmatch(r"/tmp/gp-[A-Za-z0-9_-]+", text(pin.get("root"))) is None  # noqa: S108 - fixed original producer namespace.
        or pin.get("schema") != 1
        or not cases
        or pin.get("required_cases") != len(cases)
        or re.fullmatch(r"[a-f0-9]{64}", text(pin.get("token"))) is None
        or any(
            type(pin.get(key)) is not int
            for key in ("device", "inode", "uid", "creator_pid")
        )
        or not text(pin.get("creator_start"))
        or not text(pin.get("boot_id"))
    ):
        message = "Original parent root capability differs from its bound launch"
        raise NativeError(message)
    return pin


def retained_parent_input(
    path: Path, *, image: str, build_id: str
) -> dict[str, object]:
    """Recompute a normal parent-input report from its retained private artifacts."""
    retained = record(json.loads(read_private_artifact(path)))
    code = retained.get("exit_code")
    if type(code) is not int or not isinstance(code, int):
        message = "Original parent-input process outcome missing"
        raise NativeError(message)
    observed = parent_input_evidence(
        path.parent, image=image, build_id=build_id, exit_code=code
    )
    if observed != retained:
        message = "Original parent-input evidence changed"
        raise NativeError(message)
    return {key: value for key, value in observed.items() if key != "raw_evidence"}


@dataclass
class ParentInputChecks:
    """Run the maintained real producer/consumer suite against one normal image."""

    root: Path
    image: str
    build_id: str
    processes: Processes
    environment: Mapping[str, str]
    remote: ParentInputTransport | None = None
    native: ParentInputTarget | None = None
    required_cases: tuple[str, ...] = PARENT_INPUT_CASES
    debug: str = "1"
    host_deadline: float | None = None

    def __post_init__(self) -> None:
        """Snapshot borrowed process settings before any fixture allocation."""
        self.environment = dict(self.environment)
        if self.host_deadline is not None:
            number(self.host_deadline)
        if self.debug not in ("0", "1"):
            message = "Parent integration debug requires literal 0 or 1"
            raise NativeError(message)
        if (
            not self.required_cases
            or len(self.required_cases) != len(set(self.required_cases))
            or not set(self.required_cases).issubset(PARENT_INPUT_CASES)
        ):
            message = "Unknown or duplicate parent-input recipe"
            raise NativeError(message)

    def _timeout(self, maximum: float) -> float:
        """Keep one host-clock invocation bound without resetting child phases."""
        if self.host_deadline is None:
            return maximum
        remaining = self.host_deadline - time.monotonic()
        if remaining <= 0:
            message = "Foreground invocation expired before parent driver launch"
            raise NativeError(message)
        return min(maximum, remaining)

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Execute only the exact maintained installed case selection."""
        environment = {
            key: value
            for key, value in self.environment.items()
            if not key.startswith(("COVERAGE_", "COV_CORE_"))
            and key
            not in (
                "GOW_PARENT_INPUT_SOURCE",
                "GOW_PARENT_INPUT_SHIM",
                "PYTEST_ADDOPTS",
                "PYTEST_XDIST_WORKER",
            )
        }
        environment.update(
            GOW_AUTHORIZE_PARENT_INPUT="1",
            GOW_PARENT_INPUT_IMAGE=self.image,
            GOW_PARENT_INPUT_BUILD_ID=self.build_id,
            GOW_PARENT_INPUT_DEBUG=self.debug,
            GOW_PARENT_INPUT_MODE=self.native.execution_mode
            if self.native is not None
            else "packaged",
            GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT=(
                self.native.development_snapshot or ""
            )
            if self.native is not None
            else "",
            GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS=json.dumps(
                list(self.native.development_mounts) if self.native is not None else []
            ),
        )
        result: dict[str, object] = {
            "schema": 1,
            "status": "failed",
            "image": self.image,
            "build_id": self.build_id,
            "normal_candidate": False,
            "evidence_complete": False,
            "cleanup_complete": False,
        }
        payload_observed = False
        try:
            qualified = qualify_host_context(cwd=self.root, environment=environment)
            artifacts.put(
                "parent-input-execution-context.json",
                json.dumps(qualified, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError, RuntimeError) as error:
            result["failure"] = failure_record("qualify-parent-driver", error)
            artifacts.put(
                "parent-input-report.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
            return result
        try:
            if self.remote is None:
                process = self.processes.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        "--no-cov",
                        "-q",
                        "-o",
                        "addopts=",
                        "-o",
                        "junit_family=xunit2",
                        "--junitxml=" + str(artifacts.path / "parent-input.xml"),
                        "--basetemp=" + str(artifacts.path / "cases"),
                        *(PARENT_SUITE + "::" + name for name in self.required_cases),
                    ],
                    cwd=self.root,
                    environment=environment,
                    timeout=self._timeout(600),
                )
                code = process.returncode
            else:
                code = self._remote_run(artifacts)
            self._privatize(artifacts.path)
            result = parent_input_evidence(
                artifacts.path,
                image=self.image,
                build_id=self.build_id,
                exit_code=code,
                required_cases=self.required_cases,
                execution_mode=self.native.execution_mode
                if self.native is not None
                else "packaged",
                development_snapshot=self.native.development_snapshot
                if self.native is not None
                else None,
                development_mounts=self.native.development_mounts
                if self.native is not None
                else (),
            )
            payload_observed = True
        except ProcessCleanupError as error:
            result.update(
                failure=failure_record("settle-parent-driver", error),
                owned_process_group=error.group,
            )
        except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
            result["failure"] = failure_record("parent-input", error)
        finally:
            self._privatize(artifacts.path)
            observed = getattr(
                self.processes if self.remote is None else self.remote,
                "last_exchange",
                None,
            )
            if isinstance(observed, Exchange):
                artifacts.put_relative("parent-transport.stdout", observed.stdout)
                artifacts.put_relative("parent-transport.stderr", observed.stderr)
                settlement = dict(observed.facts)
                if self.remote is None:
                    settlement["payload_received"] = payload_observed
                artifacts.put(
                    "parent-transport-settlement.json"
                    if self.remote is not None
                    else "parent-driver-settlement.json",
                    json.dumps(settlement, sort_keys=True).encode() + b"\n",
                )
            artifacts.put(
                "parent-input-report.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
        return {key: value for key, value in result.items() if key != "raw_evidence"}

    def _driver_files(self) -> dict[str, str]:
        """Stage diagnostic Python support without overlaying application consumers."""
        paths = [
            self.root / PARENT_SUITE,
            *sorted(
                (self.root / Path(PARENT_SUITE).parent / "executable_fixtures").rglob(
                    "*"
                )
            ),
            # Strict retained-proof validators share the maintained package's
            # transitive imports. Keep that package together in the driver only;
            # consumer containers mount fixtures, not this diagnostic src tree.
            *sorted((self.root / "src/batocera_gow").rglob("*.py")),
        ]
        bundle: dict[str, str] = {}
        for path in paths:
            if (
                path.is_file()
                and not path.is_symlink()
                and path.suffix in (".py", ".c", ".h", ".json")
            ):
                bundle[path.relative_to(self.root).as_posix()] = base64.b64encode(
                    path.read_bytes()
                ).decode()
        for name in (
            "pytest",
            "_pytest",
            "pluggy",
            "iniconfig",
            "packaging",
            "pygments",
            "py",
        ):
            spec = importlib.util.find_spec(name)
            if spec is None or spec.origin is None:
                message = "Maintained pytest dependency unavailable"
                raise NativeError(message)
            origin = Path(spec.origin)
            sources = (
                sorted(origin.parent.rglob("*.py"))
                if spec.submodule_search_locations
                else [origin]
            )
            for source in sources:
                if source.is_symlink():
                    message = "Invalid maintained pytest dependency"
                    raise NativeError(message)
                relative = (
                    source.relative_to(origin.parent.parent)
                    if spec.submodule_search_locations
                    else Path(source.name)
                )
                bundle["deps/" + relative.as_posix()] = base64.b64encode(
                    source.read_bytes()
                ).decode()
        return bundle

    def _remote_run(self, artifacts: Artifacts) -> int:  # noqa: C901, PLR0912, PLR0915 - one owned remote-driver exchange retains failures and cleanup.
        """Reuse authorized SSH and the remote Docker daemon, never local GPU state."""
        if self.remote is None or self.native is None:
            message = "Parent-input remote configuration missing"
            raise NativeError(message)
        render_node = self.native.render_node
        wolf_container = self.native.wolf_container
        if render_node is None or wolf_container is None:
            message = "Parent-input execution requires real render and Wolf settings"
            raise NativeError(message)
        docker = docker_command(self.environment)
        prefix = docker[2:] if docker[:2] == ["sudo", "-n"] else docker
        if (
            len(prefix) != 1
            or Path(prefix[0]).name != "docker"
            or any(
                self.environment.get(key)
                for key in (
                    "DOCKER_HOST",
                    "DOCKER_CONTEXT",
                    "DOCKER_TLS_VERIFY",
                    "DOCKER_CERT_PATH",
                )
            )
        ):
            message = "Parent-input remote Docker endpoint override unsupported"
            raise NativeError(message)
        owner = uuid.uuid4().hex
        artifacts.put(
            "parent-input-launch.json",
            json.dumps(
                {
                    "owner": owner,
                    "image": self.image,
                    "build_id": self.build_id,
                    "remote_root_prefix": (
                        "/tmp/gp-"  # noqa: S108 - exclusive remote mkdtemp prefix, not a shared evidence directory.
                    ),
                    "runner_name": "gow-parent-pytest-" + owner,
                }
            ).encode()
            + b"\n",
        )
        try:
            response = self.remote.request(
                {
                    "owner": owner,
                    "image": self.image,
                    "build_id": self.build_id,
                    "required_cases": len(self.required_cases),
                    "selected_cases": list(self.required_cases),
                    "debug": self.debug,
                    "scenario_seconds": self._timeout(600),
                    "render_node": render_node,
                    "host_root": self.native.host_root,
                    "wolf_container": wolf_container,
                    "execution_mode": self.native.execution_mode,
                    "development_snapshot": self.native.development_snapshot,
                    "development_mounts": list(self.native.development_mounts),
                    "files": self._driver_files(),
                },
                timeout=self._timeout(900),
            )
        except RequestError as error:
            original = error.facts.get("original_failure")
            if isinstance(original, dict):
                try:
                    self.retain_remote_response(artifacts, original)
                except (NativeError, OSError, ValueError) as secondary:
                    error.add_note(
                        "Parent remote file retention also failed: " + str(secondary)
                    )
                try:
                    artifacts.put(
                        "parent-remote-failure-private.json",
                        json.dumps(
                            failure_record("parent-remote", error),
                            sort_keys=True,
                        ).encode()
                        + b"\n",
                    )
                    private = original.get("private_output")
                    if isinstance(private, dict):
                        for role in ("stdout", "stderr"):
                            encoded = private.get(role)
                            name = "pytest." + role
                            if (
                                isinstance(encoded, str)
                                and not (artifacts.path / name).exists()
                            ):
                                if len(encoded) > 4 * ((SAMPLE_BYTES + 2) // 3):
                                    message = (
                                        "Parent private stream exceeds "
                                        "its retained bound"
                                    )
                                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal inside its owned cleanup boundary.
                                data = base64.b64decode(encoded, validate=True)
                                if len(data) > SAMPLE_BYTES:
                                    message = (
                                        "Parent private stream exceeds "
                                        "its retained bound"
                                    )
                                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal inside its owned cleanup boundary.
                                artifacts.put_relative(name, data)
                    settlement = original.get("process_settlement")
                    if (
                        isinstance(settlement, dict)
                        and not (
                            artifacts.path / "parent-driver-settlement.json"
                        ).exists()
                    ):
                        artifacts.put(
                            "parent-driver-settlement.json",
                            json.dumps(settlement, sort_keys=True).encode() + b"\n",
                        )
                except (NativeError, OSError, ValueError) as secondary:
                    error.add_note(
                        "Parent private refusal retention also failed: "
                        + str(secondary)
                    )
            raise
        self.retain_remote_response(artifacts, response)
        code = response.get("exit_code")
        if type(code) is not int or not isinstance(code, int):
            message = "Remote parent-input process outcome missing"
            raise NativeError(message)
        return code

    @staticmethod
    def retain_remote_response(
        artifacts: Artifacts, response: dict[str, object]
    ) -> None:
        """Retain the inner process receipt and exact bytes before reducing status."""
        files = record(response.get("files", {}))
        if len(files) > MAX_PARENT_FILES:
            message = "Parent-input evidence exceeds bound"
            raise NativeError(message)
        total = 0
        failures: list[Exception] = []
        for name, encoded in files.items():
            try:
                relative = Path(name)
                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                    or not relative.parts
                    or relative.as_posix() != name
                    or not isinstance(encoded, str)
                ):
                    message = "Invalid remote parent-input evidence path"
                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal, continue other files and publish the runner receipt.
                if len(encoded) > 4 * ((16 * 1024**2 + 2) // 3):
                    message = "Parent-input artifact exceeds bound"
                    raise NativeError(message)  # noqa: TRY301 - retain the original refusal, continue other files and publish the runner receipt.
                data = base64.b64decode(encoded, validate=True)
                total += len(data)
                if total > 64 * 1024**2:
                    message = "Parent-input evidence exceeds bound"
                    raise NativeError(message)  # noqa: TRY301 - preserve the cumulative budget while collecting refusals and the runner receipt.
                artifacts.put_relative(name, data)
            except (NativeError, OSError, ValueError) as error:
                failures.append(error)
        artifacts.put(
            "remote-runner.json",
            json.dumps(
                {
                    key: response.get(key)
                    for key in ("runner", "cleanup_complete", "retained_remote_root")
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        if failures:
            for secondary in failures[1:]:
                failures[0].add_note(
                    "Additional parent artifact refusal: " + str(secondary)
                )
            raise failures[0]

    @staticmethod
    def _privatize(directory: Path) -> None:
        """Restore private evidence permissions without traversing symbolic links."""
        cases = directory / "cases"
        if cases.is_dir() and not cases.is_symlink():
            for alias in cases.glob("*current"):
                if not alias.is_symlink():
                    continue
                target = alias.readlink()
                if not target.is_absolute():
                    target = cases / target
                before = alias.lstat()
                if (
                    target.parent == cases
                    and target.is_dir()
                    and not target.is_symlink()
                    and target.name.startswith(alias.name.removesuffix("current"))
                    and before.st_uid == os.getuid()
                    and (alias.lstat().st_dev, alias.lstat().st_ino)
                    == (before.st_dev, before.st_ino)
                ):
                    # Pytest's settled tmp_path aliases are not evidence. Never
                    # remove arbitrary symlinks or follow an outside target.
                    alias.unlink()
        for path in directory.rglob("*"):
            if not path.is_symlink():
                if path.is_file():
                    path.chmod(0o600)
                elif path.is_dir():
                    path.chmod(0o700)


def _owned_container(document: str, image: str, owner: str) -> str:
    """Pin only one positively owned exact-image networkless check container."""
    rows = sequence(json.loads(document))
    if len(rows) != 1:
        message = "Packaged container inspection incomplete"
        raise NativeError(message)
    container = record(rows[0])
    config = record(container.get("Config"))
    if (
        record(config.get("Labels")).get("io.gow.qualify.owner") != owner
        or container.get("Image") != image
        or record(container.get("HostConfig")).get("NetworkMode") != "none"
        or re.fullmatch(r"[a-f0-9]{64}", str(container.get("Id"))) is None
    ):
        message = "Packaged container ownership or image differs"
        raise NativeError(message)
    return str(container["Id"])


_SYSTEM_MEMORY_BYTES = 4 * 1024**3
_SYSTEM_CPUS = 2
_SYSTEM_PIDS = 512


def _admit_packaged_system_policy(document: str) -> None:
    """Require the declared lower-adapter policy, separately from cleanup ownership."""
    container = record(sequence(json.loads(document))[0])
    config = record(container.get("Config"))
    host = record(container.get("HostConfig"))
    if (
        config.get("User") != "0:0"
        or sorted(text(value) for value in sequence(host.get("CapAdd")))
        != sorted(ROOT_CAPABILITIES)
        or sequence(host.get("CapDrop")) != ["ALL"]
        or sequence(host.get("SecurityOpt")) != ["no-new-privileges"]
        or host.get("IpcMode") != "private"
        or host.get("Memory") != _SYSTEM_MEMORY_BYTES
        or host.get("MemorySwap") != _SYSTEM_MEMORY_BYTES
        or host.get("NanoCpus") != _SYSTEM_CPUS * 1_000_000_000
        or host.get("PidsLimit") != _SYSTEM_PIDS
    ):
        message = "Packaged system execution policy differs"
        raise NativeError(message)


class PackagedChecks:
    """Own one networkless disposable container pinned to the selected image."""

    def __init__(
        self,
        image: str,
        docker: Sequence[str],
        processes: Processes,
        environment: Mapping[str, str],
        *,
        selectors: Sequence[str] = (),
    ) -> None:
        """Borrow trusted Docker argv, immutable image and the invocation snapshot."""
        self.image: str = image
        self.docker: tuple[str, ...] = tuple(docker)
        self.processes: Processes = processes
        self.environment: dict[str, str] = dict(environment)
        self.selectors: tuple[str, ...] = tuple(selectors)

    def _admit_image(self, directory: Path) -> None:
        """Inspect exact local configuration before the first Docker create."""
        observed = self.processes.run(
            [*self.docker, "image", "inspect", self.image],
            cwd=directory,
            environment=self.environment,
            timeout=30,
        )
        if observed.returncode != 0:
            message = "Selected immutable image inspection failed"
            raise NativeError(message)
        images = sequence(json.loads(observed.stdout))
        image = record(images[0]) if len(images) == 1 else {}
        if image.get("Id") != self.image:
            message = "Local Docker inspection differs from selected immutable image"
            raise NativeError(message)
        labels = record(record(image.get("Config")).get("Labels"))
        selection = ImageSelection.from_record(
            {
                "release": labels.get("org.opencontainers.image.version"),
                "cpu_variant": labels.get("io.gow.full-x86.cpu-variant"),
                "display_backend": labels.get("io.gow.full-x86.display-backend"),
            },
        )
        definitions = resolve_selectors((*STARTUP_CASES, *self.selectors))
        admit_packaged_manifest(
            labels, (case for case in definitions if case.applicable(selection))
        )

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Run each installed startup leaf in its own disposable owned container."""
        try:
            self._admit_image(artifacts.path)
        except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
            failure = "packaged-preparation-private.json"
            artifacts.put(
                failure,
                json.dumps(
                    failure_record("admit-local-image", error), sort_keys=True
                ).encode()
                + b"\n",
            )
            result: dict[str, object] = {
                "status": "failed",
                "image": self.image,
                "cases": [],
                "cleanup_complete": not isinstance(error, ProcessCleanupError),
                "failure_evidence": failure,
                "evidence": "packaged-check.json",
            }
        else:
            result = self._run_cases(artifacts)
        artifacts.put(
            "packaged-check.json", json.dumps(result, sort_keys=True).encode() + b"\n"
        )
        return result

    def _run_cases(self, artifacts: Artifacts) -> dict[str, object]:
        """Run the startup cases only after admitting the whole selected scope."""
        cases: list[dict[str, object]] = []
        for identifier in STARTUP_CASES:
            with Artifacts(
                artifacts.path, uuid.uuid4().hex, parent=artifacts, case_id=identifier
            ) as owned:
                observed = self._run_case(owned, identifier)
                cases.append(
                    {
                        **observed,
                        "evidence": str(owned.path.relative_to(artifacts.path))
                        + "/packaged-case.json",
                    }
                )
            if observed.get("cleanup_complete") is not True:
                break
        return {
            "status": "passed"
            if len(cases) == len(STARTUP_CASES)
            and all(case.get("status") == "passed" for case in cases)
            else "failed",
            "image": self.image,
            "cases": cases,
            "cleanup_complete": all(
                case.get("cleanup_complete") is True for case in cases
            ),
            "evidence": "packaged-check.json",
        }

    def _run_case(self, artifacts: Artifacts, identifier: str) -> dict[str, object]:  # noqa: C901, PLR0915 - one pinned container lifetime owns command, capture, collection and cleanup.
        """Borrow existing Docker ownership/cleanup around the installed command."""
        owner = uuid.uuid4().hex
        name = "batocera-gow-qualify-" + owner
        result: dict[str, object] = {
            "status": "failed",
            "image": self.image,
            "cleanup_complete": False,
            "case_id": identifier,
            "owner": owner,
            "container_name": name,
        }
        pinned: str | None = None
        create_completed = False
        process_cleanup_complete = True
        private_operations: list[dict[str, object]] = []

        def command(
            arguments: list[str], data: str | None = None
        ) -> subprocess.CompletedProcess[str]:
            try:
                observed = self.processes.run(
                    [*self.docker, *arguments],
                    cwd=artifacts.path,
                    environment=self.environment,
                    timeout=120,
                    data=data,
                )
                original = getattr(self.processes, "last_exchange", None)
                operation: dict[str, object] = {
                    "operation": arguments[0],
                    "returncode": observed.returncode,
                }
                if isinstance(original, Exchange):
                    operation.update(
                        stdout_base64=base64.b64encode(sample(original.stdout)).decode(
                            "ascii"
                        ),
                        stderr_base64=base64.b64encode(sample(original.stderr)).decode(
                            "ascii"
                        ),
                        settlement=original.facts,
                    )
                else:
                    operation["original_streams"] = "unavailable"
                private_operations.append(operation)
            except (NativeError, OSError, subprocess.SubprocessError) as error:
                failed = failure_record(arguments[0], error)
                original = getattr(self.processes, "last_exchange", None)
                if isinstance(original, Exchange):
                    failed.update(
                        stdout_base64=base64.b64encode(sample(original.stdout)).decode(
                            "ascii"
                        ),
                        stderr_base64=base64.b64encode(sample(original.stderr)).decode(
                            "ascii"
                        ),
                        settlement=original.facts,
                    )
                private_operations.append(failed)
                raise
            return observed

        try:
            created = command(
                [
                    "create",
                    "--name",
                    name,
                    "--label",
                    "io.gow.qualify.owner=" + owner,
                    "--network",
                    "none",
                    "--pull",
                    "never",
                    "--user",
                    "0:0",
                    "--ipc",
                    "private",
                    "--cap-drop",
                    "ALL",
                    *[
                        argument
                        for capability in ROOT_CAPABILITIES
                        for argument in ("--cap-add", capability)
                    ],
                    "--security-opt",
                    "no-new-privileges",
                    "--memory",
                    "4294967296",
                    "--memory-swap",
                    "4294967296",
                    "--cpus",
                    "2",
                    "--pids-limit",
                    "512",
                    "--env",
                    "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
                    "--env",
                    "GOW_INTEGRATION_MODE=packaged",
                    "--tmpfs",
                    "/tmp:rw,exec,nosuid,nodev,size=32m,mode=1777",  # noqa: S108 - private bounded Docker mount.
                    "--tmpfs",
                    "/run:rw,exec,nosuid,nodev,size=32m,mode=0755",
                    "--workdir",
                    "/opt/gow-full-x86",
                    "--entrypoint",
                    "/usr/bin/python3",
                    self.image,
                    *installed_command(identifier),
                ]
            )
            create_completed = created.returncode == 0
            inspected = command(["container", "inspect", name])
            if inspected.returncode:
                message = "Packaged container creation unresolved"
                raise NativeError(message)  # noqa: TRY301 - inspect before owned cleanup.
            pinned = _owned_container(inspected.stdout, self.image, owner)
            result["container_id"] = pinned
            if created.returncode:
                message = "Packaged container create failed"
                raise NativeError(message)  # noqa: TRY301 - report failed create after pin.
            _admit_packaged_system_policy(inspected.stdout)
            checked = command(["start", "--attach", pinned])
            copied = command(["cp", pinned + ":/home/retro/.native-evidence/.", "-"])
            original = getattr(self.processes, "last_exchange", None)
            if copied.returncode or not isinstance(original, Exchange):
                message = "Installed system evidence copy/original bytes unavailable"
                raise NativeError(message)  # noqa: TRY301 - retain refusal before owned cleanup.
            self._retain_archive(original.stdout, artifacts)
            observed = record(json.loads(checked.stdout))
            probe = record(
                json.loads(read_private_artifact(artifacts.path / "system-probe.json"))
            )
            if checked.returncode == 0 and observed.get("status") == "passed":
                definition = installed_definition(identifier)
                selection = ImageSelection.from_record(record(probe.get("selection")))
                admit_manifest_case(
                    value=record(
                        json.loads(
                            read_private_artifact(
                                artifacts.path / "integration-manifest.json"
                            )
                        )
                    ),
                    definition=definition,
                    selection=selection,
                )
                validate_system_probe(
                    definition=definition,
                    row={"behavior": "passed", "selection": probe.get("selection")},
                    probe=probe,
                    directory=artifacts.path,
                )
                result.update(status="passed")
        except ProcessCleanupError as error:
            process_cleanup_complete = False
            result.update(
                failure="owned-docker-process-cleanup-unresolved",
                owned_process_group=error.group,
            )
        except (
            NativeError,
            OSError,
            ValueError,
            TypeError,
            tarfile.TarError,
            subprocess.SubprocessError,
        ) as error:
            private_operations.append(failure_record("packaged-system-case", error))
            result["failure"] = "packaged-check-failed"
        finally:
            result["cleanup_complete"] = self._cleanup(
                command,
                name=name,
                owner=owner,
                creation_completed=create_completed,
                result=result,
            )
            result["cleanup_complete"] = (
                result["cleanup_complete"] is True and process_cleanup_complete
            )
            if result["cleanup_complete"] is not True:
                result["status"] = "failed"
            artifacts.put(
                "packaged-case.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
            artifacts.put(
                "packaged-private.json",
                json.dumps({"operations": private_operations}, sort_keys=True).encode()
                + b"\n",
            )
        return result

    @staticmethod
    def _retain_archive(payload: bytes, artifacts: Artifacts) -> None:
        """Publish fixed bounded regular members without extracting paths."""
        retained: set[str] = set()
        required = {
            "integration-manifest.json",
            "system-probe.json",
            "system-operations.json",
            "system-progress.jsonl",
        }
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            for member in archive:
                name = Path(member.name).as_posix().removeprefix("./")
                if name not in required:
                    continue
                if (
                    name in retained
                    or not member.isfile()
                    or member.size > 16 * 1024 * 1024
                ):
                    message = "Unsafe, duplicate or oversized installed system artifact"
                    raise NativeError(message)
                stream = archive.extractfile(member)
                if stream is None:
                    message = "Installed system artifact content unavailable"
                    raise NativeError(message)
                with stream:
                    artifacts.put_relative(name, stream.read(member.size + 1))
                retained.add(name)
        if retained != required:
            message = "Required installed system artifacts absent"
            raise NativeError(message)

    def _cleanup(
        self,
        command: Callable[[list[str]], subprocess.CompletedProcess[str]],
        *,
        name: str,
        owner: str,
        creation_completed: bool,
        result: dict[str, object],
    ) -> bool:
        """Remove only positively owned state and independently observe its absence."""
        pinned = str(result["container_id"]) if "container_id" in result else None
        try:
            if pinned is None:
                recovered = command(["container", "inspect", name])
                if recovered.returncode == 0:
                    pinned = _owned_container(recovered.stdout, self.image, owner)
                    result["container_id"] = pinned
                else:
                    absent = command(
                        [
                            "container",
                            "ls",
                            "--all",
                            "--filter",
                            "name=^/" + name + "$",
                            "--format",
                            "{{.ID}}",
                        ]
                    )
                    return (
                        creation_completed
                        and absent.returncode == 0
                        and not absent.stdout.strip()
                    )
            removed = command(["rm", "--force", pinned])
            absent = command(
                [
                    "container",
                    "ls",
                    "--all",
                    "--no-trunc",
                    "--filter",
                    "id=" + pinned,
                    "--format",
                    "{{.ID}}",
                ]
            )
        except ProcessCleanupError as error:
            result["owned_process_group"] = error.group
            return False
        except (NativeError, OSError, ValueError, subprocess.SubprocessError):
            return False
        return (
            removed.returncode == 0
            and absent.returncode == 0
            and not absent.stdout.strip()
        )
