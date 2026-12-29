"""Test pipe failure."""

import errno
import json
import os
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
    sequence,
)
from batocera_gow.host.native.reports.projection import (
    selected_probe_evidence,
)
from batocera_gow.runtime.diagnostics.emulators import (
    entrypoint as diagnostic_entrypoint,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)

from .pipe_failure_fixtures import PartialPipeProbe


@pytest.mark.parametrize("operation", ["metadata", "first-use"])
@pytest.mark.parametrize("cleanup", ["writer", "reader", "both"])
def test_second_pipe_error_survives_cleanup_and_private_report(
    tmp_path: Path,
    partial_pipe_failure: OSError,
    operation: str,
    cleanup: str,
) -> None:
    """Real first-pipe cleanup cannot replace the second pipe's original EMFILE."""
    probe = PartialPipeProbe(
        directory=tmp_path,
        case="xbox360-xenia-canary" if operation == "first-use" else "psx-duckstation",
    )
    if operation == "first-use":
        probe.emulator_identity = ProcessIdentity(
            os.getpid(), process_stat(os.getpid())[1]
        )
    assert diagnostic_entrypoint.execute_probe(probe) == 1
    assert probe.observed_failure is partial_pipe_failure
    raw_path = tmp_path / "emulator-probe.json"
    raw = record(json.loads(raw_path.read_bytes()))
    failure = record(raw["original_failure"])
    assert failure["class"] == "OSError"
    assert failure["errno"] == errno.EMFILE
    assert failure["message"] == str(partial_pipe_failure)
    expected: list[dict[str, object]] = []
    if cleanup in ("writer", "both"):
        expected.append(
            {
                "operation": "close-private-output-writer",
                "class": "OSError",
                "errno": errno.EIO,
                "message": "[Errno 5] private writer-close failure",
            }
        )
    if cleanup in ("reader", "both"):
        expected.append(
            {
                "operation": "close-private-output-reader",
                "class": "RuntimeError",
                "errno": None,
                "message": "private reader-close failure " + "x" * 8163,
            }
        )
    notes = [json.loads(str(note)) for note in sequence(failure["notes"])]
    assert notes == expected
    assert selected_probe_evidence(raw)["original_failure"] == failure
    assert raw_path.stat().st_mode & 0o777 == 0o600
    assert "first_use" not in raw
    assert "backend_identity" not in raw
    if operation == "first-use":
        entered = record(raw["first_use_operation"])
        assert entered["process_coverage"] == "not-observed"
        assert "pid" not in entered
        assert "stdout_base64" not in entered
        assert "stderr_base64" not in entered
    assert not (tmp_path / "xenia-first-use-private.json").exists()
    assert not (tmp_path / "duckstation-metadata-private.json").exists()
