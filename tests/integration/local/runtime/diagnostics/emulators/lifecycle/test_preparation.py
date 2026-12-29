"""Original preparation and render budgets stay anchored to one process pin."""

import dataclasses
import math

import pytest

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    ExitBudgets,
    Observation,
    TransitionError,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)

from .fixtures import Clock, PreparationRuntime, Runtime, preparation_transition


def test_xenia_preparation_does_not_consume_its_emulator_render_interval() -> None:
    """A late original actor still receives its finite output interval."""
    clock = Clock()

    class PreparedRuntime(Runtime):
        """Expose preparation followed by one original actor's rendered output."""

        def observe(self) -> Observation:
            """Keep the emulator absent until preparation actually finishes."""
            row = super().observe()
            if clock.now() < 37.5:
                return dataclasses.replace(
                    row,
                    emulator=None,
                    alive=False,
                    active_pid=None,
                    core_loaded=False,
                    rendered_content=False,
                )
            return dataclasses.replace(
                row, rendered_content=clock.now() >= 45, emulator_pinned_at=37.5
            )

    runtime = PreparedRuntime()
    result = EmulatorLifecycle(
        runtime=runtime, clock=clock, budgets=ExitBudgets(preparation=60)
    ).run()
    assert result["same_emulator_exited"] is True
    assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    assert clock.now() >= 47


@pytest.mark.parametrize("prepared_at", [0, 1.9, 1.95])
def test_original_pin_before_preparation_expiry_gets_one_render_budget(
    prepared_at: float,
) -> None:
    """Crossing preparation expiry after the pin cannot steal rendering time."""
    runtime = PreparationRuntime(Clock(), prepared_at=prepared_at, render_after=0.3)
    result = preparation_transition(runtime)
    timing = result["startup_timing"]
    assert isinstance(timing, dict)
    assert runtime.pinned_at is not None
    assert timing["preparation_started"] == 0
    assert timing["preparation_deadline"] == 2
    assert timing["emulator_pinned"] == runtime.pinned_at
    assert timing["render_deadline"] == runtime.pinned_at + 1
    assert timing["output_ready"] < timing["render_deadline"]
    assert result["same_emulator_exited"] is True


@pytest.mark.parametrize("prepared_at", [2, 2.05, math.inf])
def test_preparation_expiry_never_restarts_at_first_emulator(
    prepared_at: float,
) -> None:
    """No emulator, exact-boundary and late pins all refuse without input."""
    runtime = PreparationRuntime(Clock(), prepared_at=prepared_at)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.clock.now() == 2
    assert runtime.effects == []


@pytest.mark.parametrize("first_use", [0.85, 1, 1.1])
def test_first_use_and_continuous_readiness_consume_original_render_budget(
    first_use: float,
) -> None:
    """Callback completion and first readiness cannot reset the render deadline."""
    runtime = PreparationRuntime(Clock(), first_use=first_use)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.effects == []


@pytest.mark.parametrize(
    "fault", ["replacement", "pid-reuse", "missing", "dead", "pin-reset"]
)
def test_preparation_split_never_tolerates_loss_or_reset_of_original_pin(
    fault: str,
) -> None:
    """One observed original actor cannot be replaced, recovered or recharged."""
    runtime = PreparationRuntime(Clock(), fault=fault)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.effects == []


def test_launch_work_remains_inside_preparation_from_phase_entry() -> None:
    """Starting observation later cannot move the absolute preparation boundary."""
    clock = Clock()
    clock.sleep(1.5)
    runtime = PreparationRuntime(clock, prepared_at=2.1)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert clock.now() == 2
    assert runtime.effects == []


@pytest.mark.parametrize("receipt", [None, True, -1, 100, math.nan, math.inf])
def test_preparation_requires_a_current_finite_original_pin_receipt(
    receipt: float | None,
) -> None:
    """Missing, stale, future or malformed pin clocks never admit native input."""
    clock = Clock()

    class InvalidReceipt(PreparationRuntime):
        """Preserve actual actor state while corrupting only its pin receipt."""

        def observe(self) -> Observation:
            """Return an invalid boundary only once an emulator exists."""
            row = super().observe()
            return dataclasses.replace(row, emulator_pinned_at=receipt)

    runtime = InvalidReceipt(clock)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.effects == []


@pytest.mark.parametrize("initial", [2, 2.1])
def test_expired_preparation_never_starts_first_use_observation(initial: float) -> None:
    """Work already spent launching remains charged before the first callback."""
    clock = Clock()
    clock.sleep(initial)
    runtime = PreparationRuntime(clock)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.observations == 0
    assert runtime.effects == []


@pytest.mark.parametrize("budget", ["exit", "preparation"])
@pytest.mark.parametrize("value", [0, -1, math.inf, math.nan])
def test_unbounded_or_nonpositive_deadlines_are_rejected(
    budget: str, value: float
) -> None:
    """Refuse deadlines that cannot bound an owned lifecycle operation."""
    with pytest.raises(ValueError, match=r"\S"):
        ExitBudgets(**{budget: value})
