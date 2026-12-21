"""Exercise qualification barriers through actual local and native consumers."""

import json
import os
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import uuid
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

from batocera_gow.host import native_preparation, native_remote, qualify
from batocera_gow.host.integration_report import (
    read_bound_case_report,
    validate_saved_run,
)
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages
from batocera_gow.host.native_integration import Coordinator
from batocera_gow.host.native_matrix import (
    aggregate_regression,
    parent_input_complete,
    validate_mrboom_evidence,
)
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.host.packaged_check import STARTUP_CASES
from batocera_gow.host.qualification import Qualification, preservation_evidence
from batocera_gow.host.qualification_checks import (
    LocalChecks,
    PackagedChecks,
    SystemProcesses,
    retained_parent_input,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime import integration_cases
from batocera_gow.runtime.media_catalog import emulator_cases
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.mrboom_host_fixtures import (
    STOCK_CONTENT,
    legacy_mrboom_probe,
    mrboom_probe,
)
from tests.integration.local.test_native_integration import (
    FakeClock,
    FixtureTransport,
    World,
    matrix_config,
)
from tests.integration.local.test_native_transfer import (
    Images,
    SessionWorld,
    Target,
    completed_native_receivers,
    native_receiver_config,
)
from tests.integration.local.test_parent_input_gate import (
    ParentProcessTransport,
    completed_parent_gate,
    parent_gate_checks,
)

ROOT = Path(__file__).resolve().parents[3]
EXECUTABLE_FIXTURES = Path(__file__).with_name("qualification_executable_fixtures")


@pytest.mark.parametrize("completion", ["normal", "timeout", "interruption"])
@pytest.mark.parametrize("child_signal", ["default", "ignored"])
def test_fast_intermediate_exit_cannot_leak_detached_descendants(
    tmp_path: Path, completion: str, child_signal: str
) -> None:
    """Use a separate subreaper guardian so even a regressed owner cannot orphan."""
    marker = tmp_path / "started.json"
    target = tmp_path / "target.py"
    shutil.copyfile(EXECUTABLE_FIXTURES / "detached_target.py", target)
    target.chmod(0o600)
    guardian = tmp_path / "guardian.py"
    shutil.copyfile(EXECUTABLE_FIXTURES / "guardian.py", guardian)
    guardian.chmod(0o600)
    output = tmp_path / "guardian.json"
    errors = tmp_path / "guardian-errors"
    pid = os.posix_spawn(
        sys.executable,
        [
            sys.executable,
            str(guardian),
            str(target),
            str(marker),
            completion,
            child_signal,
            str(EXECUTABLE_FIXTURES / "guard_idle.py"),
        ],
        os.environ,
        setsid=True,
        file_actions=[
            (os.POSIX_SPAWN_OPEN, 1, str(output), os.O_WRONLY | os.O_CREAT, 0o600),
            (os.POSIX_SPAWN_OPEN, 2, str(errors), os.O_WRONLY | os.O_CREAT, 0o600),
        ],
    )
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 0, errors.read_text(encoding="utf-8")
    observed = json.loads(output.read_bytes())
    assert observed["outcome"] == (
        "returned-23" if completion == "normal" else completion
    )
    assert observed["owned_processes_absent"] is True
    assert observed["unrelated_guard_survived"] is True
    assert observed["guardian_children_remaining"] == []


@pytest.mark.parametrize("exit_code", [37, -signal.SIGTERM])
def test_owned_supervision_preserves_command_io_settings_and_exit(
    tmp_path: Path, exit_code: int
) -> None:
    """The private status channel must not consume stdin or mix with target output."""
    environment = dict(os.environ, EXPECTED_DIRECTORY=str(tmp_path))
    result = SystemProcesses().run(
        [sys.executable, str(EXECUTABLE_FIXTURES / "command_io.py"), str(exit_code)],
        cwd=tmp_path,
        environment=environment,
        timeout=3,
        data="private stdin\n",
    )
    assert result.returncode == exit_code
    assert result.stdout == "out\ufffd\n"
    assert result.stderr == "err\ufffd\n"


def test_owned_supervision_delivers_large_input_after_blocked_reader(
    tmp_path: Path,
) -> None:
    """A first communication timeout must not strand the remaining stdin bytes."""
    payload = "start:" + "á" * (1024 * 1024) + ":end"
    data = json.dumps({"payload": payload, "sequence": [0, 17, 31]}, ensure_ascii=False)
    endpoint = tmp_path / "reader-gate"
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(endpoint))
        listener.listen(1)
        listener.settimeout(5)
        with ThreadPoolExecutor(max_workers=1) as executor:
            result = executor.submit(
                SystemProcesses().run,
                command=[
                    sys.executable,
                    str(EXECUTABLE_FIXTURES / "blocked_reader.py"),
                    str(endpoint),
                ],
                cwd=tmp_path,
                environment=os.environ,
                timeout=3,
                data=data,
            )
            connection, _address = listener.accept()
            with connection:
                ready = json.loads(connection.recv(4096))
                capacity = ready["pipe_capacity"]
                if capacity is not None:
                    assert len(data.encode()) > capacity
                # Readable stdin proves delivery has begun. Keep its reader
                # gated across the owner's first 100 ms communication interval.
                assert not select.select([connection], [], [], 0.25)[0]
                assert not result.done()
                connection.sendall(b"read-input")
            completed = result.result(timeout=8)
    assert completed.returncode == 0
    assert completed.stderr == ""
    assert json.loads(completed.stdout) == {
        "characters": 1024 * 1024 + 10,
        "prefix": "start:",
        "suffix": ":end",
        "sequence": [0, 17, 31],
    }
    with pytest.raises(ProcessLookupError):
        os.kill(ready["pid"], 0)


def test_owned_command_restores_exec_signal_defaults(tmp_path: Path) -> None:
    """An external shell must not inherit Python's ignored broken-pipe signal."""
    shell = shutil.which("sh")
    assert shell is not None
    result = SystemProcesses().run(
        [shell, "-c", "kill -PIPE $$; exit 37"],
        cwd=tmp_path,
        environment=os.environ,
        timeout=3,
    )
    assert result.returncode == -signal.SIGPIPE


def test_unstartable_owned_command_has_fixed_private_error(tmp_path: Path) -> None:
    """Failure to exec cannot echo private argv and still preserves OS error type."""
    with pytest.raises(FileNotFoundError, match="Owned local command could not start"):
        SystemProcesses().run(
            [str(tmp_path / "private-missing-command")],
            cwd=tmp_path,
            environment=os.environ,
            timeout=3,
        )


def checkout_tree(tmp_path: Path) -> tuple[BuildSnapshot, Path, Path]:
    """Build small actual inputs with independently retained inventory evidence."""
    root = tmp_path / "checkout"
    for relative in (
        "src/batocera_gow/runtime",
        "build-assets/runtime",
        "tests/assets/input",
    ):
        (root / relative).mkdir(parents=True)
    media = root / "tests/assets/media"
    media.mkdir()
    for name in (
        "stock-es_systems-v43.1.cfg",
        "stock-es_systems-v44.cfg",
        "cases.json",
    ):
        shutil.copyfile(ROOT / "tests/assets/media" / name, media / name)
    (root / "uv.lock").write_text("fixture", encoding="utf-8")
    (root / "src/batocera_gow/__init__.py").touch()
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application.py", root / "src/batocera_gow/application.py"
    )
    (root / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths=["tests/safe"]\n'
        'filterwarnings=["error"]\n',
        encoding="utf-8",
    )
    (root / "tests/safe").mkdir()
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application_checks.py",
        root / "tests/safe/test_application.py",
    )
    stage = root / "output/runtime"
    stage.mkdir(parents=True)
    stock = root / "output/stock-manifest.json"
    stock.write_text(
        '{"schema":1,"entries":{"/stock":{"type":"file"}}}', encoding="utf-8"
    )
    report = root / "output/verification-fixture/inventory-verification.json"
    report.parent.mkdir()
    report.write_text(
        '{"verified_stock_paths":112729,"added_paths":21786}', encoding="utf-8"
    )
    build_id = "f" * 32
    image = "sha256:" + "a" * 64
    manifest = root / "output/build.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": 2,
                "build_id": build_id,
                "source_kind": "worktree",
                "status": "success",
                "inventory_verified": True,
                "release": "43.1",
                "cpu_variant": "generic",
                "display_backend": "xwayland-openbox",
                "local_image": (
                    "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
                    + build_id
                ),
                "image_id": image,
                "adapter_revision": "worktree",
                "input_sha256": "c" * 64,
                "preservation": {
                    "schema": 2,
                    "image": image,
                    "build_id": build_id,
                    "stock": "stock-manifest.json",
                    "report": "verification-fixture/inventory-verification.json",
                    "result": {"verified_stock_paths": 112729, "added_paths": 21786},
                },
            }
        ),
        encoding="utf-8",
    )
    return (
        BuildSnapshot.verify(root, manifest, stage, Images(build_id)),
        manifest,
        stock,
    )


