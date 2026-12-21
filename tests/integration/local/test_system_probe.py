"""Real filesystem/child evidence at the installed system probe's public seams."""

import base64
import errno
import io
import json
import os
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

import pytest

from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.packaged_check import installed_command
from batocera_gow.host.qualification_checks import PackagedChecks
from batocera_gow.host.qualification_process import OwnedCommand
from batocera_gow.runtime import system_probe, system_state
from batocera_gow.runtime.input_transport import process_stat
from batocera_gow.runtime.integration_cases import get_case, resolve_selectors
from batocera_gow.runtime.runtime import StateInitializer
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session_process import (
    ProcessSupervisor,
    launch_process,
    unreaped_child_identity,
)
from batocera_gow.runtime.system_probe import expected_steps, validate_system_probe
from batocera_gow.runtime.system_support import (
    ProbeEvidence,
    SystemSetup,
    admit_fresh_home,
    bridge_environment,
    observe_state_refusal,
    records,
    require_unchanged,
)

V43 = ImageSelection("43.1", "generic", "xwayland-openbox")
V44 = ImageSelection("44", "v3", "stock-labwc")
FIXTURE = Path(__file__).with_name("system_probe_fixture.py")


class _ProbeArchiveChecks(PackagedChecks):
    """Retain a local failed-case archive without invoking Docker."""

    @classmethod
    def retain_probe_archive(cls, payload: bytes, artifacts: Artifacts) -> None:
        """Use the packaged check's fixed archive publication contract."""
        cls._retain_archive(payload, artifacts)


def retain_failed_probe(
    directory: Path, root: Path, *, diagnostic_failure: str | None = None
) -> Path:
    """Transfer fixed real evidence through the packaged archive owner and reader."""
    (directory / "integration-manifest.json").write_bytes(b"{}\n")
    (directory / "system-probe.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "case_id": "system/packaged-runtime",
                "selection": V43.record(),
                "status": "failed",
            }
        ),
        encoding="utf-8",
    )
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w") as archive:
        for name in (
            "integration-manifest.json",
            "system-probe.json",
            "system-operations.json",
            "system-progress.jsonl",
        ):
            archive.add(directory / name, arcname=name)
    artifacts = Artifacts(root, "0" * 32)
    try:
        _ProbeArchiveChecks.retain_probe_archive(payload.getvalue(), artifacts)
        retained = artifacts.path
    finally:
        artifacts.close()
    shutil.rmtree(directory)
    probe = json.loads((retained / "system-probe.json").read_bytes())
    if diagnostic_failure is None:
        validate_system_probe(
            definition=get_case("system/packaged-runtime"),
            row={"selection": V43.record(), "behavior": "failed"},
            probe=probe,
            directory=retained,
        )
    else:
        with pytest.raises(ValueError, match=diagnostic_failure):
            validate_system_probe(
                definition=get_case("system/packaged-runtime"),
                row={"selection": V43.record(), "behavior": "failed"},
                probe=probe,
                directory=retained,
            )
    return retained


def launch_exited(
    command: Sequence[str],
    *,
    env: Mapping[str, str] | None,
    stdout: TextIO | int | None,
    stderr: int | None,
    pass_fds: Sequence[int],
) -> subprocess.Popen[bytes]:
    """Return the real exited child while deliberately retaining kernel ownership."""
    child = launch_process(
        command=command, env=env, stdout=stdout, stderr=stderr, pass_fds=pass_fds
    )
    os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
    return child


def test_exited_unreaped_system_child_retains_identity_status_and_binary_streams(
    tmp_path: Path,
) -> None:
    """Kernel-owned zombies are receipts, never admitted as live actors."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.environment = dict(os.environ)
    setup.supervisor = ProcessSupervisor(
        process_factory=launch_exited, monotonic=time.monotonic, sleep=time.sleep
    )
    try:
        child = evidence.run(
            "fast-exit",
            lambda: setup.command([sys.executable, str(FIXTURE), "23"]),
        )
        assert child.returncode == 23
        assert child.stdout == b"child stdout\x00\xff\n"
        assert child.stderr == b"original child stderr\x00\xfe\n"
        start = setup.children[0]["start"]
        assert isinstance(start, int)
        assert start > 0
    finally:
        setup.supervisor.close()
        evidence.close()


def test_unreaped_identity_does_not_weaken_live_actor_admission() -> None:
    """The shared owned-child helper accepts a zombie which process_stat rejects."""
    child = launch_exited(
        command=[sys.executable, str(FIXTURE), "23"],
        env=None,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        pass_fds=(),
    )
    try:
        parent, start = unreaped_child_identity(child)
        assert parent == os.getpid()
        assert start > 0
        with pytest.raises(ProcessLookupError):
            process_stat(child.pid)
        assert child.wait(timeout=1) == 23
    finally:
        child.wait(timeout=1)


def test_sigterm_owner_cannot_pass_or_run_post_cancel_action(tmp_path: Path) -> None:
    """A real signal stops the original wait, settles its child and retains bytes."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    checked = subprocess.run(  # noqa: S603 - fixed maintained signal-observer fixture.
        [sys.executable, str(FIXTURE), "cancel-owner", str(directory)],
        capture_output=True,
        timeout=4,
        check=False,
    )
    assert checked.returncode == 143, checked.stderr
    report = json.loads((directory / "fixture-result.json").read_bytes())
    assert report["fixture_only"] is True
    assert report["status"] == "failed"
    assert report["signal"] == 15
    assert report["original_failure"]["class"] == "InterruptedError"
    assert report["children"][0]["exit"] is None
    assert report["children"][0]["settled"]["exit"] == -15
    assert not (directory / "post-action").exists()
    operations = json.loads((directory / "system-operations.json").read_bytes())
    operation = operations["operations"][0]
    assert operation["status"] == "failed"
    assert (
        base64.b64decode(operation["stdout"]["bytes_base64"])
        == b"child stdout\x00\xff\n"
    )
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert operation["stdout"]["eof"] is True
    assert operation["stderr"]["eof"] is True


