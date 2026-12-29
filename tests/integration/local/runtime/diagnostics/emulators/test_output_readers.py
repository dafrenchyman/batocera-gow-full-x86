"""Test output readers."""

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.emulators.output import (
    PrivateOutput,
)
from tests.integration.local.runtime.emulators.output_fixtures import (
    EXECUTABLE_FIXTURES as OUTPUT_EXECUTABLES,
)

from .resources import HELPERS


def test_reader_started_before_immediate_child_preserves_unmatched_bytes(
    tmp_path: Path,
) -> None:
    """A fast child cannot outrun the sole reader or lose its nontext output."""
    original = b"unmatched private failure\x00\xff\n"
    output, writer = PrivateOutput.open_pipe()
    try:
        try:
            # Qualified interpreter, maintained fixture argv, no shell.
            child = subprocess.Popen(  # noqa: S603
                [
                    sys.executable,
                    str(OUTPUT_EXECUTABLES / "write_output.py"),
                    original.hex(),
                ],
                stdout=writer,
                stderr=subprocess.STDOUT,
            )
        finally:
            os.close(writer)
        child.wait(timeout=2)
        assert output.read_complete(timeout=1) == original
        probe = EmulatorProbe(tmp_path)
        probe.launcher = child
        probe.launcher_output = output
        probe.observation.observe_launch_failure(child.returncode)
        probe.publication.retain_launcher_output()
        probe.publication.retain_launcher_output(settled=True)
        first = record(
            json.loads((tmp_path / "launcher-output-private.json").read_bytes())
        )
        settled = record(
            json.loads((tmp_path / "launcher-output-settled-private.json").read_bytes())
        )
        assert base64.b64decode(str(first["stdout_base64"])) == original
        assert base64.b64decode(str(settled["stdout_base64"])) == original
        assert settled["exit_observed"] is True
        assert settled["stdout_eof"] is True
        assert settled["stderr_eof"] is True
        diagnostic = record(probe.result["launch_failure_diagnostic"])
        assert record(diagnostic["exception_observation"])["status"] != "classified"
        assert (
            tmp_path / "launcher-output-private.json"
        ).stat().st_mode & 0o777 == 0o600
    finally:
        output.close()


def test_oversize_stream_keeps_actual_tail_after_classification_refusal() -> None:
    """Bytes written beyond the classifier's memory bound still supply a tail."""
    output, writer = PrivateOutput.open_pipe()
    try:
        try:
            # Qualified interpreter, maintained fixture argv, no shell.
            child = subprocess.Popen(  # noqa: S603
                [
                    sys.executable,
                    str(HELPERS / "runtime_evidence_child.py"),
                    "overflow",
                ],
                stdout=writer,
                stderr=subprocess.DEVNULL,
            )
        finally:
            os.close(writer)
        child.wait(timeout=3)
        assert output.read_complete(timeout=1) is None
        payload, state = output.snapshot_original()
        assert payload.startswith(b"original-head\x00\xff\n")
        assert payload.endswith(b"original-tail\xff\x00\n")
        assert len(payload) == 65536
        assert state["overflow"] is True
        assert state["eof"] is True
        observed, retained, omitted = (
            state["observed_bytes"],
            state["retained_bytes"],
            state["omitted_bytes"],
        )
        assert isinstance(observed, int)
        assert isinstance(retained, int)
        assert isinstance(omitted, int)
        assert observed > 8 * 1024 * 1024
        assert retained <= 8 * 1024 * 1024
        assert omitted > 0
    finally:
        output.close()


def test_timeout_preserves_pre_teardown_bytes_and_distinct_final_eof(
    tmp_path: Path,
) -> None:
    """Timeout cannot clear the original private sample or fabricate early EOF."""
    output, writer = PrivateOutput.open_pipe()
    child: subprocess.Popen[bytes] | None = None
    try:
        try:
            # Qualified interpreter, maintained fixture argv, no shell.
            child = subprocess.Popen(  # noqa: S603
                [
                    sys.executable,
                    str(
                        Path(__file__).parent
                        / "executable_fixtures/private_output_sleeper.py"
                    ),
                ],
                stdout=writer,
                stderr=subprocess.STDOUT,
            )
        finally:
            os.close(writer)
        original = b"private game and environment bytes\n"
        deadline = time.monotonic() + 2
        while output.retained_bytes < len(original) and time.monotonic() < deadline:
            time.sleep(0.005)
        assert output.retained_bytes == len(original)
        with pytest.raises(subprocess.TimeoutExpired):
            child.wait(timeout=0.01)
        assert output.read_complete(timeout=0.01) is None
        probe = EmulatorProbe(tmp_path)
        probe.launcher = child
        probe.launcher_output = output
        probe.publication.retain_launcher_output()
        first_path = tmp_path / "launcher-output-private.json"
        before = first_path.read_bytes()
        first = record(json.loads(before))
        assert first["stdout_eof"] is False
        assert first["exit_observed"] is False
        failures: list[str] = []
        probe.cleanup.stop_owned_processes(failures)
        probe.cleanup.close_process_observers(failures)
        assert failures == []
        settled = record(
            json.loads((tmp_path / "launcher-output-settled-private.json").read_bytes())
        )
        assert settled["stdout_eof"] is True
        assert settled["exit_observed"] is True
        assert base64.b64decode(str(first["stdout_base64"])) == original
        assert base64.b64decode(str(settled["stdout_base64"])) == original
        assert first_path.read_bytes() == before
    finally:
        if child is not None:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=2)
        output.close()
