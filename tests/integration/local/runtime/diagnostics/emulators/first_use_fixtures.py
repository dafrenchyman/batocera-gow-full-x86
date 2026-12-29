"""First use fixtures."""

import os
import signal
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.xenia import observer as xenia
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.selection import (
    LEGACY_SELECTION,
)
from batocera_gow.runtime.stock_contract import (
    StockContract,
)


def prepare_first_use_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, timed_out: bool
) -> tuple[diagnostic_probe.EmulatorProbe, Path]:
    """Select installed support separately from the external SDL observer path."""
    support = tmp_path / "windows-support"
    support.mkdir()
    helper = support / "xenia-first-use.exe"
    helper.write_bytes(
        (
            Path(__file__).with_name("probe_helpers") / "first_use_process.py"
        ).read_bytes()
    )
    if timed_out:
        helper.with_suffix(".timeout").touch()
    monkeypatch.setattr(xenia, "OBSERVER", tmp_path / "observer.exe")
    monkeypatch.setattr(xenia, "FIRST_USE", helper)
    monkeypatch.setattr(StockContract, "wine", property(lambda _self: sys.executable))
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path, case="xbox360-xenia-canary", image_selection=LEGACY_SELECTION
    )
    probe.emulator_identity = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    return probe, helper


def assert_first_use_operation(
    operation: dict[str, object],
    *,
    helper: Path,
    before: float,
    after: float,
    timed_out: bool,
) -> None:
    """Check helper identity, its original clock and settled output independently."""
    assert operation["requested_argv"] == [sys.executable, str(helper)]
    assert operation["timeout_seconds"] == 10
    started = operation["started_monotonic"]
    completed = operation["completed_monotonic"]
    assert isinstance(started, float)
    assert isinstance(completed, float)
    assert before <= started <= completed <= after
    assert operation["status"] == ("timed-out" if timed_out else "returned")
    assert operation["returncode"] == (-signal.SIGKILL if timed_out else 0)
    assert operation["output_observation"] == "ready-before-creation"
    assert operation["stdout_eof"] is True
    assert operation["stderr_eof"] is True
    assert operation["exit_observed"] is True
    assert operation["process_coverage"] in ("observed", "missed")