@pytest.mark.parametrize("mode", ["accepted", "wrong", "changed", "other", "clipped"])
def test_failed_refusal_retains_both_operands_and_actual_cause_after_cleanup(
    tmp_path: Path, mode: str
) -> None:
    """Unexpected acceptance and refusal cannot discard their mutated baseline."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    protected = tmp_path / "protected"
    protected.write_bytes(
        b"before\x00\xff\n" + (b"a" * 8000 if mode == "clipped" else b"")
    )

    def faulty_run() -> None:
        protected.write_bytes(b"after\x00\xfe\n")
        if mode == "wrong":
            message = "different production refusal"
            raise RuntimeError(message)
        if mode == "other":
            message = "unexpected input failure"
            raise ValueError(message)
        if mode != "accepted":
            message = "expected refusal"
            raise RuntimeError(message)

    evidence = ProbeEvidence(directory)
    try:
        with pytest.raises(RuntimeError):
            evidence.run(
                "deliberate-fault",
                lambda: observe_state_refusal(
                    run=faulty_run, expected="expected refusal", paths=[protected]
                ),
            )
    finally:
        protected.unlink()
        evidence.close()
    retained = retain_failed_probe(
        directory=directory,
        root=tmp_path / "retained",
        diagnostic_failure=(
            "System refusal diagnostic clipped" if mode == "clipped" else None
        ),
    )
    operation = json.loads((retained / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    operands = operation["original_failure"]["operands"]
    assert operands["expected"] == "expected refusal"
    assert operands["equal"] is False
    before = operands["before"][str(protected)]
    after = operands["after"][str(protected)]
    encoded = before.get("bytes_base64", before.get("bytes_base64_sample"))
    assert base64.b64decode(encoded).startswith(b"before\x00\xff\n")
    assert base64.b64decode(after["bytes_base64"]) == b"after\x00\xfe\n"
    assert operands["diagnostic_truncated"] is (mode == "clipped")
    if mode == "accepted":
        assert operands["actual"] == {"outcome": "accepted"}
    else:
        assert operands["actual"]["class"] == (
            "ValueError" if mode == "other" else "RuntimeError"
        )
        assert operands["actual"]["message"] == (
            "different production refusal"
            if mode == "wrong"
            else "unexpected input failure"
            if mode == "other"
            else "expected refusal"
        )


def test_bad_duckstation_metadata_raw_facts_reach_mandatory_host_consumer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real malformed helper output survives parse refusal and guest removal."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    native_spawn = subprocess.Popen

    def spawn(
        _arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.Popen[bytes]:
        child = native_spawn(
            [sys.executable, str(FIXTURE), "23"],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        return child

    try:
        with monkeypatch.context() as boundary:
            boundary.setattr(
                "batocera_gow.runtime.diagnostics.emulator_probe.subprocess.Popen",
                spawn,
            )
            with pytest.raises(RuntimeError, match="Actual DuckStation metadata"):
                evidence.run(
                    "stock-api", lambda: system_probe.stock_duckstation_metadata(setup)
                )
    finally:
        evidence.close()
    retained = retain_failed_probe(directory, tmp_path / "retained")
    operation = json.loads((retained / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    metadata = operation["duckstation_metadata"]
    assert metadata["role"] == "duckstation"
    assert metadata["requested_argv"] == ["/usr/bin/duckstation-qt", "-version"]
    assert metadata["returncode"] == 23
    assert metadata["exit_observed"] is True
    assert metadata["parent"] == os.getpid()
    assert metadata["start"] > 0
    assert metadata["process_coverage"] == "observed"
    assert metadata["stdout_eof"] is True
    assert metadata["stderr_eof"] is True
    assert base64.b64decode(metadata["stdout_base64"]) == b"child stdout\x00\xff\n"
    assert (
        base64.b64decode(metadata["stderr_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert operation["status"] == "failed"
    metadata_path = retained / "system-operations.json"
    missing = json.loads(metadata_path.read_bytes())
    del missing["operations"][0]["duckstation_metadata"]
    metadata_path.write_text(json.dumps(missing), encoding="utf-8")
    with pytest.raises(ValueError, match="Expected a JSON object"):
        validate_system_probe(
            definition=get_case("system/packaged-runtime"),
            row={"selection": V43.record(), "behavior": "failed"},
            probe=json.loads((retained / "system-probe.json").read_bytes()),
            directory=retained,
        )
    missing["operations"][0]["status"] = "passed"
    del missing["operations"][0]["duckstation_metadata_entered"]
    metadata_path.write_text(json.dumps(missing), encoding="utf-8")
    with pytest.raises(ValueError, match="Mandatory original DuckStation metadata"):
        validate_system_probe(
            definition=get_case("system/packaged-runtime"),
            row={"selection": V43.record(), "behavior": "failed"},
            probe=json.loads((retained / "system-probe.json").read_bytes()),
            directory=retained,
        )


def test_signal_after_action_return_refuses_pass_and_next_body_action(
    tmp_path: Path,
) -> None:
    """Both completion and entry boundaries honor the first real termination."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.supervisor.install_signals()
    sentinel = tmp_path / "post-action"
    try:
        with pytest.raises(InterruptedError):
            evidence.run(
                "cancel-at-completion", lambda: os.kill(os.getpid(), signal.SIGTERM)
            )
        os.kill(os.getpid(), signal.SIGINT)
        with pytest.raises(InterruptedError):
            evidence.run(
                "cancel-before-action", lambda: sentinel.write_bytes(b"must not run")
            )
        evidence.run("owned-cleanup", setup.supervisor.close, cleanup=True)
        assert setup.supervisor.signal_number == signal.SIGTERM
    finally:
        setup.supervisor.close()
        evidence.close()
    assert not sentinel.exists()
    operations = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ]
    assert [operation["status"] for operation in operations] == [
        "failed",
        "failed",
        "passed",
    ]