@pytest.fixture
def checkout(tmp_path: Path) -> tuple[BuildSnapshot, Path, Path]:
    """Provide the same owned checkout construction to qualification tests."""
    return checkout_tree(tmp_path)


@pytest.mark.parametrize(
    "damage",
    [
        "legacy",
        "image",
        "build-id",
        "result",
        "report",
        "stock-path",
        "diagnostic",
        "escape",
    ],
)
def test_preservation_requires_actual_normal_image_bound_bytes(
    checkout: tuple[BuildSnapshot, Path, Path],
    damage: str,
) -> None:
    """A success flag, stale report or diagnostic result cannot become reuse proof."""
    snapshot, manifest, stock = checkout
    document = json.loads(manifest.read_bytes())
    if damage == "legacy":
        del document["preservation"]
    elif damage == "image":
        document["preservation"]["image"] = "sha256:" + "e" * 64
    elif damage == "build-id":
        document["preservation"]["build_id"] = "0" * 32
    elif damage == "result":
        document["preservation"]["result"]["added_paths"] = -1
    elif damage == "report":
        (
            manifest.parent / "verification-fixture/inventory-verification.json"
        ).write_bytes(b"{}")
    elif damage == "stock-path":
        document["preservation"]["stock"] = "../stock-manifest.json"
    elif damage == "diagnostic":
        document["diagnostic_only"] = True
    else:
        document["preservation"]["report"] = "../inventory.json"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises((NativeError, OSError)):
        preservation_evidence(snapshot, manifest, stock)


def test_preservation_reuses_selected_build_after_worktree_edits(
    checkout: tuple[BuildSnapshot, Path, Path],
) -> None:
    """Later source edits and JSON formatting do not invalidate build results."""
    snapshot, manifest, stock = checkout
    retained = preservation_evidence(snapshot, manifest, stock)
    (snapshot.root / "uv.lock").write_text("later source edit", encoding="utf-8")
    report = manifest.parent / "verification-fixture/inventory-verification.json"
    report.write_text(
        json.dumps(json.loads(report.read_bytes()), indent=2), encoding="utf-8"
    )
    stock.write_text(
        json.dumps(json.loads(stock.read_bytes()), indent=2), encoding="utf-8"
    )
    assert preservation_evidence(snapshot, manifest, stock) == retained
    assert retained["build_id"] == snapshot.build_id


