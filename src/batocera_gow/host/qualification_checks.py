"""Qualification measurement and owned exact-candidate process boundaries."""

import base64
import importlib.util
import json
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack, suppress
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Protocol

from batocera_gow.host.common import docker_command
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_matrix import PARENT_INPUT_CASES, validate_stock_game_stop
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.host.parent_input_remote import (
    PARENT_PRODUCER_IMAGE,
    validate_resources,
)


class ParentInputTarget(Protocol):
    """Borrow only the selected native resources needed by the parent fixture."""

    @property
    def render_node(self) -> str:
        """Return the authorized render device path."""
        ...

    @property
    def host_root(self) -> str:
        """Return the authorized installed native resource root."""
        ...

    @property
    def wolf_container(self) -> str:
        """Return the existing native Wolf container identity."""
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


def _status(control: socket.socket, *, peek: bool = False) -> dict[str, object]:
    """Read one bounded private supervisor packet, independently of target output."""
    try:
        return record(json.loads(control.recv(4096, socket.MSG_PEEK if peek else 0)))
    except (OSError, ValueError, NativeError):
        return {}


def _communicate(
    child: subprocess.Popen[bytes],
    control: socket.socket,
    timeout: float,
) -> tuple[bytes, bytes]:
    """Communicate normally; detect explicit unresolved cleanup without waiting out."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            return child.communicate(
                timeout=max(0, min(0.1, deadline - time.monotonic()))
            )
        except subprocess.TimeoutExpired:
            if select.select([control], [], [], 0)[0] and (
                _status(control, peek=True).get("cleanup_complete") is not True
            ):
                raise ProcessCleanupError(child.pid) from None
            if time.monotonic() >= deadline:
                raise


class SystemProcesses:
    """Execute finite children without shell expansion or raw diagnostics."""

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout: float,
        data: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run under a private subreaper, proving every owned descendant reaped."""
        control, inherited = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        with control, inherited, ExitStack() as resources:
            request = None
            if data is not None:
                # An anonymous input file delivers finite bytes without pipe
                # backpressure across the control channel's communication polls.
                request = resources.enter_context(tempfile.TemporaryFile())
                request.write(data.encode())
                request.seek(0)
            child = subprocess.Popen(  # noqa: S603 - checked host helper, trusted argv.
                [
                    sys.executable,
                    "-m",
                    "batocera_gow.host.qualification_process",
                    str(inherited.fileno()),
                    *command,
                ],
                cwd=cwd,
                env=environment,
                start_new_session=True,
                pass_fds=(inherited.fileno(),),
                stdin=request if request is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                umask=0o077,
            )
            inherited.close()
            outcome: dict[str, object] = {}
            try:
                stdout, stderr = _communicate(
                    child=child, control=control, timeout=timeout
                )
            except subprocess.TimeoutExpired as error:
                raise subprocess.TimeoutExpired(
                    command, timeout, output=error.output, stderr=error.stderr
                ) from None
            finally:
                # EOF requests cleanup even if interruption preceded helper startup.
                with suppress(OSError):
                    control.shutdown(socket.SHUT_WR)
                try:
                    child.wait(timeout=5)
                    if select.select([control], [], [], 0)[0]:
                        outcome = _status(control)
                except (OSError, subprocess.SubprocessError):
                    pass
                for stream in (child.stdin, child.stdout, child.stderr):
                    if stream is not None:
                        stream.close()
                if outcome.get("cleanup_complete") is not True:
                    raise ProcessCleanupError(child.pid)
            errno = outcome.get("errno")
            if isinstance(errno, int):
                raise OSError(errno, "Owned local command could not start")
            returncode = outcome.get("returncode")
            if not isinstance(returncode, int) or child.returncode != 0:
                raise ProcessCleanupError(child.pid)
            return subprocess.CompletedProcess(
                command,
                returncode,
                stdout.decode(errors="replace"),
                stderr.decode(errors="replace"),
            )