def test_owned_wait_does_not_reset_original_timeout_between_polls() -> None:
    """A controlled clock exhausts one budget while the actual owned child lives."""
    now = 0.0

    def advance(seconds: float) -> None:
        nonlocal now
        now += seconds

    owner = ProcessSupervisor(
        process_factory=launch_process, monotonic=lambda: now, sleep=advance
    )
    child = owner.spawn(
        [sys.executable, str(FIXTURE), "hang"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with pytest.raises(subprocess.TimeoutExpired) as caught:
            owner.wait_child(child, timeout=0.12)
        assert caught.value.timeout == 0.12
        assert now == pytest.approx(0.12)
        assert child.poll() is None
    finally:
        owner.close(grace=0)


@pytest.mark.parametrize(
    "fault",
    [
        "canonical",
        "selected-alias",
        "wrong-home",
        "wrong-cwd",
        "foreign-link",
        "active-link",
        "owner",
        "uninitialized",
    ],
)
def test_application_paths_join_real_child_to_selected_owned_home(  # noqa: PLR0915 - keep the real observer and its owned refusal operands together.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Canonical aliases must reach the selected home, not any owned directory."""
    interpreter = str(Path(sys.executable).resolve())
    installed = tmp_path / "installed"
    installed.mkdir()
    shutil.copytree(
        Path(system_probe.__file__).parents[1],
        installed / "batocera_gow",
        ignore=shutil.ignore_patterns("__pycache__", "host", "builder"),
    )
    account_home = tmp_path / "account-home"
    account_home.mkdir()
    active_home = tmp_path / "fixtures/preexisting/userdata/system"
    active_home.mkdir(parents=True)
    canonical = tmp_path / "userdata"
    canonical.symlink_to(active_home.parent, target_is_directory=True)
    environment_home = (
        active_home if fault == "selected-alias" else canonical / "system"
    )
    foreign = tmp_path / "outside/system"
    foreign.mkdir(parents=True)
    sentinel = foreign / "keep"
    sentinel.write_bytes(b"foreign protected bytes\x00\xff\n")
    before = records([foreign, sentinel])
    cwd = installed
    if fault == "wrong-cwd":
        cwd = tmp_path / "wrong-cwd"
        cwd.mkdir()
        (cwd / "batocera_gow").symlink_to(installed / "batocera_gow")
    elif fault == "foreign-link":
        canonical.unlink()
        canonical.symlink_to(foreign.parent, target_is_directory=True)
    elif fault == "active-link":
        active_home.rmdir()
        active_home.symlink_to(foreign, target_is_directory=True)
    monkeypatch.setattr(system_probe, "HOME", account_home)
    monkeypatch.setattr(system_probe, "RUNTIME_ROOT", installed)
    monkeypatch.chdir(cwd)
    # Deliberately unrelated parent HOME must not supply the child's expectation.
    monkeypatch.setenv("HOME", str(tmp_path / "unrelated-parent-home"))
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V44, evidence)
    setup.uid, setup.gid = os.getuid(), os.getgid()
    setup.active_home = None if fault == "uninitialized" else active_home
    setup.environment = {"HOME": str(environment_home), "PATH": "/usr/bin:/bin"}
    if fault == "owner":
        setup.uid += 1
    child_environment = dict(setup.environment)
    if fault == "wrong-home":
        child_environment["HOME"] = str(account_home)
    try:
        result = evidence.run(
            "real-context-observer",
            lambda: setup.command(
                [interpreter, "-m", "batocera_gow.runtime.system_probe", "context"],
                environment=child_environment,
                timeout=5,
            ),
        )
        assert result.returncode == 0, result.stderr
        context = json.loads(result.stdout)
        assert context["cwd"] == str(cwd)
        assert context["home"] == child_environment["HOME"]
        assert context["executable"] == interpreter
        if fault in ("canonical", "selected-alias"):
            selected = system_probe.validate_application_paths(setup, context)
            assert selected == active_home
            assert setup.observed["application_expected"] == {
                "account_home": str(account_home),
                "environment_home": str(environment_home),
                "active_home": str(active_home),
                "cwd": str(installed),
                "home_mount": context["home_mount"],
            }
            executable = selected / ".system-probe-exec"
            system_probe.write_home_execution_probe(executable, interpreter)
            executable.chmod(0o700)
            try:
                direct = evidence.run(
                    "real-home-direct-exec",
                    lambda: setup.command([str(executable)], timeout=5),
                )
                observed = system_probe.validate_home_execution_probe(
                    direct.stdout, context
                )
                assert direct.returncode == 0
                assert observed["home"] == str(environment_home)
                assert observed["cwd"] == str(installed)
            finally:
                executable.unlink()
            assert not (account_home / ".system-probe-exec").exists()
        else:
            expected = (
                "requires initialized owned userdata"
                if fault == "uninitialized"
                else (
                    "Actual application home/cwd differs"
                    if fault in ("wrong-home", "wrong-cwd")
                    else "not the active owned userdata home"
                )
            )
            with pytest.raises(RuntimeError, match=expected):
                evidence.run(
                    "application-context-paths",
                    lambda: system_probe.validate_application_paths(setup, context),
                )
            assert not (active_home / ".system-probe-exec").exists()
        assert records([foreign, sentinel]) == before
    finally:
        setup.supervisor.close()
        evidence.close()
    operations = json.loads((directory / "system-operations.json").read_bytes())
    original = operations["operations"][0]["stdout"]
    assert base64.b64decode(original["bytes_base64"]) == result.stdout
    assert original["eof"] is True
    assert setup.children[0]["stdout_eof"] is True
    assert setup.children[0]["stderr_eof"] is True


def test_home_execution_probe_direct_exec_uses_selected_interpreter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A relocated observer runs without the editable package or inherited imports."""
    interpreter = str(Path(sys.executable).resolve())
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    executable = home / "owned-exec"
    system_probe.write_home_execution_probe(executable, interpreter)
    assert executable.read_bytes().splitlines()[0] == b"#!" + os.fsencode(interpreter)
    executable.chmod(0o700)
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V44, evidence)
    setup.environment = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    monkeypatch.chdir(home)
    monkeypatch.setenv("HOME", str(home))
    try:
        # The previous copied launcher must fail in this import-free context.
        launcher = home / "old-launcher"
        source = (
            Path(__file__).parents[3] / "build-assets/runtime/runtime.py"
        ).read_bytes()
        launcher.write_bytes(
            b"#!" + os.fsencode(interpreter) + b"\n" + source.partition(b"\n")[2]
        )
        launcher.chmod(0o700)
        missing = setup.command([str(launcher), "--help"])
        assert missing.returncode == 1
        assert b"ModuleNotFoundError: No module named 'batocera_gow'" in missing.stderr
        result = evidence.run("home-exec", lambda: setup.command([str(executable)]))
        context = {**system_probe.application_context(), "executable": interpreter}
        observed = system_probe.validate_home_execution_probe(result.stdout, context)
        assert result.returncode == 0
        assert observed["uid"] == os.getuid()
        assert observed["gid"] == os.getgid()
        assert observed["groups"] == os.getgroups()
        assert observed["home"] == str(home)
        assert observed["cwd"] == str(home)
        assert observed["executable"] == interpreter
        assert observed["python_minor"] == [3, 14]
        assert setup.children[-1]["stdout_eof"] is True
        assert setup.children[-1]["stderr_eof"] is True
        for key in (
            "uid",
            "gid",
            "groups",
            "home",
            "cwd",
            "executable",
            "python",
            "python_minor",
        ):
            wrong = {**observed, key: None}
            with pytest.raises(RuntimeError, match="execution context differs"):
                system_probe.validate_home_execution_probe(
                    json.dumps(wrong).encode(), context
                )
        with pytest.raises(ValueError, match="Expected a JSON object"):
            system_probe.validate_home_execution_probe(b"[]", context)
        with pytest.raises(json.JSONDecodeError):
            system_probe.validate_home_execution_probe(b"not-json", context)
        executable.chmod(0o600)
        with pytest.raises(PermissionError):
            setup.command([str(executable)])
    finally:
        setup.supervisor.close()
        evidence.close()


@pytest.mark.parametrize("fault", ["home", "nonexec"])
def test_application_consumer_refuses_real_home_exec_fault(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """A valid prior privilege receipt cannot hide wrong metadata or denied exec."""
    interpreter = str(Path(sys.executable).resolve())
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    monkeypatch.setattr(system_probe, "HOME", home)
    monkeypatch.setattr(system_probe, "RUNTIME_ROOT", home)
    monkeypatch.setattr(system_probe, "STOCK_PYTHON", interpreter)
    monkeypatch.chdir(home)
    monkeypatch.setenv("HOME", str(home))
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V44, evidence)
    setup.uid, setup.gid = os.getuid(), os.getgid()
    setup.active_home = home
    setup.environment = {"HOME": str(home), "PATH": "/usr/bin:/bin"}
    command = setup.command
    context = {
        **system_probe.application_context(),
        "groups": [setup.gid],
        "no_new_privs": "1",
        "cap_eff": "0000000000000000",
        "umask": 0o022,
        "executable": interpreter,
    }

    def controlled_command(
        argv: Sequence[str],
        *,
        app: bool = False,
        environment: Mapping[str, str] | None = None,
        timeout: float = 60,
    ) -> subprocess.CompletedProcess[bytes]:
        if argv[-1] == "context":
            # Local fixture isolates the exec consumer, not stock setpriv/adoption.
            return subprocess.CompletedProcess(
                argv, 0, json.dumps(context).encode(), b""
            )
        assert argv == [str(home / ".system-probe-exec")]
        assert app is True
        if fault == "nonexec":
            Path(argv[0]).chmod(0o600)
        env = (
            {**setup.environment, "HOME": "/wrong"} if fault == "home" else environment
        )
        return command(argv, environment=env, timeout=timeout)

    monkeypatch.setattr(setup, "command", controlled_command)
    try:
        expected = PermissionError if fault == "nonexec" else RuntimeError
        with pytest.raises(expected):
            evidence.run(
                "application-context", lambda: system_probe.verify_application(setup)
            )
        assert not (home / ".system-probe-exec").exists()
        assert "app_context" not in setup.observed
        assert "adoption_fixture" not in setup.observed
    finally:
        setup.supervisor.close()
        evidence.close()


def test_original_binary_child_output_and_exit_survive_operation_retention(
    tmp_path: Path,
) -> None:
    """The real child, sole drains and durable publisher retain unclassified bytes."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.environment = dict(os.environ)
    try:
        child = evidence.run(
            "actual-child",
            lambda: setup.command(
                [
                    sys.executable,
                    str(Path(__file__).with_name("system_probe_fixture.py")),
                    "23",
                ]
            ),
        )
        assert child.returncode == 23
        assert child.stdout == b"child stdout\x00\xff\n"
        assert child.stderr == b"original child stderr\x00\xfe\n"
    finally:
        setup.supervisor.close()
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    assert (
        base64.b64decode(operation["stdout"]["bytes_base64"])
        == b"child stdout\x00\xff\n"
    )
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert operation["stdout"]["eof"] is True
    assert operation["stderr"]["eof"] is True
    assert setup.children[0]["exit"] == 23
    assert setup.children[0]["stdout_eof"] is True
    assert "pipe_writers" not in operation["children"][0]
    assert (directory / "system-operations.json").stat().st_mode & 0o777 == 0o600
    progress = [
        json.loads(line)
        for line in (directory / "system-progress.jsonl").read_bytes().splitlines()
    ]
    assert [(row["operation"], row["status"]) for row in progress] == [
        ("actual-child", "entered"),
        ("actual-child", "passed"),
    ]


@pytest.mark.parametrize(
    ("mode", "status"),
    [
        ("natural-close", 0),
        ("already-closed", 0),
        ("still-open", 1),
        ("waiter-refused", 1),
        ("waiter-timeout", 1),
    ],
)
def test_command_natural_wait_requires_original_eof_and_independent_waiter(
    tmp_path: Path, mode: str, status: int
) -> None:
    """A declared wait can settle the exact inherited writer, but cleanup cannot."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    owned = OwnedCommand(
        command=[sys.executable, str(FIXTURE), "natural-owner", str(directory), mode],
        input_pipe=False,
    )
    try:
        assert owned.wait(timeout=8) == status
    finally:
        assert owned.settle()["cleanup_complete"] is True

    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    leader, *followers = operation["children"]
    assert leader["exit"] == 0
    assert (
        leader["wait"]["completed_monotonic"]
        <= leader["natural_wait"]["sampled_monotonic"]
    )
    assert operation["status"] == ("failed" if status else "passed")
    if mode == "already-closed":
        assert not followers
        assert leader["natural_wait"]["status"] == "not-needed"
        assert leader["stderr_completion"]["complete"] is True
        return

    (waiter,) = followers
    assert leader["natural_wait"]["status"] == "required"
    assert leader["natural_wait"]["pipes"]["stderr"]["hangup"] is False
    assert waiter["natural_wait_for_pid"] == leader["pid"]
    assert waiter["pid"] != leader["pid"]
    assert waiter["start"] > 0
    assert waiter["wait"]["deadline_monotonic"] == leader["wait"]["deadline_monotonic"]
    assert 0 < waiter["wait"]["timeout_seconds"] < leader["wait"]["timeout_seconds"]
    assert base64.b64decode(waiter["stderr"]["bytes_base64"]) == (
        b"independent waiter stderr\n"
    )
    if mode == "waiter-timeout":
        assert waiter["exit"] is None
        assert waiter["original_failure"]["class"] == "TimeoutExpired"
        assert leader["stderr_completion"]["timeout_seconds"] == 0
        assert leader["stderr_completion"]["complete"] is False
    else:
        assert waiter["exit"] == (41 if mode == "waiter-refused" else 0)
        assert waiter["stdout_completion"]["complete"] is True
        assert waiter["stderr_completion"]["complete"] is True

    assert (
        waiter["wait"]["completed_monotonic"]
        <= leader["stderr_completion"]["entered_monotonic"]
    )
    original = base64.b64decode(leader["stderr"]["bytes_base64"])
    if mode in {"still-open", "waiter-timeout"}:
        assert original == b"registry leader stderr\n"
        assert leader["stderr_completion"]["reader_poll"]["hangup"] is False
        assert leader["stderr_eof"] is False
        assert leader["settled"]["stderr_eof"] is True
    else:
        assert original == b"registry leader stderr\nlate inherited stderr\x00\xfd\n"
        assert leader["stderr_completion"]["complete"] is True
    if mode == "waiter-refused":
        assert waiter["original_failure"]["class"] == "CalledProcessError"


@pytest.mark.parametrize(
    ("channel", "scope"),
    [
        ("stdout", "scoped"),
        ("stderr", "scoped"),
        pytest.param(
            "stderr",
            "denied",
            marks=pytest.mark.skipif(
                os.geteuid() == 0, reason="Permission control needs an ordinary UID"
            ),
        ),
        ("stderr", "outside"),
        ("stderr", "missing"),
    ],
)
def test_exited_child_with_inherited_writer_retains_original_eof_refusal(  # noqa: PLR0915 - compare original, census and settled evidence through the same retained operation.
    tmp_path: Path, channel: str, scope: str
) -> None:
    """Cleanup EOF cannot replace the failed command's pre-cleanup observation."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    owned = OwnedCommand(
        command=[
            sys.executable,
            str(FIXTURE),
            "pipe-owner",
            str(directory),
            "hold-" + channel,
            scope,
        ],
        input_pipe=False,
    )
    try:
        assert owned.wait(timeout=8) == 1
    finally:
        assert owned.settle()["cleanup_complete"] is True
    expected_writer = json.loads((directory / "inherited-writer.json").read_bytes())
    retained = retain_failed_probe(directory, tmp_path / "retained")
    operation = json.loads((retained / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    child = operation["children"][0]
    assert operation["status"] == "failed"
    assert child["operation"] == "inherited-writer"
    assert child["argv"][-3] == "hold-" + channel
    assert child["pid"] > 0
    assert child["start"] > 0
    assert child["exit"] == 23
    assert child["signal"] is None
    assert child["original_failure"]["message"] == (
        "System child output did not reach complete bounded EOF"
    )
    assert child["wait"]["timeout_seconds"] == 2
    assert child["wait"]["completed_monotonic"] >= child["wait"]["entered_monotonic"]
    assert child["output_wait_seconds"] == 1
    completion = child[channel + "_completion"]
    assert completion["complete"] is False
    assert completion["eof"] is False
    reader_poll = completion["reader_poll"]
    assert reader_poll["status"] == "sampled"
    assert reader_poll["mask"] & select.POLLHUP == 0
    assert reader_poll["hangup"] is False
    assert (
        completion["completed_monotonic"]
        <= reader_poll["observed_monotonic"]
        <= child["observed_monotonic"]
    )
    assert child[channel + "_eof"] is False
    assert child[channel]["eof"] is False
    assert child[channel]["original_total_unknown"] is True
    assert child[channel]["truncated"] is False
    assert child[channel]["overflow"] is False
    assert child[channel]["read_failed"] is False
    expected = (
        b"child stdout\x00\xff\n"
        if channel == "stdout"
        else b"original child stderr\x00\xfe\n"
    )
    assert base64.b64decode(child[channel]["bytes_base64"]) == expected
    assert child[channel]["observed_bytes"] == len(expected)
    assert child["settled"][channel]["eof"] is True
    assert child["settled"]["exit"] == 23
    assert operation[channel]["eof"] is True
    other = "stderr" if channel == "stdout" else "stdout"
    assert child[other + "_completion"]["complete"] is True
    assert "reader_poll" not in child[other + "_completion"]
    if channel == "stdout":
        assert (
            reader_poll["observed_monotonic"]
            <= child["stderr_completion"]["entered_monotonic"]
        )
    assert child[other + "_eof"] is True
    if scope == "outside":
        assert "pipe_writers" not in child
    else:
        census = child["pipe_writers"]
        assert census["pipes"] == {channel: expected_writer["inode"]}
        assert census["scanner_uid"] == expected_writer["uid"]
        assert census["scanner_gid"] == expected_writer["gid"]
        assert census["truncated"] is False
        assert (
            reader_poll["observed_monotonic"]
            <= census["entered_monotonic"]
            <= census["completed_monotonic"]
            <= child["settled"]["observed_monotonic"]
        )
        if scope == "missing":
            assert census["status"] == "unavailable"
            assert census["rows"] == [
                {"status": "unavailable", "operation": "list-processes", "errno": 2}
            ]
        elif scope == "denied":
            assert census["status"] == "partial"
            assert census["rows"] == [
                {
                    "status": "unavailable",
                    "operation": "inspect-process",
                    "errno": errno.EACCES,
                    "pid": expected_writer["pid"],
                    "start": expected_writer["start"],
                }
            ]
        else:
            assert census["status"] == "sampled"
            assert census["rows"] == [
                {
                    "status": "writer",
                    "channel": channel,
                    "pid": expected_writer["pid"],
                    "start": expected_writer["start"],
                    "fd": expected_writer["fd"],
                    "access": "write-only",
                }
            ]
            assert expected_writer["unrelated_fd"] != expected_writer["fd"]


def test_typed_original_exception_survives_later_publication(tmp_path: Path) -> None:
    """An original OS cause and bytes are not replaced by a generic failed flag."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)

    def refuse() -> None:
        os.write(2, b"private pre-refusal bytes\x00\xff\n")
        try:
            (tmp_path / "missing-input").read_bytes()
        except FileNotFoundError as error:
            message = "named production refusal"
            raise RuntimeError(message) from error

    try:
        with pytest.raises(RuntimeError, match="named production refusal"):
            evidence.run("production-refusal", refuse)
    finally:
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    assert operation["original_failure"]["message"] == "named production refusal"
    assert operation["original_failure"]["cause"]["class"] == "FileNotFoundError"
    assert operation["original_failure"]["cause"]["errno"] == 2
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"private pre-refusal bytes\x00\xff\n"
    )


def test_marker_equality_cannot_hide_changed_user_bytes_or_link_text(
    tmp_path: Path,
) -> None:
    """Selected records include user bytes, identity, mode and exact symlink text."""
    marker = tmp_path / "marker"
    marker.write_bytes(b"stable marker")
    saved = tmp_path / "save"
    saved.write_bytes(b"user save\x00\xff")
    link = tmp_path / "link"
    link.symlink_to("save")
    paths = (marker, saved, link)
    before = records(paths)
    saved.write_bytes(b"changed user save")
    with pytest.raises(RuntimeError, match="Protected system fixture changed"):
        require_unchanged(before, paths)
    saved.write_bytes(b"user save\x00\xff")
    before = records(paths)
    link.unlink()
    link.symlink_to("./save")
    with pytest.raises(RuntimeError, match="Protected system fixture changed"):
        require_unchanged(before, paths)
    assert marker.read_bytes() == b"stable marker"


@pytest.mark.parametrize("selection", [V43, V44])
def test_startup_leaves_are_independent_system_and_all_members(
    selection: ImageSelection,
) -> None:
    """Exact leaves and mixed groups select the actual declared adapter once."""
    expected = {
        "system/packaged-runtime",
        "system/userdata-lifecycle",
        "system/userdata-refusals",
        "system/configuration-refusals",
    }
    selected = resolve_selectors(("system", "all", "system/userdata-lifecycle"))
    assert expected <= {case.id for case in selected}
    for identifier in expected:
        definition = get_case(identifier)
        assert definition.applicable(selection)
        assert definition.adapter == "device-free-system"
        assert [case.id for case in resolve_selectors((identifier,))] == [identifier]
        assert "system-probe.json" in {
            item.name for item in definition.evidence(selection)
        }
        assert installed_command(identifier)[1:3] == ("run", identifier)
    assert (
        "legacy-session-backend"
        in expected_steps("system/configuration-refusals", selection)
    ) == (selection.release == "44")


def test_success_json_without_original_operations_is_not_admitted(
    tmp_path: Path,
) -> None:
    """A passing envelope cannot replace the child's required original evidence."""
    definition = get_case("system/packaged-runtime")
    probe: dict[str, object] = {
        "schema": 1,
        "case_id": definition.id,
        "selection": V43.record(),
        "status": "passed",
    }
    with pytest.raises(FileNotFoundError):
        validate_system_probe(
            definition=definition,
            row={"selection": V43.record(), "behavior": "passed"},
            probe=probe,
            directory=tmp_path,
        )
    with pytest.raises(ValueError, match="Not an installed startup-system case"):
        installed_command("system/unimplemented")


def test_timed_out_child_retains_original_bytes_and_real_settlement(
    tmp_path: Path,
) -> None:
    """A timeout remains a failure with its emitted bytes and observed child exit."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.environment = dict(os.environ)
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            evidence.run(
                "timed-child",
                lambda: setup.command(
                    [
                        sys.executable,
                        str(Path(__file__).with_name("system_probe_fixture.py")),
                        "hang",
                    ],
                    timeout=0.2,
                ),
            )
    finally:
        setup.supervisor.close()
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    assert operation["status"] == "failed"
    assert operation["original_failure"]["class"] == "TimeoutExpired"
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert setup.children[0]["exit"] is None
    assert "pipe_writers" not in setup.children[0]
    settled = setup.children[0]["settled"]
    assert isinstance(settled, dict)
    assert settled["exit"] == -15


def test_maintained_home_controls_do_not_admit_userdata_or_follow_owner_links(
    tmp_path: Path,
) -> None:
    """Setup recognizes only owned control names and never reads a redirected token."""
    home = tmp_path / "home"
    home.mkdir()
    (home / ".native-evidence").mkdir(mode=0o700)
    assert admit_fresh_home(home) == {"allocation": "private-container-layer"}
    owner = home / ".native-owner"
    owner.write_bytes(b"invalid token")
    owner.chmod(0o600)
    control = home / ".native-control"
    control.mkdir(mode=0o755)
    outside = tmp_path / "outside"
    outside.write_bytes(b"outside owner bytes")
    before = records((owner, control, outside))
    with pytest.raises(RuntimeError, match="Unsafe maintained system owner marker"):
        admit_fresh_home(home)
    assert records((owner, control, outside)) == before
    owner.unlink()
    owner.symlink_to(outside)
    with pytest.raises(OSError, match="native-owner"):
        admit_fresh_home(home)
    assert outside.read_bytes() == b"outside owner bytes"
    (home / "userdata").mkdir()
    with pytest.raises(RuntimeError, match="fresh disposable home"):
        admit_fresh_home(home)


def test_actual_share_archive_comparison_rejects_changed_bytes_and_link_spelling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The installed fixture compares actual tar members, not marker equality/counts."""
    source = tmp_path / "share"
    (source / "roms").mkdir(parents=True)
    (source / "bios").mkdir()
    (source / "roms/demo").write_bytes(b"legal owned seed bytes\x00\xff")
    (source / "roms/alias").symlink_to("demo")
    (source / "bios/owned.bin").write_bytes(
        b"owned firmware fixture, not licensed BIOS"
    )
    with tarfile.open(tmp_path / "stock-share.tar", "w") as archive:
        archive.add(source, arcname=".")
    home = tmp_path / "home"
    state = StateInitializer(uid=os.getuid(), gid=os.getgid(), home=home, selection=V43)
    shutil.copytree(source, state.final, symlinks=True)
    monkeypatch.setattr(system_state, "RUNTIME_ROOT", tmp_path)
    observed = system_state.seeded_libraries(state)
    assert observed["exact_seed_links"] == {"roms/alias": "demo"}
    (state.final / "roms/demo").write_bytes(b"corrupt seed")
    with pytest.raises(RuntimeError, match="library content differs"):
        system_state.seeded_libraries(state)
    (state.final / "roms/demo").write_bytes(b"legal owned seed bytes\x00\xff")
    (state.final / "roms/alias").unlink()
    (state.final / "roms/alias").symlink_to("./demo")
    with pytest.raises(RuntimeError, match="symlink text differs"):
        system_state.seeded_libraries(state)


def test_representative_user_fixture_preserves_real_catalog_declarations(
    tmp_path: Path,
) -> None:
    """User fixture edits retain valid config/controller/catalog content."""
    state = StateInitializer(
        uid=os.getuid(), gid=os.getgid(), home=tmp_path, selection=V43
    )
    for relative, content in (
        ("system/batocera.conf", b"system.language=en_US\n"),
        (
            "system/configs/emulationstation/es_systems_gow_duckstation.cfg",
            b"<systemList><system><name>psx</name></system></systemList>\n",
        ),
        (
            "system/configs/emulationstation/es_systems_gow_xenia.cfg",
            b"<systemList><system><name>xbox360</name></system></systemList>\n",
        ),
    ):
        path = state.final / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    system_state.add_user_content(state)
    catalog = (
        state.final / "system/configs/emulationstation/es_systems_gow_duckstation.cfg"
    )
    assert b"<name>psx</name>" in catalog.read_bytes()
    assert b"user catalog note" in catalog.read_bytes()
    mapping = (
        state.final / "system/.gow-full-x86-generated/duckstation/gamecontrollerdb.txt"
    )
    assert b"a:b0,b:b1,leftx:a0,lefty:a1,platform:Linux," in mapping.read_bytes()
    assert (
        (state.final / "saves/system-probe/save.bin")
        .read_bytes()
        .startswith(b"owned user save bytes\x00\xff")
    )


def test_failed_preservation_retains_changed_operands_beyond_large_baseline(
    tmp_path: Path,
) -> None:
    """Changed bytes/metadata survive the real journal even when notes are clipped."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    paths = []
    for index in range(12):
        path = tmp_path / ("protected-" + str(index).zfill(2))
        path.write_bytes(b"old user bytes:" + b"a" * 8000)
        paths.append(path)
    before = records(paths)
    changed = paths[-1]
    changed.write_bytes(b"new user bytes:" + b"z" * 12000)
    evidence = ProbeEvidence(directory)

    def compare() -> None:
        try:
            require_unchanged(before, paths)
        except RuntimeError as error:
            error.add_note("private bounded note:" + "x" * 4096)
            raise

    try:
        with pytest.raises(RuntimeError, match="Protected system fixture changed"):
            evidence.run("repeat-user-preservation", compare)
    finally:
        evidence.close()
    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    original = operation["original_failure"]
    assert original["class"] == "StateComparisonError"
    assert original["notes_truncated"] is True
    operands = original["operands"]
    assert operands["changed_paths"] == [str(changed)]
    assert operands["changed_path_count"] == 1
    assert operands["changed_paths_truncated"] is False
    delta = operands["changes"][str(changed)]
    for phase, prefix in (
        ("before", b"old user bytes:"),
        ("after", b"new user bytes:"),
    ):
        value = delta[phase]
        assert value["kind"] == "file"
        assert value["uid"] == os.getuid()
        assert value["gid"] == os.getgid()
        assert value["bytes_base64_truncated"] is True
        assert value["bytes_base64_sample_scope"] == "head-tail"
        assert value["bytes_base64_omitted_characters"] > 0
        assert base64.b64decode(value["bytes_base64_sample"]).startswith(prefix)
    assert len(json.dumps(operation)) < 16384


def test_generated_bridge_exports_round_trip_without_shell_execution(
    tmp_path: Path,
) -> None:
    """The real installed Build.bridge export grammar preserves quoted path data."""
    sentinel = tmp_path / "must-not-exist"
    values = {
        "GOW_SETPRIV": "/nix/store/test-util-linux/bin/setpriv",
        "GOW_XWAYLAND": "/nix/store/test-xwayland/bin/Xwayland",
        "GOW_XAUTH": "/nix/store/test-xauth/bin/xauth",
        "GOW_MESA_DRIVERS": f"/nix/store/literal $(touch {sentinel})/lib/dri",
    }
    bridge = tmp_path / "bridge.env"
    bridge.write_text(
        "".join(f"export {key}={shlex.quote(value)}\n" for key, value in values.items())
    )
    assert bridge_environment(bridge.read_text()) == values
    assert not sentinel.exists()


@pytest.mark.parametrize(
    "text",
    [
        "GOW_SETPRIV=/unexported",
        "export OTHER=/bad",
        "export GOW_SETPRIV='unterminated",
        "export GOW_SETPRIV=/one\nexport GOW_SETPRIV=/two",
        "export GOW_SETPRIV=/one; false",
    ],
)
def test_bridge_refusals_retain_original_assignment(text: str) -> None:
    """Malformed installed exports retain their original discriminating cause."""
    with pytest.raises(
        RuntimeError, match="Invalid installed bridge assignment"
    ) as failure:
        bridge_environment(text)
    assert "bridge.env line " in failure.value.__notes__[0]
    assert failure.value.__cause__ is not None
