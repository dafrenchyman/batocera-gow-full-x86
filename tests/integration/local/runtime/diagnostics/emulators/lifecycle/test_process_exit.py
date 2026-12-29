"""Real pidfd exit proof stays independent of logs and forced teardown."""

import os
import select
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.lifecycle.clock import (
    Clock as ProductionClock,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    ExitBudgets,
    TransitionError,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.termination import (
    stock_termination,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.process_pins import process_stat

from .fixtures import exercise
from .process_fixtures import (
    EXECUTABLE_FIXTURES,
    DiagnosticProcessRuntime,
    ProcessRuntime,
    SignaledProcessRuntime,
)


@pytest.mark.parametrize("phased", [False, True])
def test_real_process_exit_requires_readiness_and_owned_input(
    tmp_path: Path, *, phased: bool
) -> None:
    """Observe a real pidfd exit only after readiness and owned pipe input."""
    ready = tmp_path / "ready"
    clock = ProductionClock()
    phase_started = clock.now()
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled readiness/exit fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "ready_exit.py"),
            str(ready),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    runtime = ProcessRuntime(child, ready)
    try:
        output = child.stdout
        assert output is not None
        assert select.select([output], [], [], 2)[0], "Process readiness timed out"
        assert output.readline() == b"ready\n"
        assert ready.is_file()
        if phased:
            runtime.emulator = ProcessIdentity(child.pid, process_stat(child.pid)[1])
            runtime.emulator_pinned_at = clock.now()
            result = EmulatorLifecycle(
                runtime=runtime,
                clock=clock,
                budgets=ExitBudgets(
                    preparation=5, startup=2, before_chord=0.02, exit=1, poll=0.01
                ),
                preparation_started=phase_started,
            ).run()
            timing = result["startup_timing"]
            assert isinstance(timing, dict)
            assert timing["preparation_started"] == phase_started
            assert timing["emulator_pinned"] == runtime.emulator_pinned_at
            assert timing["output_ready"] < timing["render_deadline"]
        else:
            result = exercise(runtime)
        assert child.returncode == 0
        assert result["emulator"] == {
            "pid": child.pid,
            "start": runtime.emulator.start,
        }
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    finally:
        os.close(runtime.descriptor)
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=2)
        if child.stdin is not None:
            child.stdin.close()
        if child.stdout is not None:
            child.stdout.close()


def test_observed_process_exit_passes_with_logging_error_and_no_frontend(
    tmp_path: Path,
) -> None:
    """Exercise exit acceptance, not native input, graceful shutdown or recovery."""
    ready = tmp_path / "ready"
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled logging-error fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "logging_error_exit.py"),
            str(ready),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stream = child.stderr
    assert stream is not None
    retained = PrivateOutput(stream)
    runtime = DiagnosticProcessRuntime(child, ready, retained)
    try:
        output = child.stdout
        assert output is not None
        assert select.select([output], [], [], 2)[0], "Process readiness timed out"
        assert output.readline() == b"ready\n"
        assert runtime.observe().alive is True
        result = exercise(runtime)
        assert child.returncode == 0
        assert runtime.observe().alive is False
        complete = retained.read_complete(timeout=2)
        assert complete is not None
        classification = stock_termination(complete)
        assert classification.kind is None
        assert classification.reason == "logging-error"
        assert result["emulator"] == {"pid": child.pid, "start": 1}
        assert result["same_emulator_exited"] is True
        assert result["launcher_code"] == 0
        assert result.get("emulator_termination") is None
        assert result.get("frontend_ready") is not True
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
        minimum_observations = 5
        assert runtime.chord_at is not None
        assert runtime.chord_at >= minimum_observations
    finally:
        os.close(runtime.descriptor)
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=2)
        retained.close()
        if child.stdin is not None:
            child.stdin.close()
        if child.stdout is not None:
            child.stdout.close()


def test_sent_signal_cannot_pass_even_with_normalized_launcher_zero(
    tmp_path: Path,
) -> None:
    """Reject teardown-induced death despite a normalized zero launcher status."""
    ready = tmp_path / "ready"
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled owned-signal fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "ready_exit.py"),
            str(ready),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    runtime = SignaledProcessRuntime(child, ready)
    try:
        output = child.stdout
        assert output is not None
        assert select.select([output], [], [], 2)[0], "Process readiness timed out"
        assert output.readline() == b"ready\n"
        with pytest.raises(TransitionError):
            exercise(runtime)
        assert child.returncode == -signal.SIGTERM
        assert runtime.observe().launcher_code == 0
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    finally:
        os.close(runtime.descriptor)
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=2)
        if child.stdin is not None:
            child.stdin.close()
        if child.stdout is not None:
            child.stdout.close()
