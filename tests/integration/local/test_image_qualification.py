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

import pytest

from batocera_gow.host import native_preparation, qualify
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages
from batocera_gow.host.native_integration import (
    Coordinator,
    review_xemu_artifacts,
    review_xenia_artifacts,
)
from batocera_gow.host.native_matrix import (
    RECEIVER_CASES,
    aggregate_regression,
    validate_mrboom_evidence,
)
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import NativeError, record, sequence
from batocera_gow.host.qualification import Qualification, preservation_evidence
from batocera_gow.host.qualification_checks import (
    LocalChecks,
    PackagedChecks,
    SystemProcesses,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.media_catalog import emulator_cases
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.mrboom_host_fixtures import (
    STOCK_CONTENT,
    legacy_mrboom_probe,
    mrboom_probe,
)
from tests.integration.local.test_mrboom_host import published_mrboom_files
from tests.integration.local.test_native_integration import (
    FakeClock,
    World,
    matrix_config,
)
from tests.integration.local.test_native_transfer import (
    Images,
    SessionWorld,
    completed_native_receivers,
    native_receiver_config,
)
from tests.integration.local.test_parent_input_gate import (
    completed_parent_gate,
    parent_gate_checks,
)
from tests.integration.local.test_xemu_host_review import (
    guest_judgments,
    published_xemu_files,
)
from tests.integration.local.test_xenia_host_review import (
    judgments,
    published_xenia_files,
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
        'addopts=["--cov", "--cov-branch"]\nfilterwarnings=["error"]\n'
        '[tool.coverage.run]\nbranch=true\nsource=["src/batocera_gow"]\nrelative_files=true\n'
        "[tool.coverage.report]\nexclude_lines=[]\n"
        "[tool.batocera-gow.coverage]\nminimum=80\n",
        encoding="utf-8",
    )
    (root / "tests/safe").mkdir()
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application_checks.py",
        root / "tests/safe/test_application.py",
    )
    (root / "scripts").mkdir()
    shutil.copyfile(ROOT / "conftest.py", root / "conftest.py")
    shutil.copyfile(
        ROOT / "scripts/check_python_coverage.py",
        root / "scripts/check_python_coverage.py",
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


def test_independent_numeric_gate_fails_after_successful_real_pytest(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
) -> None:
    """Successful tests cannot waive uncovered application lines."""
    snapshot, _, _ = checkout
    shutil.copyfile(
        EXECUTABLE_FIXTURES / "application_uncovered.py",
        snapshot.root / "src/batocera_gow/application.py",
    )
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    try:
        environment = {
            **os.environ,
            "COV_CORE_DATAFILE": str(snapshot.root / ".coverage"),
            "COVERAGE_RCFILE": "/missing-parent-coverage-config",
        }
        result = LocalChecks(snapshot.root, SystemProcesses(), environment).run(
            artifacts
        )
        assert result["status"] == "failed"
        assert record(result["pytest"]) == {"status": "passed", "exit_code": 0}
        assert record(result["line_gate"]) == {"status": "failed", "exit_code": 1}
        assert (artifacts.path / "measurement/coverage-run.json").is_file()
        assert not (snapshot.root / "coverage.json").exists()
        assert not (snapshot.root / ".coverage").exists()
    finally:
        artifacts.close()


class ContainerBoundary:
    """Model Docker state independently; execute local measurement children for real."""

    def __init__(self, *, failure: str = "none", drift: Path | None = None) -> None:
        """Choose an external fault, never manufacture application/native outcomes."""
        self.system: SystemProcesses = SystemProcesses()
        self.failure: str = failure
        self.drift: Path | None = drift
        self.container: dict[str, object] | None = None
        self.started: int = 0
        self.removed: int = 0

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
        if arguments[0] == "create":
            self._create(arguments, command, timeout)
        elif arguments[:2] == ["container", "inspect"]:
            code, output = (
                (0, json.dumps([self.container])) if self.container else (1, "")
            )
        elif arguments[0] == "start":
            assert arguments[-1] == "d" * 64
            assert data is not None
            self.started += 1
            if self.drift is not None:
                self.drift.write_text("changed during packaged phase", encoding="utf-8")
            # This is a Docker process response, not evidence of stock compatibility.
            code = 17 if self.failure == "check" else 0
            output = json.dumps({"status": "failed" if code else "passed"})
        elif arguments[0] == "rm":
            assert arguments[-1] == "d" * 64
            self.removed += 1
            if self.failure == "cleanup":
                code = 1
            else:
                self.container = None
        elif arguments[:2] == ["container", "ls"]:
            output = "d" * 64 if self.container else ""
        else:
            pytest.fail("Unexpected Docker operation")
        return subprocess.CompletedProcess(
            command, code, output, "private stderr must not persist"
        )

    def _create(
        self, arguments: list[str], command: Sequence[str], timeout: float
    ) -> None:
        """Allocate independent state before a possible lost creation response."""
        assert arguments[arguments.index("--network") + 1] == "none"
        assert arguments[arguments.index("--pull") + 1] == "never"
        assert arguments[-2] == "sha256:" + "a" * 64
        assert "--mount" not in arguments
        assert "--volume" not in arguments
        owner = arguments[arguments.index("--label") + 1].split("=", 1)[1]
        self.container = {
            "Id": "d" * 64,
            "Image": arguments[-2],
            "Config": {"Labels": {"io.gow.qualify.owner": owner}},
            "HostConfig": {"NetworkMode": "none"},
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
        assert result["status"] == ("passed" if failure == "none" else "failed")
        assert result["cleanup_complete"] is (
            failure not in ("cleanup", "foreign", "late-create")
        )
        assert boundary.removed == (0 if failure in ("foreign", "late-create") else 1)
        assert boundary.started == (
            0 if failure in ("foreign", "lost-create", "late-create") else 1
        )
        assert result["owner"]
        assert result["container_name"]
        assert "private stderr" not in (
            artifacts.path / "packaged-check.json"
        ).read_text(encoding="utf-8")
    finally:
        artifacts.close()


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
    expected = {"local": ("failed", 1, "not-run", 0)}.get(
        failure, ("passed", 0, "passed", 1)
    )
    assert local["status"] == expected[0]
    assert record(local["pytest"])["exit_code"] == expected[1]
    assert record(local["line_gate"])["status"] == expected[2]
    assert boundary.started == expected[3]
    if failure in ("interrupted", "native-cleanup", "none", "worktree-edit"):
        assert record(phases["packaged"])["status"] == "passed"
        assert world.allocations
    if failure == "interrupted":
        assert isinstance(world, InterruptedWorld)
        assert world.interrupted is True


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
    snapshot, manifest, stock = checkout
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
                matrix_config(),
                world,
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
            native_result = record(phases["native"])
            assert native_result["full_regression_gate"] is False
            assert record(native_result["backend_counts"])["skipped-no-media"] == 6
            assert (
                native_result["emulator_exit_coverage"] == "No emulator exit coverage"
            )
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
    snapshot, manifest, stock = checkout
    world = SessionWorld()
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    boundary = ContainerBoundary()

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            with NativeSession(
                snapshot, matrix_config(), world, Images(snapshot.build_id), owned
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
            record(record(result["phases"])["native"])["full_regression_gate"] is False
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
    snapshot, manifest, stock = checkout
    boundary = ContainerBoundary()
    world = SessionWorld(native=True)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    check = parent_gate_checks(
        tmp_path / "parent-suite",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault=fault,
    )

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            session = NativeSession(
                snapshot=snapshot,
                config=native_receiver_config(),
                transport=world,
                images=Images(snapshot.build_id),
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
        parent = record(record(retained["reports"])["parent-input"])
        assert parent["status"] == "failed"
        assert parent["exit_code"] == (1 if fault == "fail" else 0)
        assert retained["selected_cases"] == ["parent-input"]
        assert retained["parent_input_gate"] is False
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
    snapshot, manifest, stock = checkout
    boundary = ContainerBoundary()
    world = SessionWorld(native=True)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            session = NativeSession(
                snapshot=snapshot,
                config=native_receiver_config(),
                transport=world,
                images=Images(snapshot.build_id),
                artifacts=owned,
            )
            session.parent_input = parent_gate_checks(
                tmp_path / "parent-suite",
                image=snapshot.image,
                build_id=snapshot.build_id,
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
        retained_session = record(json.loads(session_path.read_bytes()))
        reports = record(retained_session["reports"])
        receiver_report = record(reports["receivers"])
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
        assert result["cleanup_complete"] is True
        assert native_result["full_regression_gate"] is False
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
    finally:
        artifacts.close()


def review_resume_tree(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
) -> tuple[BuildSnapshot, Path, Path, Path, dict[str, object]]:
    """Retain completed phases and directly comparable review publications."""
    snapshot, manifest, stock = checkout
    raw_path, review_stock, reviewed_path, _ = published_mrboom_files(
        tmp_path,
        image=snapshot.image,
    )
    raw = record(json.loads(raw_path.read_bytes()))
    selection = ImageSelection("44", "v3", "stock-labwc")
    receiver_report, receiver_path = completed_native_receivers(
        tmp_path / "receivers",
        replace(
            native_receiver_config(),
            image=snapshot.image,
            source="e" * 40,
            build_id=snapshot.build_id,
        ),
    )
    reports: dict[str, object] = {
        name: {
            "status": "passed",
            "evidence_complete": True,
            "cleanup_complete": True,
            "cases": [
                {
                    "name": name,
                    "status": "passed",
                    **(
                        {"visual_acceptance": "accepted"}
                        if name in ("xbox360-xenia-canary", "xbox-xemu")
                        else {}
                    ),
                }
            ],
        }
        for name in (
            "frontend",
            *(case.identifier for case in emulator_cases(selection)),
        )
    }
    reports["mrboom-mrboom"] = raw
    reports["receivers"] = receiver_report
    parent_report, parent_path = completed_parent_gate(
        tmp_path / "parent-suite",
        image=snapshot.image,
        build_id=snapshot.build_id,
    )
    reports["parent-input"] = parent_report
    rows: list[dict[str, object]] = [
        {
            "name": name,
            "status": "passed",
            "visual_acceptance": (
                "unreviewed"
                if name == "mrboom-mrboom"
                else "accepted"
                if name in ("xbox360-xenia-canary", "xbox-xemu")
                else "not-required"
            ),
        }
        for name in (
            "frontend",
            "receivers",
            *(case.identifier for case in emulator_cases(selection)),
        )
    ]
    rows[1] = record(sequence(receiver_report["cases"])[0])
    receivers = [record(row) for row in sequence(receiver_report["receiver_checks"])]
    session = {
        "schema": 2,
        **aggregate_regression(
            cases=rows,
            receivers=receivers,
            evidence_complete=True,
            cleanup_complete=True,
            selection=selection,
            parent_input=parent_report,
            image=snapshot.image,
            build_id=snapshot.build_id,
        ),
        "image": snapshot.image,
        "build_id": snapshot.build_id,
        **selection.record(),
        "source": "e" * 40,
        "stock_sha256": "c" * 64,
        "frontend_scope": "full",
        "selection_status": "passed",
        "full_frontend_receiver_gate": True,
        "session_error": None,
        "reports": reports,
        "cases": rows,
        "receiver_checks": receivers,
        "report_evidence": {
            "parent-input": {"path": str(parent_path.relative_to(tmp_path))},
            "mrboom-mrboom": {
                "path": "native/report.json",
            },
            "receivers": {
                "path": str(receiver_path.relative_to(tmp_path)),
            },
        },
    }
    session_path = tmp_path / "session-report.json"
    session_path.write_bytes(json.dumps(session).encode())
    session_path.chmod(0o600)
    preservation = preservation_evidence(snapshot, manifest, stock)
    measurement = tmp_path / "measurement"
    measurement.mkdir(mode=0o700)
    evidence: dict[str, object] = {}
    for name in ("coverage.json", "coverage-run.json", ".coverage"):
        path = measurement / name
        value = {"name": name, "passed": True}
        path.write_bytes(json.dumps(value).encode())
        path.chmod(0o600)
        if name != ".coverage":
            evidence[name] = value
    packaged = {
        "status": "passed",
        "cleanup_complete": True,
        "image": snapshot.image,
        "evidence": "packaged-check.json",
    }
    packaged_path = tmp_path / "packaged-check.json"
    packaged_path.write_bytes(json.dumps(packaged).encode())
    packaged_path.chmod(0o600)
    report_path = tmp_path / "qualification-report.json"
    report_path.write_bytes(
        json.dumps(
            {
                "schema": 2,
                "status": "failed",
                "full_qualification": False,
                "image": snapshot.image,
                "build_id": snapshot.build_id,
                "cleanup_complete": True,
                "phases": {
                    "preservation": preservation,
                    "local": {
                        "status": "passed",
                        "cleanup_complete": True,
                        "evidence_directory": "measurement",
                        "evidence": evidence,
                    },
                    "packaged": packaged,
                    "native": {
                        "status": "failed",
                        "full_regression_gate": False,
                        "evidence_complete": True,
                        "cleanup_complete": True,
                        "evidence": "session-report.json",
                    },
                },
            }
        ).encode()
    )
    report_path.chmod(0o600)
    return snapshot, report_path, reviewed_path, review_stock, preservation


@pytest.fixture
def review_resume_inputs(
    checkout: tuple[BuildSnapshot, Path, Path], tmp_path: Path
) -> tuple[BuildSnapshot, Path, Path, Path, dict[str, object]]:
    """Provide retained review files through their actual construction owner."""
    return review_resume_tree(checkout, tmp_path)


def test_review_resumes_qualification_without_replaying_any_phase(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
) -> None:
    """Only pending visual acceptance changes, with raw outcomes and bytes immutable."""
    snapshot, original, reviewed, stock, preservation = review_resume_inputs
    (snapshot.root / "uv.lock").write_text("later worktree edit", encoding="utf-8")
    before = {
        path: path.read_bytes() for path in original.parent.rglob("*") if path.is_file()
    }
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        result = Qualification.resume_review(
            snapshot=snapshot,
            report_path=original,
            reviewed_paths=(reviewed,),
            stock_manifest=stock,
            preservation=preservation,
            build_id=snapshot.build_id,
            selection=ImageSelection("44", "v3", "stock-labwc"),
            artifacts=artifacts,
        )
        assert result["status"] == "passed"
        assert result["full_qualification"] is True
        assert result["review_resumption"] == "local-only-no-phase-replay"
        assert (
            artifacts.path / "original-qualification-report.json"
        ).read_bytes() == before[original]
        assert Path(str(result["original_qualification_path"])) == original.resolve()
        assert result["phase_evidence_origins"] == {
            "preservation": str(original.parent.resolve()),
            "local": str(original.parent.resolve()),
            "packaged": str(original.parent.resolve()),
            "native": str(artifacts.path.resolve()),
        }
        assert all(path.read_bytes() == data for path, data in before.items())
        derived = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert derived["full_regression_gate"] is True
        assert derived["full_frontend_receiver_gate"] is True
        assert record(derived["coverage"])["selected_definition_count"] == len(
            emulator_cases(ImageSelection("44", "v3", "stock-labwc"))
        )
        accepted_review = record(record(derived["reviewed_reports"])["mrboom-mrboom"])
        reviewed_cases = record(accepted_review["report"])["cases"]
        assert Path(str(accepted_review["path"])).read_bytes() == reviewed.read_bytes()
        for name, reference in record(derived["report_evidence"]).items():
            binding = record(reference)
            path = Path(str(binding["path"]))
            assert path.is_absolute()
            raw_report = record(json.loads(path.read_bytes()))
            if name == "parent-input":
                assert "raw_evidence" in raw_report
                raw_report.pop("raw_evidence")
            assert raw_report == record(derived["reports"])[name]
        original_session = Path(str(derived["original_session_path"]))
        assert original_session.read_bytes() == before[original_session]
        original_cases = record(
            json.loads((original.parent / "native/report.json").read_bytes())
        )["cases"]
        assert reviewed_cases == [
            {
                **record(row),
                "visual_acceptance": "accepted",
                "visual_review": record(
                    record(accepted_review["report"])["visual_acceptance"]
                ),
            }
            for row in sequence(original_cases)
        ]
    finally:
        artifacts.close()


@pytest.mark.parametrize("proof", ["missing-root", "complete"])
def test_review_recomputes_independent_receiver_gate_from_retained_raw_proof(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    proof: str,
) -> None:
    """Visual review neither trusts stale success nor preserves stale failure."""
    snapshot, original, reviewed, stock, preservation = review_resume_inputs
    session_path = original.parent / "session-report.json"
    session = json.loads(session_path.read_bytes())
    receiver_report = session["reports"]["receivers"]
    receiver = receiver_report["cases"][0]
    if proof == "missing-root":
        del receiver["native_transport"]["root"]
    session["full_frontend_receiver_gate"] = proof != "complete"
    reference = session["report_evidence"]["receivers"]
    receiver_path = original.parent / reference["path"]
    receiver_path.write_bytes(json.dumps(receiver_report).encode())
    session["cases"][1] = receiver
    session_path.write_bytes(json.dumps(session).encode())
    qualification = json.loads(original.read_bytes())
    original.write_bytes(json.dumps(qualification).encode())
    before = {
        path: path.read_bytes() for path in original.parent.rglob("*") if path.is_file()
    }
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        result = Qualification.resume_review(
            snapshot=snapshot,
            report_path=original,
            reviewed_paths=(reviewed,),
            stock_manifest=stock,
            preservation=preservation,
            build_id=snapshot.build_id,
            selection=ImageSelection("44", "v3", "stock-labwc"),
            artifacts=artifacts,
        )
        assert result["full_qualification"] is (proof == "complete")
        derived = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert derived["full_frontend_receiver_gate"] is (proof == "complete")
        assert derived["full_regression_gate"] is (proof == "complete")
        assert all(path.read_bytes() == data for path, data in before.items())
    finally:
        artifacts.close()


@pytest.mark.parametrize("damage", ["root-missing", "consumer-changed"])
def test_review_resumption_refuses_changed_retained_native_transport_bytes(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    """Accepted visual review cannot replace missing or changed original raw bytes."""
    snapshot, original, reviewed, stock, preservation = review_resume_inputs
    session_path = original.parent / "session-report.json"
    session = json.loads(session_path.read_bytes())
    reference = session["report_evidence"]["receivers"]
    receiver_path = original.parent / reference["path"]
    receiver_report = session["reports"]["receivers"]
    assert receiver_report["status"] == "passed"
    assert [
        (row["name"], row["status"]) for row in receiver_report["receiver_checks"]
    ] == [(name, "passed") for name in RECEIVER_CASES]
    receiver = receiver_report["cases"][0]
    transport = receiver["native_transport"]
    assert len(transport["checks"]) == 8
    assert all(row["status"] == "passed" for row in transport["checks"])
    root_path = receiver_path.parent / transport["root"]["raw_path"]
    consumer_path = (
        receiver_path.parent / "receivers-native-transport-consumers-raw.json"
    )
    assert record(json.loads(root_path.read_bytes()))
    assert record(json.loads(consumer_path.read_bytes()))
    before = {
        path: path.read_bytes() for path in original.parent.rglob("*") if path.is_file()
    }
    damaged = root_path if damage == "root-missing" else consumer_path
    if damage == "root-missing":
        damaged.unlink()
    else:
        damaged.write_bytes(b"{}")

    def no_phase_replay(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Review resumption must not execute a local/packaged/native phase")

    monkeypatch.setattr(native_preparation, "open_native_session", no_phase_replay)
    monkeypatch.setattr(NativeSession, "run", no_phase_replay)
    monkeypatch.setattr(LocalChecks, "run", no_phase_replay)
    monkeypatch.setattr(PackagedChecks, "run", no_phase_replay)
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises((NativeError, OSError)):
            Qualification.resume_review(
                snapshot=snapshot,
                report_path=original,
                reviewed_paths=(reviewed,),
                stock_manifest=stock,
                preservation=preservation,
                build_id=snapshot.build_id,
                selection=ImageSelection("44", "v3", "stock-labwc"),
                artifacts=artifacts,
            )
        assert all(
            path.read_bytes() == data
            for path, data in before.items()
            if path != damaged
        )
        if damage == "root-missing":
            assert not damaged.exists()
        else:
            assert damaged.read_bytes() == b"{}"
        assert not (artifacts.path / "qualification-report.json").exists()
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "damage",
    [
        "proof",
        "partial-review",
        "wrong-original",
        "measurement",
        "failed-exit",
        "failed-hook",
    ],
)
def test_review_resumption_refuses_changed_or_nonvisual_evidence(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    damage: str,
) -> None:
    """An accepted screenshot review cannot repair tampering or failed machine gates."""
    snapshot, original, reviewed, stock, preservation = review_resume_inputs
    if damage == "proof":
        (reviewed.parent / "mrboom-mrboom-qualification.json").write_bytes(b"{}")
    elif damage == "partial-review":
        document = json.loads(reviewed.read_bytes())
        document["visual_acceptance"]["judgments"].pop("mrboom-title.png")
        reviewed.write_bytes(json.dumps(document).encode())
    elif damage == "measurement":
        (original.parent / "measurement/coverage.json").write_bytes(b"{}")
    else:
        session_path = original.parent / "session-report.json"
        session = json.loads(session_path.read_bytes())
        raw_path = original.parent / "native/report.json"
        raw = json.loads(raw_path.read_bytes())
        if damage == "wrong-original":
            raw["run_id"] = "different-original"
        else:
            row = raw["cases"][0]
            row["status"] = "failed"
            row["errors"] = [damage]
        raw_path.write_bytes(json.dumps(raw).encode())
        session["reports"]["mrboom-mrboom"] = raw
        session_path.write_bytes(json.dumps(session).encode())
        qualification = json.loads(original.read_bytes())
        original.write_bytes(json.dumps(qualification).encode())
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises(NativeError):
            Qualification.resume_review(
                snapshot=snapshot,
                report_path=original,
                reviewed_paths=(reviewed,),
                stock_manifest=stock,
                preservation=preservation,
                build_id=snapshot.build_id,
                selection=ImageSelection("44", "v3", "stock-labwc"),
                artifacts=artifacts,
            )
        assert not (artifacts.path / "qualification-report.json").exists()
    finally:
        artifacts.close()


@pytest.mark.parametrize("failure", ["unrelated-case", "local-phase"])
def test_visual_review_keeps_unrelated_failures_blocking(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    failure: str,
) -> None:
    """Resumption preserves failed case/phase outcomes instead of repainting success."""
    snapshot, original, reviewed, stock, preservation = review_resume_inputs
    document = json.loads(original.read_bytes())
    if failure == "local-phase":
        document["phases"]["local"]["status"] = "failed"
    else:
        session_path = original.parent / "session-report.json"
        session = json.loads(session_path.read_bytes())
        session["reports"]["frontend"]["cases"][0]["status"] = "failed"
        session["selection_status"] = "failed"
        session_path.write_bytes(json.dumps(session).encode())
    original.write_bytes(json.dumps(document).encode())
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        result = Qualification.resume_review(
            snapshot=snapshot,
            report_path=original,
            reviewed_paths=(reviewed,),
            stock_manifest=stock,
            preservation=preservation,
            build_id=snapshot.build_id,
            selection=ImageSelection("44", "v3", "stock-labwc"),
            artifacts=artifacts,
        )
        assert result["status"] == "failed"
        assert result["full_qualification"] is False
    finally:
        artifacts.close()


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


def test_direct_session_review_accepts_equivalent_stock_metadata(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
) -> None:
    """JSON formatting changes do not change retained stock metadata."""
    snapshot, original, reviewed, stock, _ = review_resume_inputs
    stock.write_text(
        json.dumps(json.loads(stock.read_bytes()), indent=2), encoding="utf-8"
    )
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        result = NativeSession.resume_review(
            snapshot=snapshot,
            session_path=original.parent / "session-report.json",
            reviewed_paths=(reviewed,),
            stock_manifest=stock,
            build_id=snapshot.build_id,
            selection=ImageSelection("44", "v3", "stock-labwc"),
            artifacts=artifacts,
        )
        assert result["full_regression_gate"] is True
        assert (artifacts.path / "session-report.json").is_file()
    finally:
        artifacts.close()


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


@pytest.mark.parametrize("kind", ["session", "qualification"])
def test_review_rejects_chained_derived_attempts(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    kind: str,
) -> None:
    """An already-derived result is not an immutable original-attempt authority."""
    _, original, _, _, _ = review_resume_inputs
    document = json.loads(original.read_bytes())
    if kind == "session":
        path = original.parent / "session-report.json"
        session = json.loads(path.read_bytes())
        session["review_resumption"] = "local-only-no-phase-replay"
        path.write_bytes(json.dumps(session).encode())
    else:
        document["review_resumption"] = "local-only-no-phase-replay"
    original.write_bytes(json.dumps(document).encode())
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises(NativeError):
            resume_review_attempt(review_resume_inputs, artifacts)
        assert not (artifacts.path / "qualification-report.json").exists()
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "damage",
    [
        "image",
        "build_id",
        "preservation",
        "measurement-directory",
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
    elif damage == "measurement-directory":
        document["phases"]["local"]["evidence_directory"] = "../measurement"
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
                else str(original.parent / "session-report.json")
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


@pytest.mark.parametrize(
    "damage",
    [
        "image",
        "build_id",
        "selection",
        "mrboom-traversal",
        "other-absolute",
        "other-content",
        "raw-identity",
    ],
)
def test_review_revalidates_session_and_every_retained_coordinator(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    damage: str,
) -> None:
    """Session identity and each immutable raw coordinator are independent evidence."""
    snapshot, original, reviewed, stock, _ = review_resume_inputs
    path = original.parent / "session-report.json"
    session = json.loads(path.read_bytes())
    identity: dict[str, object] = {
        "image": "sha256:" + "9" * 64,
        "build_id": "9" * 32,
    }
    if damage in identity:
        session[damage] = identity[damage]
    elif damage == "selection":
        session.update(ImageSelection("43.1", "generic", "xwayland-openbox").record())
    elif damage == "mrboom-traversal":
        session["report_evidence"]["mrboom-mrboom"]["path"] = "../native/report.json"
    elif damage == "raw-identity":
        raw_path = original.parent / "native/report.json"
        raw = json.loads(raw_path.read_bytes())
        raw["build_id"] = "9" * 32
        raw_path.write_bytes(json.dumps(raw).encode())
        session["reports"]["mrboom-mrboom"] = raw
    else:
        other = original.parent / "frontend-report.json"
        row = dict(session["reports"]["frontend"])
        if damage == "other-content":
            row["status"] = "failed"
        other.write_bytes(json.dumps(row).encode())
        other.chmod(0o600)
        session["report_evidence"]["frontend"] = {
            "path": str(other) if damage == "other-absolute" else other.name,
        }
    path.write_bytes(json.dumps(session).encode())
    before = path.read_bytes()
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises(NativeError):
            NativeSession.resume_review(
                snapshot=snapshot,
                session_path=path,
                reviewed_paths=(reviewed,),
                stock_manifest=stock,
                build_id=snapshot.build_id,
                selection=ImageSelection("44", "v3", "stock-labwc"),
                artifacts=artifacts,
            )
        assert not (artifacts.path / "session-report.json").exists()
        assert path.read_bytes() == before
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
    snapshot, manifest, stock = checkout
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
                matrix_config(),
                world,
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
def test_session_configuration_revalidates_selected_stock_and_settings(
    tmp_path: Path, fault: str, selection: ImageSelection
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
        "BATOCERA_GOW_RENDER_NODE": "/dev/dri/renderD128",
        "BATOCERA_GOW_VIDEO_CAPS": "video/x-raw(memory:CUDAMemory)",
    }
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
            case = coordinator.make_case("mrboom-mrboom")
            environment = sequence(record(case.payload["runner"])["env"])
            assert "GOW_MRBOOM_DISPLAY=" + expected_display in environment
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


@pytest.mark.parametrize(
    "reviews", ["all", "without-xemu", "without-xenia", "without-mrboom", "duplicate"]
)
def test_qualification_requires_all_three_independent_native_reviews(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    reviews: str,
) -> None:
    """One reviewed backend never supplies another backend's visual acceptance."""
    snapshot, original, mrboom_review, stock, preservation = review_resume_inputs
    xenia_raw, xenia_stock = published_xenia_files(original.parent / "xenia")
    xenia = json.loads(xenia_raw.read_bytes())
    xenia.update(image=snapshot.image, build_id=snapshot.build_id)
    xenia_raw.write_bytes(json.dumps(xenia).encode())
    stock_record = json.loads(stock.read_bytes())
    stock_record["entries"].update(json.loads(xenia_stock.read_bytes())["entries"])
    stock.write_bytes(json.dumps(stock_record).encode())
    xenia_directory = review_xenia_artifacts(
        report_path=xenia_raw,
        stock_manifest=stock,
        reviewer="independent-xenia-reviewer",
        judgments=judgments(),
        project_root=ROOT,
    )
    xenia_review = xenia_directory / "report.json"
    xemu_raw, xemu_stock = published_xemu_files(original.parent / "xemu")
    xemu = json.loads(xemu_raw.read_bytes())
    xemu.update(image=snapshot.image, build_id=snapshot.build_id)
    xemu_raw.write_bytes(json.dumps(xemu).encode())
    stock_record = json.loads(stock.read_bytes())
    stock_record["entries"].update(json.loads(xemu_stock.read_bytes())["entries"])
    stock.write_bytes(json.dumps(stock_record).encode())
    xemu_directory = review_xemu_artifacts(
        report_path=xemu_raw,
        stock_manifest=stock,
        reviewer="independent-xemu-reviewer",
        judgments=guest_judgments(),
        project_root=ROOT,
    )
    xemu_review = xemu_directory / "report.json"
    session_path = original.parent / "session-report.json"
    session = json.loads(session_path.read_bytes())
    session["reports"]["xbox360-xenia-canary"] = xenia
    session["reports"]["xbox-xemu"] = xemu
    session["report_evidence"]["xbox-xemu"] = {
        "path": xemu_raw.relative_to(original.parent).as_posix(),
    }
    session["report_evidence"]["xbox360-xenia-canary"] = {
        "path": xenia_raw.relative_to(original.parent).as_posix(),
    }
    session["cases"] = [
        xenia["cases"][0]
        if row["name"] == "xbox360-xenia-canary"
        else xemu["cases"][0]
        if row["name"] == "xbox-xemu"
        else row
        for row in session["cases"]
    ]
    session_path.write_bytes(json.dumps(session).encode())
    selected = {
        "all": (mrboom_review, xenia_review, xemu_review),
        "without-xemu": (mrboom_review, xenia_review),
        "without-xenia": (mrboom_review, xemu_review),
        "without-mrboom": (xenia_review, xemu_review),
        "duplicate": (xenia_review, xenia_review),
    }[reviews]
    artifacts = Artifacts(tmp_path / "multiple-derived", uuid.uuid4().hex)
    try:
        if reviews == "duplicate":
            with pytest.raises(NativeError, match="duplicate"):
                Qualification.resume_review(
                    snapshot=snapshot,
                    report_path=original,
                    reviewed_paths=selected,
                    stock_manifest=stock,
                    preservation=preservation,
                    build_id=snapshot.build_id,
                    selection=ImageSelection("44", "v3", "stock-labwc"),
                    artifacts=artifacts,
                )
        else:
            result = Qualification.resume_review(
                snapshot=snapshot,
                report_path=original,
                reviewed_paths=selected,
                stock_manifest=stock,
                preservation=preservation,
                build_id=snapshot.build_id,
                selection=ImageSelection("44", "v3", "stock-labwc"),
                artifacts=artifacts,
            )
            assert result["full_qualification"] is (reviews == "all")
            derived = json.loads((artifacts.path / "session-report.json").read_bytes())
            assert derived["full_regression_gate"] is (reviews == "all")
            covered = record(derived["coverage"])
            if reviews != "all":
                assert (
                    covered["qualified_definition_count"]
                    == len(emulator_cases(ImageSelection("44", "v3", "stock-labwc")))
                    - 1
                )
    finally:
        artifacts.close()


def test_review_cli_collects_explicit_native_reviews_without_aliases() -> None:
    """Both reviews are selected once; the old backend-specific CLI is gone."""
    arguments = qualify.parse_arguments(
        [
            "--resume-review",
            "original.json",
            "--reviewed-native",
            "mrboom.json",
            "--reviewed-native",
            "xenia.json",
        ]
    )
    assert arguments.reviewed_native == [Path("mrboom.json"), Path("xenia.json")]
    with pytest.raises(SystemExit):
        qualify.parse_arguments(
            [
                "--resume-review",
                "original.json",
                "--reviewed-mrboom",
                "old.json",
            ]
        )


@pytest.mark.parametrize("fault", ["fail", "skip", "wrong-image", "wrong-build"])
def test_visual_review_cannot_upgrade_actual_parent_input_failure(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    fault: str,
) -> None:
    """Retained native review keeps genuine process failures and skips blocking."""
    snapshot, original, _, _, _ = review_resume_inputs
    parent, parent_path = completed_parent_gate(
        tmp_path / "failed-parent",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault=fault,
    )
    session_path = original.parent / "session-report.json"
    session = json.loads(session_path.read_bytes())
    session["reports"]["parent-input"] = parent
    session["report_evidence"]["parent-input"] = {
        "path": str(parent_path.relative_to(original.parent)),
    }
    session_path.write_text(json.dumps(session), encoding="utf-8")
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        result = resume_review_attempt(review_resume_inputs, artifacts)
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
        derived = json.loads((artifacts.path / "session-report.json").read_bytes())
        assert derived["parent_input_gate"] is False
        assert derived["reports"]["parent-input"] == parent
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "damage",
    ["missing", "candidate", "cleanup", "xml", "traversal", "absolute"],
)
def test_visual_review_requires_retained_original_parent_proof(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    damage: str,
) -> None:
    """Neither review acceptance nor an intact success summary replaces raw proof."""
    _, original, _, _, _ = review_resume_inputs
    session_path = original.parent / "session-report.json"
    session = json.loads(session_path.read_bytes())
    relative = session["report_evidence"]["parent-input"]["path"]
    parent_path = original.parent / relative
    if damage == "missing":
        del session["reports"]["parent-input"]
        del session["report_evidence"]["parent-input"]
    elif damage in ("traversal", "absolute"):
        session["report_evidence"]["parent-input"]["path"] = (
            "../parent-input-report.json" if damage == "traversal" else str(parent_path)
        )
    elif damage == "xml":
        path = parent_path.parent / "parent-input.xml"
        path.write_text("<testsuites/>", encoding="utf-8")
    else:
        name = "candidate.json" if damage == "candidate" else "consumer-cleanup.json"
        path = next((parent_path.parent / "cases").rglob(name))
        document = json.loads(path.read_bytes())
        document.update(
            {"source_overlay": True} if damage == "candidate" else {"absent": False}
        )
        path.write_text(json.dumps(document), encoding="utf-8")
    session_path.write_text(json.dumps(session), encoding="utf-8")
    artifacts = Artifacts(tmp_path / "derived", uuid.uuid4().hex)
    try:
        with pytest.raises(NativeError):
            resume_review_attempt(review_resume_inputs, artifacts)
        assert not (artifacts.path / "qualification-report.json").exists()
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "fault",
    ["none", "missing", "fail", "skip", "wrong-image", "wrong-build"],
)
def test_native_matrix_requires_actual_exact_normal_parent_outcomes(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    tmp_path: Path,
    fault: str,
) -> None:
    """Complete emulator/receiver rows cannot replace a bad parent-input process."""
    snapshot, original, _, _, _ = review_resume_inputs
    session = json.loads((original.parent / "session-report.json").read_bytes())
    parent = session["reports"]["parent-input"]
    if fault not in ("none", "missing"):
        parent, _ = completed_parent_gate(
            tmp_path / "matrix-parent",
            image=snapshot.image,
            build_id=snapshot.build_id,
            fault=fault,
        )
    rows = [
        {**record(row), "visual_acceptance": "accepted"}
        for row in sequence(session["cases"])
    ]
    result = aggregate_regression(
        cases=rows,
        receivers=[record(row) for row in sequence(session["receiver_checks"])],
        evidence_complete=True,
        cleanup_complete=True,
        selection=ImageSelection("44", "v3", "stock-labwc"),
        parent_input=None if fault == "missing" else parent,
        image=snapshot.image,
        build_id=snapshot.build_id,
    )
    assert result["parent_input_gate"] is (fault == "none")
    assert result["full_regression_gate"] is (fault == "none")