@pytest.mark.parametrize("authorization", ["missing", "wrong-target", "wrong-root"])
def test_installed_consumer_refuses_permission_before_docker_or_ssh(
    tmp_path: Path,
    authorization: str,
) -> None:
    """Configured target knowledge cannot grant effects, even with selected dotenv."""
    marker = tmp_path / "contacted"
    executable = tmp_path / "must-not-run"
    executable.write_text(
        '#!/bin/sh\ntouch "' + str(marker) + '"\nexit 99\n', encoding="utf-8"
    )
    executable.chmod(0o700)
    settings = tmp_path / "settings.env"
    settings.write_text(
        "BATOCERA_GOW_SSH_TARGET=wolf-test\nBATOCERA_GOW_HOST_ROOT=/etc/wolf\n"
        "DOCKER=" + str(executable) + "\n",
        encoding="utf-8",
    )
    arguments = (
        []
        if authorization == "missing"
        else [
            "--authorize-native",
            "--native-authorized-target",
            "different" if authorization == "wrong-target" else "wolf-test",
            "--native-authorized-root",
            "/different" if authorization == "wrong-root" else "/etc/wolf",
        ]
    )
    result = subprocess.run(  # noqa: S603 - actual installed module with owned fixture data.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.qualify",
            "--env-file",
            str(settings),
            *arguments,
        ],
        env={**os.environ, "PATH": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 1
    assert not marker.exists()
    assert "wolf-test" not in result.stderr
    assert str(tmp_path) not in result.stderr


def test_command_rejects_conflicting_image_before_packaged_or_native(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
) -> None:
    """Use a real Docker process consumer and require an untouched remote boundary."""
    snapshot, manifest, stock = checkout
    observed = tmp_path / "docker-observation"
    executable = EXECUTABLE_FIXTURES / "docker_inspect.py"
    local = Images(snapshot.build_id).inspect(snapshot.image)
    response = tmp_path / "docker-response.json"
    response.write_text(json.dumps([local]), encoding="utf-8")
    output = tmp_path / "qualification"
    result = subprocess.run(  # noqa: S603 - installed consumer and owned external process fixture.
        [
            sys.executable,
            "-m",
            "batocera_gow.host.qualify",
            "--project-root",
            str(snapshot.root),
            "--build-manifest",
            str(manifest),
            "--stock-manifest",
            str(stock),
            "--runtime-root",
            str(snapshot.runtime),
            "--output",
            str(output),
            "--authorize-native",
            "--native-authorized-target",
            "wolf-test",
            "--native-authorized-root",
            "/etc/wolf",
            "--image",
            "sha256:" + "e" * 64,
        ],
        env={
            **os.environ,
            "DOCKER": shlex.join(
                [sys.executable, str(executable), str(observed), str(response)]
            ),
            "BATOCERA_GOW_SSH_TARGET": "wolf-test",
            "BATOCERA_GOW_HOST_ROOT": "/etc/wolf",
        },
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 1
    assert observed.exists()
    reports = list(output.glob("*/qualification-report.json"))
    assert len(reports) == 1
    aggregate = json.loads(reports[0].read_bytes())
    assert aggregate["full_qualification"] is False
    assert aggregate["phases"]["local"]["status"] == "not-run"
    assert aggregate["phases"]["packaged"]["status"] == "not-run"
    assert aggregate["phases"]["native"]["status"] == "not-run"
    assert str(tmp_path) not in reports[0].read_text(encoding="utf-8")


@pytest.mark.parametrize("optional_report", ["absent", "failed"])
def test_local_success_does_not_require_optional_measurement(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    optional_report: str,
) -> None:
    """Unexecuted lines and unavailable parent reporting cannot fail behavior."""
    snapshot, _, _ = checkout
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application_uncovered.py",
        snapshot.root / "src/batocera_gow/application.py",
    )
    if optional_report == "failed":
        (snapshot.root / "coverage.json").write_bytes(b"not a valid report")
        (snapshot.root / "coverage-run.json").write_bytes(b"not a valid receipt")
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    try:
        environment = {
            **os.environ,
            "COV_CORE_DATAFILE": str(snapshot.root / ".coverage"),
            "PYTEST_ADDOPTS": "--cov --cov-report=json:/missing/report.json",
            "COVERAGE_RCFILE": "/missing-parent-coverage-config",
        }
        result = LocalChecks(snapshot.root, SystemProcesses(), environment).run(
            artifacts
        )
        assert result["status"] == "passed"
        assert record(result["pytest"]) == {"status": "passed", "exit_code": 0}
        assert not (artifacts.path / "measurement").exists()
        if optional_report == "failed":
            assert (
                snapshot.root / "coverage.json"
            ).read_bytes() == b"not a valid report"
            assert (
                snapshot.root / "coverage-run.json"
            ).read_bytes() == b"not a valid receipt"
        else:
            assert not (snapshot.root / "coverage.json").exists()
        assert not (snapshot.root / ".coverage").exists()
    finally:
        artifacts.close()


class ContainerBoundary:
    """Model Docker state independently; execute local behavioral children for real."""

    def __init__(self, *, failure: str = "none", drift: Path | None = None) -> None:
        """Choose an external fault, never manufacture application/native outcomes."""
        self.system: SystemProcesses = SystemProcesses()
        self.failure: str = failure
        self.drift: Path | None = drift
        self.images = Images()
        self.created = 0
        self.container: dict[str, object] | None = None
        self.started: int = 0
        self.removed: int = 0
        self.case_identifier = ""
        self.packaged_phase_calls = 0

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout: float,
        data: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Interpret Docker state; execute other commands as real children."""
        if command[0] != "fixture-docker":
            return self.system.run(
                command, cwd=cwd, environment=environment, timeout=timeout, data=data
            )
        arguments = list(command[1:])
        code, output = 0, ""
        if arguments[:2] == ["image", "inspect"]:
            output = json.dumps([self.images.inspect(arguments[2])])
        elif arguments[0] == "create":
            self._create(arguments, command, timeout)
        elif arguments[:2] == ["container", "inspect"]:
            code, output = (
                (0, json.dumps([self.container])) if self.container else (1, "")
            )
        elif arguments[0] == "start":
            assert arguments[-1] == "d" * 64
            assert data is None
            self.started += 1
            if self.drift is not None:
                self.drift.write_text("changed during packaged phase", encoding="utf-8")
            # This is a Docker process response, not evidence of stock compatibility.
            code = 17 if self.failure == "check" else 0
            output = json.dumps({"status": "failed" if code else "passed"})
        elif arguments[0] == "cp":
            code = 19  # Missing installed artifacts are a real consumer failure.
        elif arguments[0] == "rm":
            code = self._remove(arguments)
        elif arguments[:2] == ["container", "ls"]:
            output = "d" * 64 if self.container else ""
        else:
            pytest.fail("Unexpected Docker operation")
        return subprocess.CompletedProcess(
            command, code, output, "private stderr must not persist"
        )

    def _remove(self, arguments: list[str]) -> int:
        """Keep owned Docker state when removal fails."""
        assert arguments[-1] == "d" * 64
        self.removed += 1
        if self.failure == "cleanup":
            return 1
        self.container = None
        return 0

    def _create(
        self, arguments: list[str], command: Sequence[str], timeout: float
    ) -> None:
        """Allocate independent state before a possible lost creation response."""
        self.created += 1
        assert arguments[arguments.index("--network") + 1] == "none"
        assert arguments[arguments.index("--pull") + 1] == "never"
        assert "sha256:" + "a" * 64 in arguments
        assert arguments[arguments.index("--entrypoint") + 1] == "/usr/bin/python3"
        assert "/opt/gow-full-x86/integration.py" in arguments
        assert any(
            arguments[index : index + 2] == ["--cap-add", "KILL"]
            for index in range(len(arguments) - 1)
        )
        self.case_identifier = arguments[arguments.index("run") + 1]
        assert "--mount" not in arguments
        assert "--volume" not in arguments
        owner = arguments[arguments.index("--label") + 1].split("=", 1)[1]
        self.container = {
            "Id": "d" * 64,
            "Image": "sha256:" + "a" * 64,
            "Config": {"Labels": {"io.gow.qualify.owner": owner}, "User": "0:0"},
            "HostConfig": {
                "NetworkMode": "none",
                "CapDrop": ["ALL"],
                "CapAdd": [
                    "CHOWN",
                    "DAC_OVERRIDE",
                    "FOWNER",
                    "SETUID",
                    "SETGID",
                    "KILL",
                ],
                "SecurityOpt": ["no-new-privileges"],
                "IpcMode": "private",
                "Memory": 4294967296,
                "MemorySwap": 4294967296,
                "NanoCpus": 2000000000,
                "PidsLimit": 512,
            },
        }
        if self.failure == "foreign":
            self.container["Config"] = {"Labels": {"io.gow.qualify.owner": "foreign"}}
        if self.failure == "late-create":
            self.container = None
            raise subprocess.TimeoutExpired(command, timeout)
        if self.failure == "lost-create":
            raise subprocess.TimeoutExpired(command, timeout)


@pytest.mark.parametrize(
    "failure", ["none", "check", "cleanup", "foreign", "lost-create", "late-create"]
)
def test_packaged_consumer_pins_owned_image_and_unwinds_partial_creation(
    tmp_path: Path,
    failure: str,
) -> None:
    """Preserve foreign state and remove owned state after a lost create response."""
    boundary = ContainerBoundary(failure=failure)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    try:
        result = PackagedChecks(
            "sha256:" + "a" * 64, ["fixture-docker"], boundary, {}
        ).run(artifacts)
        assert result["status"] == "failed"
        assert result["cleanup_complete"] is (
            failure not in ("cleanup", "foreign", "late-create")
        )
        attempts = (
            1
            if failure in ("cleanup", "foreign", "late-create")
            else len(STARTUP_CASES)
        )
        assert boundary.removed == (
            0 if failure in ("foreign", "late-create") else attempts
        )
        assert boundary.started == (
            0 if failure in ("foreign", "lost-create", "late-create") else attempts
        )
        cases = sequence(result["cases"])
        assert all(
            record(case)["owner"] and record(case)["container_name"] for case in cases
        )
        assert "private stderr" not in (
            artifacts.path / "packaged-check.json"
        ).read_text(encoding="utf-8")
    finally:
        artifacts.close()


def test_qualification_checks_refuse_before_creating_any_container(
    tmp_path: Path,
) -> None:
    """A stale native recipe blocks even the earlier local packaged checks."""
    boundary = ContainerBoundary()
    label = boundary.images.integration_label
    assert label is not None
    revisions = json.loads(label)
    revisions["cases"]["frontend/full"] = 1
    boundary.images.integration_label = json.dumps(revisions)
    with Artifacts(tmp_path / "results", uuid.uuid4().hex) as artifacts:
        result = PackagedChecks(
            image="sha256:" + "a" * 64,
            docker=["fixture-docker"],
            processes=boundary,
            environment={},
            selectors=("all",),
        ).run(artifacts)
        failure = json.loads(
            (artifacts.path / "packaged-preparation-private.json").read_bytes()
        )
    assert result["status"] == "failed"
    assert result["cases"] == []
    assert result["cleanup_complete"] is True
    assert "frontend/full" in failure["message"]
    assert boundary.created == 0
    assert boundary.container is None


def use_packaged_component_result(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the packaged phase only in orchestration/review tests.

    These tests exercise phase barriers, native reduction and review resumption,
    not Docker or installed system acceptance. Consumer tests above retain the
    real PackagedChecks.run and reject missing installed artifacts.
    """

    def run(checks: PackagedChecks, artifacts: Artifacts) -> dict[str, object]:
        boundary = checks.processes
        if not isinstance(boundary, ContainerBoundary):
            message = "Orchestration fixture needs its declared component boundary"
            raise TypeError(message)
        boundary.packaged_phase_calls += 1
        if boundary.drift is not None:
            boundary.drift.write_text("changed during packaged phase", encoding="utf-8")
        result: dict[str, object] = {
            "status": "failed" if boundary.failure == "check" else "passed",
            "image": checks.image,
            "cleanup_complete": True,
            "fixture_only": "packaged-component-result-not-installed-acceptance",
            "evidence": "packaged-check.json",
        }
        artifacts.put(
            "packaged-check.json", json.dumps(result, sort_keys=True).encode() + b"\n"
        )
        return result

    monkeypatch.setattr(PackagedChecks, "run", run)


class InterruptedWorld(SessionWorld):
    """Raise one interruption at the remote collection boundary after allocation."""

    def __init__(self) -> None:
        """Keep later cleanup observations available after the first interruption."""
        super().__init__()
        self.interrupted: bool = False

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Interrupt actual coordinator execution, not a mocked session result."""
        if value["action"] == "collect" and not self.interrupted:
            self.interrupted = True
            message = "private interruption detail"
            raise InterruptedError(message)
        return super().request(value, timeout)


def assert_phase_progress(
    phases: dict[str, object],
    boundary: ContainerBoundary,
    world: SessionWorld,
    failure: str,
) -> None:
    """Require the intended fault's phase, not an earlier accidental failure."""
    local = record(phases["local"])
    expected = {"local": ("failed", 1, 0)}.get(failure, ("passed", 0, 1))
    assert local["status"] == expected[0]
    assert record(local["pytest"])["exit_code"] == expected[1]
    assert boundary.packaged_phase_calls == expected[2]
    if failure in ("interrupted", "native-cleanup", "none", "worktree-edit"):
        assert record(phases["packaged"])["status"] == "passed"
        assert world.allocations
    if failure == "interrupted":
        assert isinstance(world, InterruptedWorld)
        assert world.interrupted is True


def finite_case_inventory(
    monkeypatch: pytest.MonkeyPatch,
    *identifiers: str,
) -> None:
    """Bound workflow tests to unchanged maintained recipes, never passing rows."""
    definitions = tuple(
        next(case for case in MAINTAINED_CASES if case.id == name)
        for name in identifiers
    )
    monkeypatch.setattr(integration_cases, "CASES", definitions)


def selected44_checkout(
    checkout: tuple[BuildSnapshot, Path, Path],
) -> tuple[BuildSnapshot, Path, Path]:
    """Keep local and remote fixture image labels consistent with selected44."""
    snapshot, manifest, stock = checkout
    build = json.loads(manifest.read_bytes())
    build.update(
        **REVIEW_SELECTION.record(),
        local_image=(
            "batocera-gow-full-experiment:"
            + REVIEW_SELECTION.immutable_tag(snapshot.build_id)
        ),
    )
    manifest.write_bytes(json.dumps(build).encode())
    return (
        BuildSnapshot.verify(
            snapshot.root, manifest, snapshot.runtime, ReviewImages(snapshot.build_id)
        ),
        manifest,
        stock,
    )


def _assert_partial_native_inventory(
    native_result: dict[str, object],
    artifacts: Artifacts,
) -> None:
    """Keep unavailable backend cases explicit and distinct from acceptance."""
    assert native_result["full_regression_gate"] is False
    retained_path = artifacts.path / str(native_result["evidence"])
    retained = json.loads(retained_path.read_bytes())
    blocked = {
        row["case_id"] for row in retained["cases"] if row["status"] == "blocked"
    }
    assert blocked == {
        "nes/fceumm",
        "snes/snes9x",
        "megadrive/genesisplusgx",
        "atari2600/stella",
        "duckstation/opengl",
        "duckstation/vulkan",
        "xemu/stock",
    }
    assert all(
        row["behavior"] == "blocked"
        for row in retained["cases"]
        if row["case_id"] in blocked
    )


@pytest.mark.parametrize(
    "failure",
    ["local", "packaged", "worktree-edit", "interrupted", "native-cleanup", "none"],
)
def test_qualification_runs_real_local_gate_and_maintained_native_service(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Phase barriers and native no-media/cleanup survive one complete consumer flow."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = checkout
    finite_case_inventory(monkeypatch, *matrix_config().selectors)
    if failure == "local":
        shutil.copyfile(
            EXECUTABLE_FIXTURES / "application_failure.py",
            snapshot.root / "tests/safe/test_application.py",
        )
    boundary = ContainerBoundary(
        failure="check" if failure == "packaged" else "none",
        drift=snapshot.root / "uv.lock" if failure == "worktree-edit" else None,
    )
    world = InterruptedWorld() if failure == "interrupted" else SessionWorld()
    world.absent = True
    if failure == "native-cleanup":
        world.cleanup_failure_case = "frontend"
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            with NativeSession(
                snapshot,
                replace(matrix_config(), build_id=snapshot.build_id),
                FixtureTransport(world),
                Images(snapshot.build_id),
                owned,
            ) as session:
                yield session
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot,
            lambda: preservation_evidence(snapshot, manifest, stock),
            LocalChecks(snapshot.root, boundary, os.environ),
            PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native,
            artifacts=artifacts,
        ).run()
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
        phases = record(result["phases"])
        assert_phase_progress(phases, boundary, world, failure)
        if failure in ("local", "packaged"):
            assert record(phases["native"])["status"] == "not-run"
            assert world.allocations == []
        if failure == "local":
            assert record(phases["packaged"])["status"] == "not-run"
            assert boundary.started == 0
        if failure == "worktree-edit":
            assert result["build_id"] == snapshot.build_id
            assert "drift" not in result
        if failure == "native-cleanup":
            assert result["cleanup_complete"] is False
        if failure == "none":
            assert len(world.allocations) == len(world.removals) == 10
            _assert_partial_native_inventory(record(phases["native"]), artifacts)
        saved = (artifacts.path / "qualification-report.json").read_text(
            encoding="utf-8"
        )
        assert "private interruption detail" not in saved
        assert str(tmp_path) not in saved
        assert (artifacts.path.stat().st_mode & 0o777) == 0o700
        assert (
            (artifacts.path / "qualification-report.json").stat().st_mode & 0o777
        ) == 0o600
    finally:
        artifacts.close()


def test_qualification_reduces_legacy_rows_instead_of_carried_green_flags(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rewritten aggregate cannot qualify absent eight-phase or emulator proof."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = checkout
    finite_case_inventory(monkeypatch, *matrix_config().selectors)
    world = SessionWorld()
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    boundary = ContainerBoundary()

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            with NativeSession(
                snapshot,
                replace(matrix_config(), build_id=snapshot.build_id),
                FixtureTransport(world),
                Images(snapshot.build_id),
                owned,
            ) as session:
                yield session
            path = owned.path / "session-report.json"
            report = record(json.loads(path.read_bytes()))
            report.update(
                status="passed",
                full_regression_gate=True,
                cleanup_complete=True,
                evidence_complete=True,
            )
            report["cases"] = [
                {"name": "frontend", "status": "passed"},
                {"name": "receivers", "status": "passed"},
            ]
            path.write_text(json.dumps(report))
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, os.environ),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
        assert (
            record(record(result["phases"])["native"]).get("full_regression_gate")
            is not True
        )
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "fault",
    [
        "fail",
        "skip",
        "wrong-image",
        "wrong-build",
        "combined-missing",
        "combined-reflection",
    ],
)
def test_qualification_automatically_stops_on_actual_parent_input_failure(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """No frontend or emulator starts after real bad parent-regression input."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = selected44_checkout(checkout)
    base_configuration = native_receiver_config()
    finite_case_inventory(monkeypatch, "parent-input/" + REVIEW_PARENT, "frontend/full")
    boundary = ContainerBoundary()
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    world.reservation_target = ReviewTarget(present=True)
    configuration = replace(
        base_configuration,
        build_id=snapshot.build_id,
        project_root=snapshot.root,
        selectors=("all",),
    )
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    check = parent_gate_checks(
        tmp_path / "parent-suite",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault=fault,
        required_cases=(REVIEW_PARENT,),
        manifest=integration_cases.manifest_record(REVIEW_SELECTION),
    )
    check.remote = ParentProcessTransport(
        tmp_path, fault, manifest=integration_cases.manifest_record(REVIEW_SELECTION)
    )
    check.native = configuration

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            session = NativeSession(
                snapshot=snapshot,
                config=configuration,
                transport=FixtureTransport(world),
                images=ReviewImages(snapshot.build_id),
                artifacts=owned,
            )
            session.parent_input = check
            with session:
                yield session
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, os.environ),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        assert result["status"] == "failed"
        assert result["full_qualification"] is False
        native_phase = record(record(result["phases"])["native"])
        session_path = artifacts.path / str(native_phase["evidence"])
        retained = record(json.loads(session_path.read_bytes()))
        parent_id = "parent-input/" + REVIEW_PARENT
        path, parent_case = read_bound_case_report(
            root=session_path.parent,
            binding=record(record(retained["report_evidence"])[parent_id]),
            case_id=parent_id,
        )
        parent = record(
            json.loads((path.parent / "parent-input-report.json").read_bytes())
        )
        assert record(sequence(parent_case["cases"])[0])["status"] == "failed"
        assert parent["status"] == "failed"
        assert parent["exit_code"] == (1 if fault == "fail" else 0)
        assert [
            record(row)["case_id"]
            for row in sequence(retained["cases"])
            if record(row)["status"] != "not-run"
        ] == [parent_id]
        assert retained["full_regression_gate"] is False
        assert world.allocations == []
        assert retained["cleanup_complete"] is True
    finally:
        artifacts.close()


def test_native44_qualification_retains_combined_receivers_before_backend_refusal(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Complete receiver proof cannot qualify unavailable required backend inputs."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = selected44_checkout(checkout)
    finite_case_inventory(
        monkeypatch, "frontend/full", "transport/lifecycle", "nes/fceumm"
    )
    boundary = ContainerBoundary()

    class BackendPreflightRefusal(SessionWorld):
        """Refuse the later backend preflight after two genuine case cleanups."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "preflight" and self.removals == [
                "frontend",
                "receivers",
            ]:
                self.requests.append(value)
                message = "Selected backend media mount is unavailable"
                raise NativeError(message)
            return super().request(value, timeout)

    world = BackendPreflightRefusal(native=True, build_id=snapshot.build_id)
    world.reservation_target = ReviewTarget(present=True)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            session = NativeSession(
                snapshot=snapshot,
                config=replace(
                    native_receiver_config(),
                    build_id=snapshot.build_id,
                    project_root=snapshot.root,
                    selectors=("all",),
                ),
                transport=FixtureTransport(world),
                images=ReviewImages(snapshot.build_id),
                artifacts=owned,
            )
            with session:
                yield session
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, os.environ),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        phases = record(result["phases"])
        assert record(phases["local"])["status"] == "passed"
        assert record(phases["packaged"])["status"] == "passed"
        native_result = record(phases["native"])
        session_path = artifacts.path / str(native_result["evidence"])
        assert native_result["cleanup_complete"] is True
        assert native_result["failure"] == "invalid-native-aggregate"
        with pytest.raises(NativeError, match="incomplete or contradictory"):
            validate_saved_run(session_path)
        retained_session = record(json.loads(session_path.read_bytes()))
        bindings = record(retained_session["report_evidence"])
        _, receiver_report = read_bound_case_report(
            root=session_path.parent,
            binding=record(bindings["transport/lifecycle"]),
            case_id="transport/lifecycle",
        )
        receiver = record(sequence(receiver_report["cases"])[0])
        assert receiver["status"] == "passed"
        assert [
            record(row)["status"]
            for row in sequence(record(receiver["native_transport"])["checks"])
        ] == ["passed"] * 8
        assert [
            (record(row)["name"], record(row)["status"])
            for row in sequence(receiver_report["receiver_checks"])
        ] == [
            ("stock_combo_exit_held_and_pointer_reset", "passed"),
            ("stock_context_pointer_button", "passed"),
            ("context_switch_without_shortcut_leakage", "passed"),
            ("held_graceful_source_removal_and_recreation", "passed"),
            ("stock_command_once_per_stock_release", "passed"),
        ]
        assert world.allocations == world.removals == ["frontend", "receivers"]
        assert_backend_preflight_refusal(session_path, bindings)
        assert result["cleanup_complete"] is True
        assert native_result["full_regression_gate"] is False
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
    finally:
        artifacts.close()


