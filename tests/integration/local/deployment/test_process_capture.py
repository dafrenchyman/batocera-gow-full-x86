"""Real finite child output, size bounds, deadlines and original errno."""

import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.host.remote_payload.deployment.managed_wolf import (
    ManagedServiceError,
    capture_fixed,
)
from tests.integration.local.deployment.service_fixtures import PROCESS_FIXTURE


def test_capture_keeps_complete_large_json_and_bounds_failure_samples() -> None:
    """Catalogue output above 64 KiB remains complete, not silently truncated."""
    output = capture_fixed(
        [sys.executable, PROCESS_FIXTURE, "child", "emit", "100000", "0"], timeout=10
    )
    assert output == "x" * 100000
    with pytest.raises(ManagedServiceError) as caught:
        capture_fixed(
            [sys.executable, PROCESS_FIXTURE, "child", "emit", "100000", "9"],
            timeout=10,
        )
    assert caught.value.facts["status"] == 9
    assert caught.value.facts["stdout_bytes"] == 100000
    assert caught.value.facts["stdout_truncated"] is True
    sample = caught.value.facts["stdout"]
    assert isinstance(sample, str)
    assert len(sample.encode()) <= 4096


def test_capture_refuses_oversize_success_and_preserves_timeout() -> None:
    """Successful oversize output and an unsettled child are not valid JSON results."""
    with pytest.raises(ManagedServiceError) as caught:
        capture_fixed(
            [sys.executable, PROCESS_FIXTURE, "child", "emit", "4194305", "0"],
            timeout=10,
        )
    assert caught.value.facts["stdout_bytes"] == 4194305
    assert caught.value.facts["class"] == "ValueError"
    with pytest.raises(ManagedServiceError) as timed_out:
        capture_fixed([sys.executable, PROCESS_FIXTURE, "child", "sleep"], timeout=0.2)
    assert timed_out.value.facts["class"] == "TimeoutExpired"
    assert isinstance(timed_out.value.__cause__, subprocess.TimeoutExpired)


def test_capture_preserves_original_errno(tmp_path: Path) -> None:
    """A missing fixed executable retains its original OS failure without a leak."""
    with pytest.raises(ManagedServiceError) as caught:
        capture_fixed([str(tmp_path / "absent-private-executable")], timeout=10)
    assert caught.value.facts["class"] == "FileNotFoundError"
    assert caught.value.facts["errno"] == 2
    assert "absent-private" not in str(caught.value)
