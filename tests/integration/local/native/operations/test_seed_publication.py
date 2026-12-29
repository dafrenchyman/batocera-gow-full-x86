"""Test seed publication."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.integration.local.processes.privileged_coverage import fixture_command


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "duplicate-environment",
        "control-mode",
        "control-pin",
        "collision",
        "dead-init",
    ],
)
def test_keyboard_seed_publication_pins_real_root_state_and_closes_actual_pidfd(
    tmp_path: Path, fault: str
) -> None:
    """Only the Docker/image boundary is modeled; ownership, files and PID are real."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root-owned request publication requires sudo")
    fixture = (
        Path(__file__).parents[2]
        / "native/observations/executable_fixtures"
        / "keyboard_seed.py"
    )
    completed = subprocess.run(  # noqa: S603 - fixed maintained root fixture; bounded owned filesystem/process only.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert list(tmp_path.iterdir()) == []
    assert completed.stderr == ""
    observed: object = json.loads(completed.stdout)
    assert isinstance(observed, dict)
    assert observed["descriptor_delta"] == 0
    assert observed["owned_absent"] is True
    if fault == "success":
        assert observed["seeded"] is True
        assert observed["binding_matches"] is True
        assert observed["owner"] == [0, 0]
        assert observed["mode"] == 0o600
    else:
        assert "refused" in observed
        assert observed["published"] is (fault == "collision")
    if fault == "collision":
        assert observed["foreign_preserved"] is True


@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "host-command",
        "changed-config-command",
        "reader-command",
        "wrong-selection",
    ],
)
def test_legacy_transport_seed_binds_supervisor_command_and_packaged_init(
    tmp_path: Path, fault: str
) -> None:
    """Actual root state/pidfds retain43 supervisor argv, not44 entrypoint facts."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root-owned request publication requires sudo")
    fixture = (
        Path(__file__).parents[2]
        / "native/observations/executable_fixtures"
        / "legacy_init_seed.py"
    )
    completed = subprocess.run(  # noqa: S603 - bounded owned root fixture, no Docker/devices.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    observed = json.loads(completed.stdout)
    assert observed["owned_absent"] is True
    if fault in {"host-command", "changed-config-command"}:
        assert observed["host_refused"] == "NativeError"
        assert observed["published"] is False
    elif fault in {"reader-command", "wrong-selection"}:
        assert observed["seeded"] is True
        assert observed["reader_refused"] == "DiagnosticError"
    else:
        assert observed["seeded"] is True
        assert observed["binding_matches"] is True
