"""Actual application identity, owned-home execution and adoption observations."""

import json
import os
import stat
import sys
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.session.identity import HOME

from .preparation import mount_record
from .setup import SystemSetup

STOCK_PYTHON = "/usr/bin/python3"


def application_context() -> dict[str, object]:
    """Observe effective credentials/policy at the real post-setpriv exec boundary."""
    status = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
        if ":" in line
    )
    mask = os.umask(0o022)
    os.umask(mask)
    return {
        "uid": os.getuid(),
        "gid": os.getgid(),
        "groups": os.getgroups(),
        "home": os.environ.get("HOME"),
        "cwd": str(Path.cwd()),
        "python": sys.version,
        "executable": sys.executable,
        "python_minor": list(sys.version_info[:2]),
        "no_new_privs": status["NoNewPrivs"].strip(),
        "cap_eff": status["CapEff"].strip(),
        "umask": mask,
        "home_mount": mount_record(Path(os.environ["HOME"])),
    }


def write_home_execution_probe(path: Path, interpreter: str) -> None:
    """Exclusively copy the installed stdlib observer with the selected shebang."""
    source = Path(__file__).with_name("home_exec.py").read_bytes()
    with path.open("xb") as stream:
        stream.write(
            b"#!" + os.fsencode(interpreter) + b"\n" + source.partition(b"\n")[2]
        )


def validate_home_execution_probe(
    payload: bytes, context: Mapping[str, object]
) -> dict[str, object]:
    """Require actual direct-exec metadata to match the checked app context."""
    value = object_record(json.loads(payload))
    expected = {
        key: context[key]
        for key in (
            "uid",
            "gid",
            "groups",
            "home",
            "cwd",
            "executable",
            "python",
            "python_minor",
        )
    }
    if value != expected:
        message = "Owned application home execution context differs"
        raise RuntimeError(message)
    return value


def validate_application_paths(
    setup: SystemSetup, context: Mapping[str, object]
) -> Path:
    """Join real child HOME/cwd/mount observations to trusted initialized userdata."""
    if setup.active_home is None:
        message = "Application context requires initialized owned userdata"
        raise RuntimeError(message)
    home = Path(setup.environment["HOME"])
    expected_mount = mount_record(home)
    target_mount = mount_record(setup.active_home)
    info = setup.active_home.stat()
    setup.observed["application_expected"] = {
        "account_home": str(HOME),
        "environment_home": str(home),
        "active_home": str(setup.active_home),
        "cwd": str(RUNTIME_ROOT),
        "home_mount": expected_mount,
    }
    if (
        target_mount["resolved"] != str(setup.active_home)
        or expected_mount["resolved"] != str(setup.active_home)
        or expected_mount["executable"] is not True
        or not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (setup.uid, setup.gid)
    ):
        message = "Configured application home is not the active owned userdata home"
        raise RuntimeError(message)
    if (
        context.get("home") != str(home)
        or context.get("cwd") != str(RUNTIME_ROOT)
        or context.get("home_mount") != expected_mount
    ):
        message = "Actual application home/cwd differs"
        raise RuntimeError(message)
    return setup.active_home


def verify_application(setup: SystemSetup) -> dict[str, object]:
    """Verify actual identity/environment, executable home and adopted-child reap."""
    result = setup.command(
        [
            STOCK_PYTHON,
            "-m",
            "batocera_gow.runtime.diagnostics.system.child",
            "context",
        ],
        app=True,
        timeout=10,
    )
    if result.returncode != 0:
        message = "Application fixture context child failed"
        raise RuntimeError(message)
    value = object_record(json.loads(result.stdout))
    if (
        value.get("uid"),
        value.get("gid"),
        value.get("groups"),
        value.get("umask"),
        value.get("no_new_privs"),
        value.get("cap_eff"),
    ) != (setup.uid, setup.gid, [setup.gid], 0o022, "1", "0000000000000000"):
        message = "Actual application privilege-drop context differs"
        raise RuntimeError(message)
    active_home = validate_application_paths(setup, value)
    if (
        value.get("executable") != STOCK_PYTHON
        or value.get("python_minor") != list(setup.selection.python_minor)
        or not isinstance(value.get("python"), str)
    ):
        message = "Actual application selected stock interpreter differs"
        raise RuntimeError(message)
    executable = active_home / ".system-probe-exec"
    write_home_execution_probe(executable, STOCK_PYTHON)
    try:
        os.chown(executable, setup.uid, setup.gid)
        executable.chmod(0o700)
        checked = setup.command([str(executable)], app=True, timeout=10)
        if checked.returncode:
            message = "Owned application home execution failed"
            raise RuntimeError(message)
        home_execution = validate_home_execution_probe(checked.stdout, value)
    finally:
        executable.unlink()
    adopted = setup.command(
        [
            STOCK_PYTHON,
            "-m",
            "batocera_gow.runtime.diagnostics.system.child",
            "adoption-child",
        ],
        app=True,
        timeout=10,
    )
    if adopted.returncode:
        message = "Owned adoption fixture child failed"
        raise RuntimeError(message)
    setup.observed["app_context"] = value
    setup.observed["home_execution"] = home_execution
    setup.observed["adoption_fixture"] = (
        "direct-child-exited-and-grandchild-pipe-EOF-before-production-reap"
    )
    return value