def assert_backend_preflight_refusal(
    session_path: Path, bindings: dict[str, object]
) -> None:
    """Keep the original refusal distinct from earlier passed cases and cleanup."""
    _, failed = read_bound_case_report(
        root=session_path.parent,
        binding=record(bindings["nes/fceumm"]),
        case_id="nes/fceumm",
    )
    failed_case = record(sequence(failed["cases"])[0])
    assert failed_case["status"] == "failed"
    refusal = record(failed_case["original_failure"])
    assert refusal["operation"] == "preflight"
    assert refusal["message"] == "Selected backend media mount is unavailable"


REVIEW_SELECTION = ImageSelection("44", "v3", "stock-labwc")
REVIEW_PARENT = "test_parent_and_stock_gamepad_menu_exit_without_reflection[wayland]"
MAINTAINED_CASES = integration_cases.CASES
REVIEW_CASE_IDS = ("transport/lifecycle",)


class ReviewImages(Images):
    """Declare the selected44 fixture image independently of requested settings."""

    @override
    def inspect(self, image: str) -> dict[str, object]:
        observed = super().inspect(image)
        labels = record(record(observed["Config"])["Labels"])
        labels.update(
            {
                "org.opencontainers.image.version": "44",
                "io.gow.full-x86.cpu-variant": "v3",
                "io.gow.full-x86.display-backend": "stock-labwc",
            }
        )
        observed["Config"] = {**record(observed["Config"]), "Labels": labels}
        return observed


