"""Deterministic observations and clocks shared by emulator lifecycle cases."""

import dataclasses

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    ExitBudgets,
    Observation,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)
from batocera_gow.runtime.emulators.identity import ProcessIdentity


class Clock:
    """Advance deterministic monotonic time without wall-clock sleeps."""

    def __init__(self) -> None:
        """Start the monotonic fixture at zero seconds."""
        self.value: float = 0.0

    def now(self) -> float:
        """Return controlled monotonic seconds for lifecycle deadlines."""
        return self.value

    def sleep(self, seconds: float) -> None:
        """Advance fixture time by the requested polling interval."""
        self.value += seconds


class Runtime:
    """Model independent process, display and input boundaries with failure knobs."""

    def __init__(self) -> None:
        """Start one pinned emulator with independent failure controls."""
        self.emulator: ProcessIdentity = ProcessIdentity(41, 100)
        self.stage: str = "playing"
        self.effects: list[str] = []
        self.failure: str = "none"
        self.observations: int = 0
        self.chord_at: int | None = None

    def permission(self) -> None:
        """Revoke the simulated input lease only after the configured transition."""
        if self.failure == "lease-lost" and self.stage != "playing":
            message = "Input permission revoked"
            raise InterruptedError(message)

    def observe(self) -> Observation:
        """Sample process state without treating diagnostics as exit proof."""
        self.observations += 1
        playing = self.stage == "playing"
        alive = playing or self.failure == "ineffective-exit"
        identity = self.emulator
        if self.failure == "wrong-pid" and self.stage != "playing":
            identity = ProcessIdentity(42, 101)
        if self.failure == "pid-reuse" and self.stage != "playing":
            identity = ProcessIdentity(41, 101)
        code = None if alive else 0
        if self.failure == "launcher-error":
            code = 2
        if self.failure == "post-launcher-error" and not playing:
            code = 2
        if self.failure == "launcher-pending":
            code = None
        if self.failure == "live-launcher-zero" and not playing:
            alive, code = True, 0
        if self.failure in ("pre-crash", "self-exit") and self.observations >= 2:
            alive, code = False, -11 if self.failure == "pre-crash" else 0
        termination = None
        if not alive and self.failure != "missing-termination":
            termination = (
                "signaled" if self.failure == "signaled-after-chord" else "exited"
            )
        return Observation(
            identity,
            alive,
            code,
            self.emulator.pid,
            self.failure != "wrong-core",
            self.failure != "blank-output",
            self.failure != "withheld-readiness",
            self.failure == "forced-teardown" and not playing,
            emulator_termination=termination,
        )

    def checkpoint(self, name: str) -> dict[str, object]:
        """Record a capture boundary or fail without fabricating evidence."""
        self.effects.append(name)
        if self.failure == "capture-lost":
            message = "Owned capture unavailable"
            raise OSError(message)
        if self.failure == "death-during-capture" and self.stage == "playing":
            self.failure = "self-exit"
        return {"path": name + ".png"}

    def guide_start(self) -> bool:
        """Send owned exit input and record its causal barrier."""
        if self.failure == "withhold-chord":
            return False
        self.effects.append("native-guide-start")
        self.chord_at = self.observations
        self.stage = "chord"
        return True


def exercise(runtime: Runtime) -> dict[str, object]:
    """Run the public transition against controlled external observations."""
    return EmulatorLifecycle(
        runtime,
        Clock(),
        ExitBudgets(startup=1, before_chord=0.2, exit=1, poll=0.05),
    ).run()


class PreparationRuntime(Runtime):
    """Model one finite preparation and immutable original-actor pin."""

    def __init__(
        self,
        clock: Clock,
        *,
        prepared_at: float = 0.1,
        first_use: float = 0,
        render_after: float = 0,
        fault: str = "none",
    ) -> None:
        """Borrow a phase clock and independently controlled stage durations."""
        super().__init__()
        self.clock: Clock = clock
        self.prepared_at: float = prepared_at
        self.first_use: float = first_use
        self.render_after: float = render_after
        self.fault: str = fault
        self.pinned_at: float | None = None
        self.pinned_observations: int = 0

    def observe(self) -> Observation:
        """Charge first-use work from the pin, never from callback completion."""
        row = super().observe()
        if self.clock.now() < self.prepared_at:
            return dataclasses.replace(
                row,
                emulator=None,
                alive=False,
                active_pid=None,
                core_loaded=False,
                rendered_content=False,
            )
        if self.pinned_at is None:
            self.pinned_at = self.clock.now()
            self.clock.sleep(self.first_use)
        self.pinned_observations += 1
        row = dataclasses.replace(
            row,
            emulator_pinned_at=self.pinned_at,
            rendered_content=self.clock.now() >= self.pinned_at + self.render_after,
        )
        if self.pinned_observations > 1 and self.stage == "playing":
            if self.fault == "replacement":
                row = dataclasses.replace(row, emulator=ProcessIdentity(42, 101))
            elif self.fault == "pid-reuse":
                row = dataclasses.replace(row, emulator=ProcessIdentity(41, 101))
            elif self.fault == "missing":
                row = dataclasses.replace(row, emulator=None)
            elif self.fault == "dead":
                row = dataclasses.replace(row, alive=False)
            elif self.fault == "pin-reset":
                row = dataclasses.replace(row, emulator_pinned_at=self.clock.now())
        return row


def preparation_transition(runtime: PreparationRuntime) -> dict[str, object]:
    """Exercise selected-Xenia accounting from its original phase-entry clock."""
    return EmulatorLifecycle(
        runtime=runtime,
        clock=runtime.clock,
        budgets=ExitBudgets(
            preparation=2, startup=1, before_chord=0.2, exit=1, poll=0.05
        ),
        preparation_started=0,
    ).run()
