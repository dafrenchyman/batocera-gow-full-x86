"""Native-chord barriers and same-emulator exit observations."""

import dataclasses
import errno

import pytest

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    BlankCheckpointError,
    ExitBudgets,
    Observation,
    TransitionError,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)
from batocera_gow.runtime.emulators.identity import ProcessIdentity

from .fixtures import Clock, Runtime, exercise


@pytest.mark.parametrize("elapsed", [0.2, 1.0])
def test_required_observation_uses_existing_startup_deadline(elapsed: float) -> None:
    """Required acquisition consumes, rather than resets, normal readiness time."""
    clock, runtime = Clock(), Runtime()
    observed_deadlines: list[float] = []

    def before_output(deadline: float) -> None:
        observed_deadlines.append(deadline)
        assert runtime.observations == 0
        clock.sleep(elapsed)

    lifecycle = EmulatorLifecycle(
        runtime,
        clock,
        ExitBudgets(startup=1, before_chord=0.2, exit=1, poll=0.05),
        before_output=before_output,
    )
    if elapsed < 1:
        assert lifecycle.run()["same_emulator_exited"] is True
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    else:
        with pytest.raises(TransitionError, match="transition deadline expired"):
            lifecycle.run()
        assert runtime.effects == []
        assert runtime.observations == 0
    assert observed_deadlines == [1.0]


def test_required_observation_failure_is_original_and_precedes_runtime_use() -> None:
    """A required collector refusal cannot be reduced to an ordinary game pass."""
    runtime = Runtime()
    failure = PermissionError(errno.EACCES, "required observation denied")

    def before_output(_deadline: float) -> None:
        raise failure

    with pytest.raises(PermissionError) as caught:
        EmulatorLifecycle(
            runtime, Clock(), ExitBudgets(), before_output=before_output
        ).run()
    assert caught.value is failure
    assert runtime.observations == 0
    assert runtime.effects == []


def test_chord_follows_live_output_barrier_and_observes_same_emulator_exit() -> None:
    """Require continuous live output before input and report the pinned exit."""
    runtime = Runtime()
    result = exercise(runtime)
    assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    minimum_observations = 5
    assert runtime.chord_at is not None
    assert runtime.chord_at >= minimum_observations
    assert result["emulator"] == {"pid": 41, "start": 100}
    assert result["same_emulator_exited"] is True
    assert result["launcher_code"] == 0


@pytest.mark.parametrize("case", ["recovers", "persistent", "replaced"])
def test_prechord_capture_waits_for_rendered_pixels_from_the_pinned_emulator(
    case: str,
) -> None:
    """Recover only with fresh pixels from the same live emulator before input."""

    class BlankingRuntime(Runtime):
        def checkpoint(self, name: str) -> dict[str, object]:
            first = not self.effects
            capture = super().checkpoint(name)
            if case == "replaced":
                self.emulator = ProcessIdentity(41, 101)
            if first or case == "persistent":
                raise BlankCheckpointError
            return capture

    runtime = BlankingRuntime()
    if case == "recovers":
        assert exercise(runtime)["same_emulator_exited"] is True
        assert runtime.effects == [
            "emulator-before-exit",
            "emulator-before-exit",
            "native-guide-start",
        ]
    else:
        match = "deadline expired" if case == "persistent" else "changed or died"
        with pytest.raises(TransitionError, match=match):
            exercise(runtime)
        assert "native-guide-start" not in runtime.effects


@pytest.mark.parametrize(
    "failure",
    [
        "launcher-error",
        "pre-crash",
        "self-exit",
        "withheld-readiness",
        "wrong-core",
        "blank-output",
        "capture-lost",
        "death-during-capture",
    ],
)
def test_prechord_failure_never_injects(failure: str) -> None:
    """Leave native input untouched when any pre-chord observation fails."""
    runtime = Runtime()
    runtime.failure = failure
    with pytest.raises((TransitionError, OSError)):
        exercise(runtime)
    assert "native-guide-start" not in runtime.effects


@pytest.mark.parametrize(
    "failure",
    [
        "ineffective-exit",
        "wrong-pid",
        "pid-reuse",
        "forced-teardown",
        "lease-lost",
        "post-launcher-error",
        "launcher-pending",
        "live-launcher-zero",
        "withhold-chord",
    ],
)
def test_incomplete_same_process_exit_fails(failure: str) -> None:
    """Reject incomplete input, lost ownership or an unobserved pinned exit."""
    runtime = Runtime()
    runtime.failure = failure
    with pytest.raises((TransitionError, InterruptedError)):
        exercise(runtime)
    assert runtime.effects == (
        ["emulator-before-exit"]
        if failure == "withhold-chord"
        else ["emulator-before-exit", "native-guide-start"]
    )


@pytest.mark.parametrize("diagnostic", ["signaled-after-chord", "missing-termination"])
def test_diagnostic_classification_does_not_veto_observed_exit(diagnostic: str) -> None:
    """Keep diagnostic rejection independent of observed shortcut acceptance."""
    runtime = Runtime()
    runtime.failure = diagnostic
    result = exercise(runtime)
    assert result["same_emulator_exited"] is True
    assert result["launcher_code"] == 0
    assert "emulator_termination" not in result
    assert runtime.effects == ["emulator-before-exit", "native-guide-start"]


def test_prechord_readiness_recovery_requires_a_new_continuous_interval() -> None:
    """An earlier live/output sample cannot survive a later pre-chord gap."""
    clock = Clock()

    class InterruptedReadiness(Runtime):
        """Lose and recover readiness within the continuous pre-chord interval."""

        def __init__(self) -> None:
            """Retain the observed gap and actual input-delivery time."""
            super().__init__()
            self.gap_observed: bool = False
            self.chord_time: float | None = None

        def observe(self) -> Observation:
            """Expose a temporary readiness gap without changing process identity."""
            row = super().observe()
            gap_start, gap_end = 0.1, 0.25
            if self.stage == "playing" and gap_start <= clock.now() < gap_end:
                self.gap_observed = True
                return dataclasses.replace(row, core_loaded=False)
            return row

        def guide_start(self) -> bool:
            """Record the actual chord time after readiness has recovered."""
            self.chord_time = clock.now()
            return super().guide_start()

    runtime = InterruptedReadiness()
    result = EmulatorLifecycle(
        runtime,
        clock,
        ExitBudgets(startup=1, before_chord=0.2, exit=1, poll=0.05),
    ).run()
    assert runtime.gap_observed is True
    earliest_chord = 0.45
    assert runtime.chord_time is not None
    assert runtime.chord_time >= earliest_chord
    assert result["same_emulator_exited"] is True