class ReviewTarget(Target):
    """Keep selected44 image inspection separate from disposable session effects."""

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "image_status":
            self.actions.append("image_status")
            return {
                "present": True,
                "image": "sha256:" + "a" * 64,
                "identity": native_remote.image_identity(
                    ReviewImages().inspect("sha256:" + "a" * 64)
                ),
            }
        return super().request(value, timeout)


class ReviewWorld(SessionWorld):
    """Use the maintained family producers in a finite selected44 workflow."""

    def __init__(self, inventory: dict[str, object], build_id: str) -> None:
        """Bind the selected build's inventory to the maintained case producers."""
        super().__init__(native=True, build_id=build_id)
        self.inventory = inventory
        self.reservation_target = ReviewTarget(present=True)

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        if value["action"] == "integrity":
            if self.current is None:
                message = "Integrity requires the already allocated case producer"
                raise AssertionError(message)
            result = self.current.request(value, timeout)
            result["inventory"] = self.inventory
            return result
        return super().request(value, timeout)


def qualification_session_path(original: Path) -> Path:
    """Follow the original qualification's current private native binding."""
    document = json.loads(original.read_bytes())
    return original.parent / str(document["phases"]["native"]["evidence"])


def retained_case_path(original: Path, identifier: str) -> Path:
    """Follow one whole current case origin without assuming a flat artifact tree."""
    path = qualification_session_path(original)
    session = json.loads(path.read_bytes())
    return path.parent / str(session["report_evidence"][identifier]["path"])


def review_resume_tree(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[BuildSnapshot, Path, Path, Path, dict[str, object]]:
    """Model resumption outcomes, never current native acceptance.

    Real qualification barriers, retention and promotion execute. Schema0
    component outcomes cannot pass the strict current native reader.
    """
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = selected44_checkout(checkout)
    base = native_receiver_config()
    finite_case_inventory(monkeypatch, *REVIEW_CASE_IDS)
    configuration = replace(
        base,
        image=snapshot.image,
        build_id=snapshot.build_id,
        project_root=snapshot.root,
        selectors=("all",),
    )
    world = ReviewWorld(configuration.inventory, snapshot.build_id)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "workflow", uuid.uuid4().hex)
    component = {
        "schema": 0,
        "fixture_only": True,
        "status": "visual review pending",
        "image": snapshot.image,
        "build_id": snapshot.build_id,
        **REVIEW_SELECTION.record(),
        "cleanup_complete": True,
        "evidence_complete": True,
        "acceptance_complete": False,
        "full_regression_gate": False,
    }
    artifacts.put("native-component.json", json.dumps(component).encode())
    artifacts.put(
        "review-component.json",
        json.dumps(
            {
                "schema": 0,
                "fixture_only": True,
                "original": "native-component.json",
                "outcome": "accepted-component",
                "not_native_evidence": True,
            }
        ).encode(),
    )
    reviewed = artifacts.path / "review-component.json"

    def run_component(_self: NativeSession, *selectors: str) -> dict[str, object]:
        assert selectors == ("all",)
        return dict(component)

    def native_component(_self: Qualification) -> dict[str, object]:
        return {**component, "evidence": "native-component.json"}

    def resume_component(  # noqa: PLR0913 - preserve NativeSession.resume_review's seven independent keyword bindings.
        *,
        snapshot: BuildSnapshot,
        session_path: Path,
        reviewed_paths: Sequence[Path],
        stock_manifest: Path,
        build_id: str,
        selection: ImageSelection,
        artifacts: Artifacts,
    ) -> dict[str, object]:
        assert snapshot.image == component["image"]
        assert build_id == component["build_id"]
        assert selection == REVIEW_SELECTION
        assert stock_manifest.is_file()
        assert tuple(reviewed_paths) == (reviewed,)
        result: dict[str, object] = {
            **component,
            "status": "passed",
            "acceptance_complete": True,
            "full_regression_gate": True,
            "original_session_path": str(session_path.resolve()),
            "review_resumption": "component-only-not-native-proof",
        }
        artifacts.put(
            "original-session-report.json", read_private_artifact(session_path)
        )
        artifacts.put("session-report.json", json.dumps(result).encode())
        return result

    monkeypatch.setattr(NativeSession, "run", run_component)
    monkeypatch.setattr(Qualification, "_native_evidence", native_component)
    monkeypatch.setattr(NativeSession, "resume_review", staticmethod(resume_component))

    @contextmanager
    def native() -> Iterator[NativeSession]:
        with (
            Artifacts(artifacts.path / "native", uuid.uuid4().hex) as owned,
            NativeSession(
                snapshot,
                configuration,
                FixtureTransport(world),
                ReviewImages(snapshot.build_id),
                owned,
            ) as session,
        ):
            yield session

    try:
        boundary = ContainerBoundary()
        result = Qualification(
            snapshot,
            lambda: preservation_evidence(snapshot, manifest, stock),
            LocalChecks(snapshot.root, boundary, os.environ),
            PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native,
            artifacts=artifacts,
        ).run()
        assert result["status"] == "visual review pending"
        assert result["full_qualification"] is False
        return (
            snapshot,
            artifacts.path / "qualification-report.json",
            reviewed,
            stock,
            preservation_evidence(snapshot, manifest, stock),
        )
    finally:
        artifacts.close()


