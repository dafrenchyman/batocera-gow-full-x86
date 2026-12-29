"""Observe original resource terminal collection."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.host.native.validation.transport_proof import (
    validate_native_transport,
)
from tests.integration.local.native.observations.legacy_transport_fixtures import (
    legacy_transport_receipts,
)
from tests.integration.local.native.observations.transport_fixtures import (
    assert_transport_failure,
)
from tests.integration.local.native.observations.transport_kernel_fixtures import (
    fixture_record,
)
from tests.integration.local.processes.privileged_coverage import fixture_command


@pytest.mark.parametrize(
    ("fault", "operation", "error_class", "error_number"),
    [
        ("terminal-pin", "source-pin", "NativeError", None),
        ("terminal-missing", "metadata-directory-open", "FileNotFoundError", 2),
        ("terminal-link", "metadata-directory-open", "NotADirectoryError", 20),
        ("terminal-identity", "metadata-directory-identity", "NativeError", None),
        ("terminal-fstat", "metadata-directory-identity", "PermissionError", 13),
        ("terminal-stat", "metadata-entry-stat", "PermissionError", 13),
        ("terminal-retired", "complete", None, None),
        ("terminal-udev-link", "udev-directory-open", "NotADirectoryError", 20),
        ("terminal-retired-home", "owned-home", "NativeError", None),
        ("terminal-retired-reappeared", "owned-home-recheck", "NativeError", None),
        ("terminal-retired-sysfs", "sysfs-observation", "PermissionError", 13),
        ("terminal-success", "complete", None, None),
    ],
)
def test_terminal_collection_retains_exact_failed_operation_and_observed_pins(
    tmp_path: Path,
    fault: str,
    operation: str,
    error_class: str | None,
    error_number: int | None,
) -> None:
    """Public collect retains actual file failures without accepting kernel proof."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("root-owned durable terminal collection requires sudo")
    fixture = Path(__file__).parent / "executable_fixtures/transport_result.py"
    completed = subprocess.run(  # noqa: S603 - maintained owned filesystem fixture.
        fixture_command(
            sudo,
            sys.executable,
            str(fixture.resolve()),
            str(tmp_path),
            str(os.getuid()),
            str(os.getgid()),
            "xwayland-openbox:" + fault,
        ),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert list(tmp_path.iterdir()) == []
    collected = json.loads(completed.stdout)
    observed = collected["transport_root"]
    assert observed["terminal_lifecycle"] == {"container": "absent"}
    inspection = observed["terminal_kernel_inspection"]
    assert inspection["operation"] == operation
    if error_class is None:
        assert "transport_inspection_failure" not in collected
        assert "exception_class" not in inspection
        assert observed["terminal_kernel"]["metadata_absent"] is True
        if fault == "terminal-retired":
            assert inspection["metadata_absence"] == {
                "publication": "retired-udev",
                "parent": inspection["observed_home"],
            }
            assert inspection["observed_home"] == inspection["expected_home"]
            assert inspection["home_rechecked"] is True
            evidence, expected = legacy_transport_receipts()
            fixture_record(evidence["root"])["terminal_kernel"] = observed[
                "terminal_kernel"
            ]
            validate_native_transport(evidence, expected=expected)
    else:
        assert_transport_failure(
            collected, error_class=error_class, error_number=error_number
        )
        assert "terminal_kernel" not in observed
        assert inspection["exception_class"] == error_class
        assert inspection["errno"] == error_number
    if fault == "terminal-fstat":
        assert len(inspection["expected_metadata_directory"]) == 5
        assert "observed_metadata_directory" not in inspection
    elif fault != "terminal-retired" and operation in (
        "metadata-directory-identity",
        "metadata-entry-stat",
        "complete",
    ):
        expected = inspection["expected_metadata_directory"]
        actual = inspection["observed_metadata_directory"]
        assert len(expected) == len(actual) == 5
        assert (expected == actual) is (fault != "terminal-identity")
    else:
        assert "observed_metadata_directory" not in inspection
