"""Native runtime dispatcher session-bus ownership and refusal contracts."""

import json
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import cast

import pytest

from batocera_gow.common.records import record
from batocera_gow.runtime.integration_cases import native_session_command


@pytest.fixture
def dispatcher_bus_environment(tmp_path: Path) -> dict[str, str]:
    """Use host D-Bus binaries but keep the installed dispatcher argv fixed."""
    tools: dict[str, str] = {}
    for command in ("dbus-run-session", "dbus-daemon", "dbus-send"):
        binary = shutil.which(command)
        if binary is None:
            pytest.skip(f"Local session-bus fixture requires {command}")
        tools["FIXTURE_" + command.upper().replace("-", "_")] = binary
    helper = (
        Path(__file__).parent / "emulators/probe_helpers" / "duckstation_session_bus.py"
    )
    for script in ("integration.py", "emulator_probe.py", "runtime.py"):
        shutil.copyfile(helper, tmp_path / script)
    original = "unix:path=" + str(tmp_path / "no-inherited-session-bus")
    return {
        **tools,
        "PATH": str(tmp_path),
        "DBUS_SESSION_BUS_ADDRESS": original,
        "FIXTURE_ORIGINAL_SESSION_ADDRESS": original,
        "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=" + str(tmp_path / "system-bus"),
        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
    }


def _run_bus_case(
    directory: Path, case: str, environment: dict[str, str]
) -> subprocess.CompletedProcess[bytes]:
    command = native_session_command(case)
    command[:2] = [sys.executable, str(directory / "integration.py")]
    with subprocess.Popen(  # noqa: S603 - fixed dispatcher and staged fixture paths.
        command,
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            raise
    return subprocess.CompletedProcess(
        args=command, returncode=process.returncode, stdout=stdout, stderr=stderr
    )


@pytest.mark.parametrize(
    ("profile", "case", "debug", "private_bus"),
    [
        ("batocera-v44-v3", "duckstation/opengl", "0", True),
        ("batocera-v44-v3", "duckstation/vulkan", "1", True),
        ("batocera-v44-v3", "duckstation/opengl/refusal/wrong-window", "0", True),
        ("batocera-v43.1-generic", "duckstation/opengl", "1", False),
        ("batocera-v44-v3", "nes/fceumm", "1", False),
        ("batocera-v44-v3", "frontend/full", "0", False),
    ],
)
def test_only_v44_duckstation_shares_a_private_session_bus_with_its_stock_child(  # noqa: PLR0913 - separate observed case inputs and outcomes.
    tmp_path: Path,
    dispatcher_bus_environment: dict[str, str],
    *,
    profile: str,
    case: str,
    debug: str,
    private_bus: bool,
) -> None:
    """Keep a live bus outside stock reaping and preserve the child's exit and EOF."""
    environment = {
        **dispatcher_bus_environment,
        "FIXTURE_IMAGE_PROFILE": profile,
        "GOW_DEBUG": debug,
    }
    if not private_bus:
        environment["FIXTURE_DBUS_RUN_SESSION"] = str(tmp_path / "absent")
    result = _run_bus_case(directory=tmp_path, case=case, environment=environment)
    assert result.returncode == 23, result.stderr
    reply = record(cast("object", json.loads(result.stdout)))
    if case == "frontend/full":
        assert (reply["script"], reply["arguments"]) == ("runtime.py", ["frontend"])
    else:
        assert (reply["script"], reply["arguments"]) == ("emulator_probe.py", [])
    assert reply["case"] == case
    assert (reply["settlement"], reply["kernel_empty"], reply["report_eof"]) == (
        "natural",
        True,
        True,
    )
    probe = record(reply["probe"])
    assert probe == reply["stock"]
    assert probe["system_address"] == environment["DBUS_SYSTEM_BUS_ADDRESS"]
    assert probe["debug"] == debug
    assert (probe["uid"], probe["gid"], probe["groups"]) == (
        os.geteuid(),
        os.getegid(),
        os.getgroups(),
    )
    assert probe["stdin_eof"] is True
    if private_bus:
        assert probe["address"] != environment["DBUS_SESSION_BUS_ADDRESS"]
        assert isinstance(probe["bus_id"], str)
        assert probe["bus_id"]
    else:
        assert probe["address"] == environment["DBUS_SESSION_BUS_ADDRESS"]
        assert probe["bus_id"] is None


@pytest.mark.parametrize(
    ("missing", "status", "diagnostic"),
    [
        ("FIXTURE_DBUS_RUN_SESSION", 1, b"integration: [Errno 2]"),
        ("FIXTURE_DBUS_DAEMON", 127, b"failed to execute message bus daemon"),
    ],
)
def test_v44_duckstation_refuses_failed_session_bus_startup_before_the_probe(
    tmp_path: Path,
    dispatcher_bus_environment: dict[str, str],
    missing: str,
    status: int,
    diagnostic: bytes,
) -> None:
    """Do not fall back to a probe without a bus, even after admitting its recipe."""
    environment = {
        **dispatcher_bus_environment,
        "FIXTURE_IMAGE_PROFILE": "batocera-v44-v3",
        missing: str(tmp_path / "absent"),
    }
    result = _run_bus_case(
        directory=tmp_path, case="duckstation/opengl", environment=environment
    )
    assert result.returncode == status, result.stderr
    assert diagnostic in result.stderr
    assert not result.stdout
    assert (tmp_path / "integration-manifest.json").stat().st_mode & 0o777 == 0o600
