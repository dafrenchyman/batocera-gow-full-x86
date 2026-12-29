"""Preserve application contracts through actual owned boundaries."""

import base64
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system import application
from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.observations import (
    records,
)
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup

from .fixtures import V44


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
        Path(application.__file__).parents[3],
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
    monkeypatch.setattr(application, "HOME", account_home)
    monkeypatch.setattr(application, "RUNTIME_ROOT", installed)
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
                [
                    interpreter,
                    "-m",
                    "batocera_gow.runtime.diagnostics.system.child",
                    "context",
                ],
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
            selected = application.validate_application_paths(setup, context)
            assert selected == active_home
            assert setup.observed["application_expected"] == {
                "account_home": str(account_home),
                "environment_home": str(environment_home),
                "active_home": str(active_home),
                "cwd": str(installed),
                "home_mount": context["home_mount"],
            }
            executable = selected / ".system-probe-exec"
            application.write_home_execution_probe(executable, interpreter)
            executable.chmod(0o700)
            try:
                direct = evidence.run(
                    "real-home-direct-exec",
                    lambda: setup.command([str(executable)], timeout=5),
                )
                observed = application.validate_home_execution_probe(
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
                    lambda: application.validate_application_paths(setup, context),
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
    application.write_home_execution_probe(executable, interpreter)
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
            Path(__file__).parents[6] / "build-assets/runtime/runtime.py"
        ).read_bytes()
        launcher.write_bytes(
            b"#!" + os.fsencode(interpreter) + b"\n" + source.partition(b"\n")[2]
        )
        launcher.chmod(0o700)
        missing = setup.command([str(launcher), "--help"])
        assert missing.returncode == 1
        assert b"ModuleNotFoundError: No module named 'batocera_gow'" in missing.stderr
        result = evidence.run("home-exec", lambda: setup.command([str(executable)]))
        context = {**application.application_context(), "executable": interpreter}
        observed = application.validate_home_execution_probe(result.stdout, context)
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
                application.validate_home_execution_probe(
                    json.dumps(wrong).encode(), context
                )
        with pytest.raises(ValueError, match="Expected a JSON object"):
            application.validate_home_execution_probe(b"[]", context)
        with pytest.raises(json.JSONDecodeError):
            application.validate_home_execution_probe(b"not-json", context)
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
    monkeypatch.setattr(application, "HOME", home)
    monkeypatch.setattr(application, "RUNTIME_ROOT", home)
    monkeypatch.setattr(application, "STOCK_PYTHON", interpreter)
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
        **application.application_context(),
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
                "application-context", lambda: application.verify_application(setup)
            )
        assert not (home / ".system-probe-exec").exists()
        assert "app_context" not in setup.observed
        assert "adoption_fixture" not in setup.observed
    finally:
        setup.supervisor.close()
        evidence.close()