@pytest.fixture
def review_resume_inputs(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[BuildSnapshot, Path, Path, Path, dict[str, object]]:
    """Provide retained review files through their actual construction owner."""
    return review_resume_tree(checkout, tmp_path, monkeypatch)


def test_review_resumes_qualification_without_replaying_any_phase(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Promote component outcomes without replay or native-proof forgery."""
    snapshot, original, _reviewed, _stock, _preservation = review_resume_inputs
    (snapshot.root / "uv.lock").write_text("later worktree edit", encoding="utf-8")
    before = {
        path: path.read_bytes() for path in original.parent.rglob("*") if path.is_file()
    }

    def no_replay(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Resumption must not execute any qualification phase")

    monkeypatch.setattr(NativeSession, "run", no_replay)
    monkeypatch.setattr(LocalChecks, "run", no_replay)
    monkeypatch.setattr(PackagedChecks, "run", no_replay)
    with Artifacts(tmp_path / "derived", uuid.uuid4().hex) as artifacts:
        result = resume_review_attempt(review_resume_inputs, artifacts)
        assert result["status"] == "passed"
        assert result["full_qualification"] is True
        assert result["review_resumption"] == "local-only-no-phase-replay"
        assert (
            artifacts.path / "original-qualification-report.json"
        ).read_bytes() == before[original]
        assert result["phase_evidence_origins"] == {
            **{
                name: str(original.parent.resolve())
                for name in ("preservation", "local", "packaged")
            },
            "native": str(artifacts.path.resolve()),
        }
        assert all(path.read_bytes() == data for path, data in before.items())
        derived = json.loads((artifacts.path / "session-report.json").read_bytes())
        assert derived["fixture_only"] is True
        assert derived["schema"] == 0
        with pytest.raises(NativeError, match="Unsupported"):
            validate_saved_run(artifacts.path / "session-report.json")


@pytest.mark.parametrize("damage", ["missing-case", "changed-inventory"])
def test_current_native_reader_never_admits_component_model_evidence(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    damage: str,
) -> None:
    """Orchestration component outputs are not versioned complete native cases."""
    _, original, _, _, _ = review_resume_inputs
    path = qualification_session_path(original)
    component = json.loads(path.read_bytes())
    component["cases"] = (
        [] if damage == "missing-case" else [{"case_id": "unknown", "status": "passed"}]
    )
    path.write_bytes(json.dumps(component).encode())
    with pytest.raises(NativeError, match="Unsupported"):
        validate_saved_run(path, require_all=True)


@pytest.mark.parametrize("damage", ["root-missing", "consumer-changed"])
def test_retained_native_transport_reopens_original_independent_bytes(
    tmp_path: Path,
    damage: str,
) -> None:
    """Strict admission is independent of the orchestration review component."""
    report, path = completed_native_receivers(
        tmp_path / "transport", native_receiver_config()
    )
    assert validate_saved_run(path)["status"] == "passed"
    row = record(sequence(report["cases"])[0])
    proof = record(row["native_transport"])
    directory = path.parent / str(row["artifact_directory"])
    target = directory / (
        str(record(proof["root"])["raw_path"])
        if damage == "root-missing"
        else "receivers-native-transport-consumers-raw.json"
    )
    assert target.is_file()
    if damage == "root-missing":
        target.unlink()
    else:
        target.write_bytes(b"{}")
    before = path.read_bytes()
    with pytest.raises(NativeError):
        validate_saved_run(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("damage", ["behavior", "cleanup", "contract", "probe"])
def test_retained_case_failure_cannot_be_repaired_by_carried_pass_status(
    tmp_path: Path,
    damage: str,
) -> None:
    """Reject altered original case proof despite a carried passing status."""
    report, path = completed_native_receivers(
        tmp_path / "transport", native_receiver_config()
    )
    assert validate_saved_run(path)["status"] == "passed"
    row = record(sequence(report["cases"])[0])
    if damage == "probe":
        files = record(record(row["evidence"])["files"])
        (
            path.parent
            / str(row["artifact_directory"])
            / str(files["transport-probe.json"])
        ).write_bytes(b"{}")
    else:
        if damage == "behavior":
            row["behavior"] = "failed"
        elif damage == "cleanup":
            row["cleanup"] = {**record(row["cleanup"]), "status": "failed"}
        else:
            row["contract_version"] = True
        report["cases"] = [row, *sequence(report["cases"])[1:]]
        path.write_bytes(json.dumps(report).encode())
    with pytest.raises(NativeError):
        validate_saved_run(path)


@pytest.mark.parametrize("failure", ["native-component", "local-phase"])
def test_review_keeps_unrelated_component_or_local_failures_blocking(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    failure: str,
) -> None:
    """Preserve unrelated native or local failures through review resumption."""
    _, original, _, _, _ = review_resume_inputs
    document = json.loads(original.read_bytes())
    if failure == "local-phase":
        document["phases"]["local"]["status"] = "failed"
        original.write_bytes(json.dumps(document).encode())
    else:
        path = qualification_session_path(original)
        component = json.loads(path.read_bytes())
        component["status"] = "failed"
        path.write_bytes(json.dumps(component).encode())
    with Artifacts(tmp_path / "derived", uuid.uuid4().hex) as artifacts:
        if failure == "native-component":
            with pytest.raises(NativeError):
                resume_review_attempt(review_resume_inputs, artifacts)
        else:
            result = resume_review_attempt(review_resume_inputs, artifacts)
            assert result["status"] == "failed"
            assert result["full_qualification"] is False


def test_installed_qualification_cli_resumes_review_without_phase_replay(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The actual command validates current build evidence without native consent."""
    snapshot, original, reviewed, review_stock, _ = review_resume_inputs
    build_path = snapshot.root / "output/build.json"
    stock_path = snapshot.root / "output/stock-manifest.json"
    stock_path.write_bytes(review_stock.read_bytes())
    build = json.loads(build_path.read_bytes())
    build.update(
        adapter_revision="worktree",
        local_image=(
            "batocera-gow-full-experiment:"
            + ImageSelection("44", "v3", "stock-labwc").immutable_tag(snapshot.build_id)
        ),
        **ImageSelection("44", "v3", "stock-labwc").record(),
    )
    build_path.write_bytes(json.dumps(build).encode())
    original_document = json.loads(original.read_bytes())
    original_document["phases"]["preservation"] = preservation_evidence(
        snapshot=snapshot,
        manifest=build_path,
        stock=stock_path,
    )
    original.write_bytes(json.dumps(original_document).encode())

    def inspected_image(_self: object, image: str) -> dict[str, object]:
        observed = Images(snapshot.build_id).inspect(image)
        labels = record(record(observed["Config"])["Labels"])
        labels.update(
            {
                "org.opencontainers.image.revision": "worktree",
                "org.opencontainers.image.version": "44",
                "io.gow.full-x86.cpu-variant": "v3",
                "io.gow.full-x86.display-backend": "stock-labwc",
            }
        )
        observed["Config"] = {**record(observed["Config"]), "Labels": labels}
        return observed

    def no_phase_replay(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Review resumption must not execute a local/packaged/native phase")

    monkeypatch.setattr(DockerImages, "inspect", inspected_image)
    monkeypatch.setattr(qualify, "open_native_session", no_phase_replay)
    monkeypatch.setattr(LocalChecks, "run", no_phase_replay)
    monkeypatch.setattr(PackagedChecks, "run", no_phase_replay)
    output = tmp_path / "cli-derived"
    assert (
        qualify.main(
            [
                "--project-root",
                str(snapshot.root),
                "--build-manifest",
                str(build_path),
                "--stock-manifest",
                str(stock_path),
                "--runtime-root",
                str(snapshot.runtime),
                "--output",
                str(output),
                "--resume-review",
                str(original),
                "--reviewed-native",
                str(reviewed),
            ]
        )
        == 0
    )
    reports = list(output.glob("*/qualification-report.json"))
    assert len(reports) == 1
    accepted = record(json.loads(reports[0].read_bytes()))
    assert accepted["full_qualification"] is True
    assert accepted["review_resumption"] == "local-only-no-phase-replay"


def resume_review_attempt(
    inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    artifacts: Artifacts,
) -> dict[str, object]:
    """Use the real local reducer with the fixture's independent current identity."""
    snapshot, original, reviewed, stock, preservation = inputs
    return Qualification.resume_review(
        snapshot=snapshot,
        report_path=original,
        reviewed_paths=(reviewed,),
        stock_manifest=stock,
        preservation=preservation,
        build_id=snapshot.build_id,
        selection=ImageSelection("44", "v3", "stock-labwc"),
        artifacts=artifacts,
    )


def test_review_rejects_chained_derived_qualification(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
) -> None:
    """Require an immutable qualification origin rather than a derived chain."""
    _, original, _, _, _ = review_resume_inputs
    document = json.loads(original.read_bytes())
    document["review_resumption"] = "local-only-no-phase-replay"
    original.write_bytes(json.dumps(document).encode())
    with Artifacts(tmp_path / "derived", uuid.uuid4().hex) as artifacts:
        with pytest.raises(NativeError):
            resume_review_attempt(review_resume_inputs, artifacts)
        assert not (artifacts.path / "qualification-report.json").exists()


@pytest.mark.parametrize(
    "damage",
    [
        "image",
        "build_id",
        "preservation",
        "failed-behavior",
        "missing-behavior",
        "missing-behavior-exit",
        "local-cleanup",
        "packaged-cleanup",
        "native-traversal",
        "native-absolute",
        "native-outcome",
    ],
)
def test_review_revalidates_original_qualification_phase_authorities(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    damage: str,
) -> None:
    """A valid visual review cannot replace any original build or phase authority."""
    _, original, reviewed, stock, _ = review_resume_inputs
    document = json.loads(original.read_bytes())
    if damage in ("image", "build_id"):
        document[damage] = "different"
    elif damage == "preservation":
        document["phases"]["preservation"]["image"] = "sha256:" + "9" * 64
    elif damage == "failed-behavior":
        document["phases"]["local"]["pytest"] = {"status": "failed", "exit_code": 1}
    elif damage == "missing-behavior":
        document["phases"]["local"].pop("pytest")
    elif damage == "missing-behavior-exit":
        document["phases"]["local"]["pytest"].pop("exit_code")
    elif damage == "local-cleanup":
        document["phases"]["local"]["cleanup_complete"] = False
    elif damage == "packaged-cleanup":
        document["phases"]["packaged"]["cleanup_complete"] = False
    else:
        native = document["phases"]["native"]
        if damage == "native-outcome":
            native["cleanup_complete"] = False
        else:
            native["evidence"] = (
                "../session-report.json"
                if damage == "native-traversal"
                else str(qualification_session_path(original))
            )
    original.write_bytes(json.dumps(document).encode())
    before = {path: path.read_bytes() for path in (original, reviewed, stock)}
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises(NativeError):
            resume_review_attempt(review_resume_inputs, artifacts)
        assert not (artifacts.path / "qualification-report.json").exists()
        assert all(path.read_bytes() == data for path, data in before.items())
    finally:
        artifacts.close()


def test_qualification_defaults_follow_invocation_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Namespace initialization preserves invocation-time defaults and overrides."""
    monkeypatch.chdir(tmp_path)
    arguments = qualify.parse_arguments([])
    assert arguments.project_root == tmp_path
    assert arguments.authorize_native is False
    assert arguments.resume_review is None
    assert arguments.reviewed_native is None
    explicit = qualify.parse_arguments(["--project-root", "..", "--authorize-native"])
    assert explicit.project_root == Path("..")
    assert explicit.authorize_native is True


@pytest.mark.parametrize("option", ["--resume-review", "--reviewed-native"])
def test_review_cli_requires_both_original_and_accepted_references(option: str) -> None:
    """A partial local-resumption request is rejected before any phase or image I/O."""
    with pytest.raises(SystemExit) as error:
        qualify.main([option, "missing-private-report.json"])
    assert error.value.code == 2


def test_installed_qualification_cli_runs_real_phases_and_keeps_partial_native_failure(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Normal authorized CLI execution cannot turn partial native coverage into pass."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = checkout
    finite_case_inventory(monkeypatch, *matrix_config().selectors)
    boundary = ContainerBoundary()
    world = SessionWorld()
    world.absent = True
    monkeypatch.setenv("DOCKER", "fixture-docker")
    monkeypatch.setenv("BATOCERA_GOW_SSH_TARGET", "wolf-test")
    monkeypatch.setenv("BATOCERA_GOW_HOST_ROOT", "/etc/wolf")

    def inspected_image(_self: object, image: str) -> dict[str, object]:
        return Images(snapshot.build_id).inspect(image)

    monkeypatch.setattr(DockerImages, "inspect", inspected_image)
    monkeypatch.setattr(qualify, "SystemProcesses", lambda: boundary)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    output = tmp_path / "cli-ordinary"

    @contextmanager
    def native(settings: HostSettings, **_kwargs: object) -> Iterator[NativeSession]:
        native_output = settings.get("BATOCERA_GOW_OUTPUT")
        assert native_output is not None
        owned = Artifacts(Path(native_output), uuid.uuid4().hex)
        try:
            with NativeSession(
                snapshot,
                replace(matrix_config(), build_id=snapshot.build_id),
                FixtureTransport(world),
                Images(snapshot.build_id),
                owned,
            ) as session:
                yield session
        finally:
            owned.close()

    monkeypatch.setattr(qualify, "open_native_session", native)
    assert (
        qualify.main(
            [
                "--project-root",
                str(snapshot.root),
                "--build-manifest",
                str(manifest),
                "--stock-manifest",
                str(stock),
                "--runtime-root",
                str(snapshot.runtime),
                "--output",
                str(output),
                "--authorize-native",
                "--native-authorized-target",
                "wolf-test",
                "--native-authorized-root",
                "/etc/wolf",
            ]
        )
        == 1
    )
    reports = list(output.glob("*/qualification-report.json"))
    result = json.loads(reports[0].read_bytes())
    assert result["full_qualification"] is False
    assert result["phases"]["local"]["status"] == "passed"
    assert result["phases"]["packaged"]["status"] == "passed"
    assert result["phases"]["native"]["status"] == "failed"
    assert "failure" not in result
    assert result["phases"]["native"]["backend_counts"]["skipped-no-media"] > 0
    assert boundary.container is None


@pytest.mark.parametrize(
    "selection",
    [
        ImageSelection("43.1", "generic", "xwayland-openbox"),
        ImageSelection("44", "v3", "stock-labwc"),
    ],
)
@pytest.mark.parametrize("fault", ["none", "missing-render-node", "invalid-account"])
@pytest.mark.parametrize("debug", [None, "0", "1"])
def test_session_configuration_revalidates_selected_stock_and_settings(
    tmp_path: Path, fault: str, selection: ImageSelection, debug: str | None
) -> None:
    """Actual configuration intake preserves shipped-only scope and setting barriers."""
    contract = StockContract(selection)
    names = (
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        "/usr/bin/udevadm",
        contract.launcher,
        contract.launcher_source,
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        contract.package_root + "/evmapy/controller.py",
        *contract.input_sources,
        *(
            path
            for case in emulator_cases(selection)
            for path in case.inventory_paths(selection)
        ),
    )
    entries = {
        name: {
            "type": stat.S_IFREG,
            "mode": 0o755,
            "uid": 0,
            "gid": 0,
            "size": 1,
            "link": "",
        }
        for name in names
    }
    stock = tmp_path / "stock.json"
    stock.write_text(json.dumps({"entries": entries}))
    build = tmp_path / "build.json"
    build.write_text(
        json.dumps(
            {
                "schema": 2,
                "build_id": "f" * 32,
                "source_kind": "git",
                "local_image": selection.immutable_tag("f" * 32),
                "status": "success",
                "inventory_verified": True,
                **selection.record(),
                "image_id": "sha256:" + "a" * 64,
                "adapter_revision": "b" * 40,
                "input_sha256": "c" * 64,
                "preservation": {
                    "schema": 2,
                    "image": "sha256:" + "a" * 64,
                    "build_id": "f" * 32,
                },
            }
        )
    )
    values = {
        "BATOCERA_GOW_SSH_TARGET": "test-target",
        "BATOCERA_GOW_RENDER_NODE": "/dev/dri/renderD128",
        "BATOCERA_GOW_VIDEO_CAPS": "video/x-raw(memory:CUDAMemory)",
    }
    if debug is not None:
        values["GOW_DEBUG"] = debug
    if selection.display_backend == "xwayland-openbox":
        values.update(
            BATOCERA_GOW_ROMS_ROOT="/ROMs",
            BATOCERA_GOW_BIOS_ROOT="/ROMs/bioses",
        )
    if fault == "missing-render-node":
        values.pop("BATOCERA_GOW_RENDER_NODE")
    elif fault == "invalid-account":
        values["BATOCERA_GOW_UID"] = "not-a-number"
    if fault != "none":
        with pytest.raises(NativeError):
            native_preparation.configured_native(
                HostSettings(values), ROOT, build, stock
            )
    else:
        configured = native_preparation.configured_native(
            HostSettings(values), ROOT, build, stock
        )
        assert (configured.roots is None) == (
            selection.display_backend == "stock-labwc"
        )
        assert configured.image_selection == selection
        assert configured.build_id == "f" * 32
        assert configured.debug == ("1" if debug is None else debug)
        assert (
            configured.inventory[contract.launcher_source]
            == entries[contract.launcher_source]
        )

        expected_display = "x11" if selection.release == "43.1" else "wayland"
        artifacts = Artifacts(tmp_path / "display-evidence", "1" * 32)
        try:
            clock = FakeClock()
            world = World(clock)
            coordinator = Coordinator(configured, world, clock, artifacts, "1" * 32)
            coordinator.active_definition = integration_cases.get_case(
                "mrboom/" + expected_display
            )
            case = coordinator.make_case("mrboom-mrboom")
            environment = sequence(record(case.payload["runner"])["env"])
            assert "GOW_MRBOOM_DISPLAY=" + expected_display in environment
            assert "GOW_DEBUG=" + ("1" if debug is None else debug) in environment
            assert world.effects == []
            probe, receipt = (
                (legacy_mrboom_probe(), {})
                if selection.release == "43.1"
                else mrboom_probe()
            )
            assert (
                len(
                    validate_mrboom_evidence(
                        probe=probe,
                        receipt=receipt,
                        stock_inventory={STOCK_CONTENT: {}},
                        geometry=(1, 1),
                        display=configured.mrboom_display,
                        selection=selection,
                    )
                )
                == 4
            )
            probe["legacy_stock_completion"] = {}
            if selection.release == "43.1":
                with pytest.raises(NativeError):
                    validate_mrboom_evidence(
                        probe=probe,
                        receipt=receipt,
                        stock_inventory={STOCK_CONTENT: {}},
                        geometry=(1, 1),
                        display=configured.mrboom_display,
                        selection=selection,
                    )
        finally:
            artifacts.close()


def test_pending_resumption_component_never_promotes_full_qualification(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep pending component review nonpassing at the qualification boundary."""
    _, original, reviewed, _, _ = review_resume_inputs
    component_path = qualification_session_path(original)

    def pending(  # noqa: PLR0913 - preserve NativeSession.resume_review's seven independent keyword bindings.
        *,
        snapshot: BuildSnapshot,
        session_path: Path,
        reviewed_paths: Sequence[Path],
        stock_manifest: Path,
        build_id: str,
        selection: ImageSelection,
        artifacts: Artifacts,
    ) -> dict[str, object]:
        assert tuple(reviewed_paths) == (reviewed,)
        assert stock_manifest.is_file()
        assert snapshot.build_id == build_id
        assert selection == REVIEW_SELECTION
        assert session_path == component_path
        component = record(json.loads(read_private_artifact(component_path)))
        artifacts.put("session-report.json", json.dumps(component).encode())
        return component

    monkeypatch.setattr(NativeSession, "resume_review", staticmethod(pending))
    with Artifacts(tmp_path / "pending-derived", uuid.uuid4().hex) as artifacts:
        result = resume_review_attempt(review_resume_inputs, artifacts)
        assert result["full_qualification"] is False
        assert (
            record(record(result["phases"])["native"])["status"]
            == "visual review pending"
        )


@pytest.mark.parametrize("fault", ["fail", "skip", "wrong-image", "wrong-build"])
def test_actual_parent_failure_cannot_be_promoted_by_an_aggregate_annotation(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    fault: str,
) -> None:
    """Ignore an aggregate annotation when actual parent process proof failed."""
    snapshot, _, _ = checkout
    parent, parent_path = completed_parent_gate(
        tmp_path / "failed-parent",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault=fault,
    )
    assert parent["status"] == "failed"
    before = parent_path.read_bytes()
    parent["full_regression_gate"] = True
    assert (
        parent_input_complete(parent, image=snapshot.image, build_id=snapshot.build_id)
        is False
    )
    assert parent_path.read_bytes() == before


@pytest.mark.parametrize("damage", ["missing", "candidate", "cleanup", "xml"])
def test_parent_report_reopens_original_process_and_candidate_proof(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    damage: str,
) -> None:
    """Reopen candidate, cleanup and XML proof before accepting a raw parent result."""
    snapshot, _, _ = checkout
    _, path = completed_parent_gate(
        tmp_path / "parent", image=snapshot.image, build_id=snapshot.build_id
    )
    admitted = retained_parent_input(
        path, image=snapshot.image, build_id=snapshot.build_id
    )
    assert admitted["status"] == "passed"
    if damage == "missing":
        path.unlink()
    elif damage == "xml":
        (path.parent / "parent-input.xml").write_text("<testsuites/>", encoding="utf-8")
    else:
        name = "candidate.json" if damage == "candidate" else "consumer-cleanup.json"
        artifact = next((path.parent / "cases").rglob(name))
        value = json.loads(artifact.read_bytes())
        value.update(
            {"source_overlay": True} if damage == "candidate" else {"absent": False}
        )
        artifact.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(NativeError):
        retained_parent_input(path, image=snapshot.image, build_id=snapshot.build_id)


@pytest.mark.parametrize(
    "fault", ["none", "missing", "fail", "skip", "wrong-image", "wrong-build"]
)
def test_native_matrix_requires_actual_exact_normal_parent_outcomes(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    fault: str,
) -> None:
    """Require actual successful normal parent outcomes for this exact build."""
    snapshot, _, _ = checkout
    parent, _ = completed_parent_gate(
        tmp_path / "matrix-parent",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault="none" if fault == "missing" else fault,
    )
    offered = None if fault == "missing" else parent
    assert parent_input_complete(
        offered, image=snapshot.image, build_id=snapshot.build_id
    ) is (fault == "none")
    result = aggregate_regression(
        cases=[],
        receivers=[],
        evidence_complete=True,
        cleanup_complete=True,
        selection=REVIEW_SELECTION,
        parent_input=offered,
        image=snapshot.image,
        build_id=snapshot.build_id,
    )
    assert result["parent_input_gate"] is (fault == "none")
    assert result["full_regression_gate"] is False