class LocalChecks:
    """Run the full configured selection and the canonical independent line gate."""

    def __init__(
        self, root: Path, processes: Processes, environment: Mapping[str, str]
    ) -> None:
        """Borrow one settings snapshot and process boundary, never synchronize uv."""
        self.root: Path = root
        self.processes: Processes = processes
        self.environment: dict[str, str] = dict(environment)

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Use fresh isolated measurement files; preserve historical root reports."""
        measurement = artifacts.path / "measurement"
        measurement.mkdir(mode=0o700)
        # A parent coverage session must not inject historical/root measurement.
        environment = {
            key: value
            for key, value in self.environment.items()
            if not key.startswith(("COVERAGE_", "COV_CORE_"))
        }
        environment.update(
            COVERAGE_FILE=str(measurement / ".coverage"), UV_PYTHON_DOWNLOADS="never"
        )
        environment.pop("PYTEST_ADDOPTS", None)
        result: dict[str, object] = {
            "status": "failed",
            "evidence_directory": "measurement",
            "cleanup_complete": True,
            "pytest": {"status": "not-run"},
            "line_gate": {"status": "not-run"},
        }
        active = "pytest"
        result[active] = {"status": "running"}
        try:
            suite = self.processes.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "--coverage-evidence-dir=" + str(measurement),
                    "--cov-report=json:" + str(measurement / "coverage.json"),
                    "--cov-report=term:skip-covered",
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
            active = "line_gate"
            result[active] = {"status": "running"}
            gate = self.processes.run(
                [
                    sys.executable,
                    str(self.root / "scripts/check_python_coverage.py"),
                    "--report",
                    str(measurement / "coverage.json"),
                    "--receipt",
                    str(measurement / "coverage-run.json"),
                    "--data",
                    str(measurement / ".coverage"),
                ],
                cwd=self.root,
                environment=environment,
                timeout=120,
            )
            result["line_gate"] = {
                "status": "passed" if gate.returncode == 0 else "failed",
                "exit_code": gate.returncode,
            }
            if gate.returncode:
                return result
            result.update(
                status="passed",
                evidence={
                    name: record(
                        json.loads((measurement / name).read_text(encoding="utf-8"))
                    )
                    for name in ("coverage.json", "coverage-run.json")
                },
            )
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
        finally:
            # Child-created evidence must remain private even after failed pytest.
            for path in measurement.rglob("*"):
                if path.is_file() and not path.is_symlink():
                    path.chmod(0o600)
                elif path.is_dir() and not path.is_symlink():
                    path.chmod(0o700)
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


def parent_input_evidence(
    directory: Path, *, image: str, build_id: str, exit_code: int
) -> dict[str, object]:
    """Reduce actual pytest XML and independently retained candidate/cleanup bytes.

    The returned raw-evidence map is compared again during retained review.
    Missing, skipped, duplicate and unexpected test identities never qualify.
    """
    raw: dict[str, object] = {}
    xml = read_private_artifact(directory / "parent-input.xml")
    raw["parent-input.xml"] = xml.decode()
    cases = parent_test_cases(xml)
    names = [row["name"] for row in cases]
    exact = len(names) == len(PARENT_INPUT_CASES) and set(names) == set(
        PARENT_INPUT_CASES
    )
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
        if name in candidates or name not in PARENT_INPUT_CASES:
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
            and candidate.get("source_overlay") is False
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
            resources_complete = resource_ok and resources_complete
    complete = set(candidates) == set(PARENT_INPUT_CASES)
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
        "normal_candidate": normal,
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


def validate_parent_input_binding(
    session_path: Path,
    session: Mapping[str, object],
    *,
    image: str,
    build_id: str,
) -> dict[str, object]:
    """Bind the session's parent outcome to original raw process/candidate evidence."""
    reports = record(session.get("reports"))
    binding = record(record(session.get("report_evidence")).get("parent-input"))
    relative = Path(str(binding.get("path", "")))
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        message = "Invalid retained parent-input reference"
        raise NativeError(message)
    path = session_path.parent / relative
    if path.is_symlink() or not path.resolve().is_relative_to(
        session_path.parent.resolve()
    ):
        message = "Retained parent-input evidence escapes its session"
        raise NativeError(message)
    observed = retained_parent_input(path, image=image, build_id=build_id)
    if observed != reports.get("parent-input"):
        message = "Retained parent-input session outcome changed"
        raise NativeError(message)
    return observed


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

    def __post_init__(self) -> None:
        """Snapshot borrowed process settings before any fixture allocation."""
        self.environment = dict(self.environment)

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Execute automatically without accepting overlay or pytest-selection input."""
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
                        PARENT_SUITE,
                    ],
                    cwd=self.root,
                    environment=environment,
                    timeout=600,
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
            )
        except ProcessCleanupError as error:
            result.update(
                failure="owned-local-process-cleanup-unresolved",
                owned_process_group=error.group,
            )
        except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
            result["failure"] = type(error).__name__
        finally:
            self._privatize(artifacts.path)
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

    def _remote_run(self, artifacts: Artifacts) -> int:
        """Reuse authorized SSH and the remote Docker daemon, never local GPU state."""
        if self.remote is None or self.native is None:
            message = "Parent-input remote configuration missing"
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
                        "/var/tmp/gow-parent-input-" + owner + "-"  # noqa: S108 - diagnostic of exclusive mkdtemp root, not allocation.
                    ),
                    "runner_name": "gow-parent-pytest-" + owner,
                }
            ).encode()
            + b"\n",
        )
        response = self.remote.request(
            {
                "owner": owner,
                "image": self.image,
                "build_id": self.build_id,
                "required_cases": len(PARENT_INPUT_CASES),
                "render_node": self.native.render_node,
                "host_root": self.native.host_root,
                "wolf_container": self.native.wolf_container,
                "files": self._driver_files(),
            },
            timeout=900,
        )
        files = record(response.get("files"))
        if len(files) > MAX_PARENT_FILES:
            message = "Parent-input evidence exceeds bound"
            raise NativeError(message)
        total = 0
        for name, encoded in files.items():
            relative = Path(name)
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or not relative.parts
                or relative.as_posix() != name
                or not isinstance(encoded, str)
            ):
                message = "Invalid remote parent-input evidence path"
                raise NativeError(message)
            data = base64.b64decode(encoded, validate=True)
            total += len(data)
            if total > 64 * 1024**2:
                message = "Parent-input evidence exceeds bound"
                raise NativeError(message)
            target = artifacts.path / relative
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                message = "Duplicate remote parent-input evidence"
                raise NativeError(message)
            with target.open("xb") as stream:
                stream.write(data)
            target.chmod(0o600)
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
        code = response.get("exit_code")
        if type(code) is not int or not isinstance(code, int):
            message = "Remote parent-input process outcome missing"
            raise NativeError(message)
        return code

    @staticmethod
    def _privatize(directory: Path) -> None:
        """Restore private evidence permissions without traversing symbolic links."""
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


class PackagedChecks:
    """Own one networkless disposable container pinned to the selected image."""

    def __init__(
        self,
        image: str,
        docker: Sequence[str],
        processes: Processes,
        environment: Mapping[str, str],
    ) -> None:
        """Borrow trusted Docker argv, immutable image and the invocation snapshot."""
        self.image: str = image
        self.docker: tuple[str, ...] = tuple(docker)
        self.processes: Processes = processes
        self.environment: dict[str, str] = dict(environment)

    def run(self, artifacts: Artifacts) -> dict[str, object]:
        """Create, inspect, execute checked stdin source, then verify owned absence."""
        owner = uuid.uuid4().hex
        name = "batocera-gow-qualify-" + owner
        result: dict[str, object] = {
            "status": "failed",
            "image": self.image,
            "cleanup_complete": False,
            "evidence": "packaged-check.json",
            "owner": owner,
            "container_name": name,
        }
        pinned: str | None = None
        create_completed = False
        process_cleanup_complete = True

        def command(
            arguments: list[str], data: str | None = None
        ) -> subprocess.CompletedProcess[str]:
            return self.processes.run(
                [*self.docker, *arguments],
                cwd=artifacts.path,
                environment=self.environment,
                timeout=120,
                data=data,
            )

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
                    "--interactive",
                    "--workdir",
                    "/opt/gow-full-x86",
                    "--entrypoint",
                    "python3",
                    self.image,
                    "-",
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
            source = (
                files("batocera_gow.host")
                .joinpath("packaged_check.py")
                .read_text(encoding="utf-8")
            )
            checked = command(["start", "--attach", "--interactive", pinned], source)
            observed = record(json.loads(checked.stdout))
            if checked.returncode == 0 and observed.get("status") == "passed":
                result.update(status="passed", checks=observed)
        except ProcessCleanupError as error:
            process_cleanup_complete = False
            result.update(
                failure="owned-docker-process-cleanup-unresolved",
                owned_process_group=error.group,
            )
        except (NativeError, OSError, ValueError, subprocess.SubprocessError):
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
                "packaged-check.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
        return result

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
