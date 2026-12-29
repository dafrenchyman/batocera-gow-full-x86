"""Observe original resource transport collection."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.integration.local.native.observations.transport_fixtures import (
    assert_collection_lifecycle,
    assert_malformed_transport_rejected,
    assert_transport_failure,
)
from tests.integration.local.processes.privileged_coverage import fixture_command


@pytest.mark.parametrize("backend", ["stock-labwc", "xwayland-openbox"])
@pytest.mark.parametrize(
    "fault",
    [
        "success",
        "preseed",
        "malformed",
        "result-mode",
        "result-owner",
        "result-link",
        "result-hardlink",
        "changed-seed",
        "control-race",
    ],
)
def test_durable_transport_collection_retains_actual_root_bytes_after_init_exit(
    tmp_path: Path,
    fault: str,
    backend: str,
) -> None:
    """Only Docker identity is modeled; root ownership, races and files are actual."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("actual root-owned durable transport collection requires sudo")
    fixture = Path(__file__).parent / "executable_fixtures/transport_result.py"
    completed = subprocess.run(  # noqa: S603 - fixed maintained root fixture, owned files/processes only.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            backend + ":" + fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    observed: object = json.loads(completed.stdout)
    assert isinstance(observed, dict)
    assert observed["descriptor_delta"] == 0
    assert observed["owned_absent"] is True
    assert observed["init_reaped"] is True
    assert observed["app_retained"] is True
    collected = observed["collection"]
    assert isinstance(collected, dict)
    retained = fault in ("success", "malformed", "preseed")
    assert observed["root_retained"] is retained
    assert observed["observation_retained"] is retained
    assert observed["raw_retained"] is retained
    assert ("transport_root" in collected) is retained
    assert observed["malformed_retained"] is (fault == "malformed")
    if retained:
        assert observed["raw_matches"] is True
        assert observed["receipt_matches"] is True
        assert observed["current_compositor"] == "unobserved"
        if fault != "malformed":
            assert "transport_inspection_failure" not in collected
    else:
        error_class, error_number = (
            ("OSError", 40) if fault == "result-link" else ("NativeError", None)
        )
        assert_transport_failure(
            collected, error_class=error_class, error_number=error_number
        )
        assert all(
            field not in observed
            for field in ("raw_matches", "receipt_matches", "current_compositor")
        )
    if fault == "preseed":
        assert_collection_lifecycle(observed, backend)
    if fault == "malformed":
        assert_malformed_transport_rejected(collected, backend)
