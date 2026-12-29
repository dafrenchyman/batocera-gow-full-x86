"""Test transport artifacts."""

import base64
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import record, sequence, text
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize("oversize", [False, True])
def test_private_transport_stderr_is_retained_exactly_with_its_original_byte_bound(
    tmp_path: Path, *, oversize: bool
) -> None:
    """Retain exact private binary bytes, never a decoded summary."""
    prefix = b"\xffprivate child stderr\x00\n"
    payload = prefix + b"x" * (65536 - len(prefix))
    if oversize:
        payload += b"x"

    class StderrWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            response = super().evidence(request)
            if self.leased and text(request["case_id"]).endswith("-receivers"):
                files = record(response["files"])
                files["native-transport-foreground-stderr.log"] = base64.b64encode(
                    payload
                ).decode("ascii")
                response["files"] = files
            return response

    coordinator, result = execute(tmp_path, StderrWorld(FakeClock()))
    private = (
        coordinator.artifacts.path
        / str(record(sequence(result["cases"])[-1])["artifact_directory"])
        / "receivers-native-transport-foreground-stderr.log"
    )
    if oversize:
        assert result["status"] == "failed"
        assert not private.exists()
    else:
        assert result["status"] == "visual review pending"
        assert private.read_bytes() == payload
        assert private.stat().st_mode & 0o777 == 0o600


def test_postterminal_kernel_failure_retains_typed_facts_without_qualifying_case(
    tmp_path: Path,
) -> None:
    """A failed independent join stays failed while its exact stage survives reports."""
    inspection = {
        "operation": "metadata-directory-identity",
        "exception_class": "NativeError",
        "errno": None,
        "expected_metadata_directory": [1, 2, 16384, 0, 0],
        "observed_metadata_directory": [1, 3, 16384, 0, 0],
    }

    class FailedKernelWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            response = super().evidence(request)
            if "transport_root" in response:
                root = record(response["transport_root"])
                root["terminal_kernel_inspection"] = inspection
                root.pop("terminal_kernel", None)
                response["transport_root"] = root
                response["transport_inspection_failure"] = True
            return response

    _coordinator, result = execute(tmp_path, FailedKernelWorld(FakeClock()))
    assert result["status"] == "failed"
    cases = sequence(result["cases"])
    receiver = record(cases[-1])
    assert receiver["status"] == "failed"
    assert "Independent root transport proof unavailable" in sequence(
        receiver["errors"]
    )
    root = record(record(receiver["native_transport"])["root"])
    assert root["terminal_kernel_inspection"] == inspection
