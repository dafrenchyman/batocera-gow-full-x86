"""Observe one pinned emulator through readiness, native input and natural exit."""

import math
from collections.abc import Callable, Iterator

from batocera_gow.runtime.emulators.identity import ProcessIdentity

from .contracts import (
    BlankCheckpointError,
    Clock,
    ExitBudgets,
    Observation,
    Runtime,
    TransitionError,
)


class EmulatorLifecycle:
    """Require live output, a native chord and observed same-process exit.

    Runtime owns and pins resources; this class never terminates a process.
    A caller must independently release input and clean up on every outcome.
    """

    def __init__(
        self,
        runtime: Runtime,
        clock: Clock,
        budgets: ExitBudgets,
        *,
        preparation_started: float | None = None,
        before_output: Callable[[float], None] | None = None,
    ) -> None:
        """Borrow runtime operations and a clock for the supplied exit budgets.

        Args:
            runtime: Pinned-process observations and owned native input operations.
            clock: Monotonic time and waiting operations.
            budgets: Positive finite transition limits, in seconds.
            preparation_started: Phase-entry monotonic time, before launch work.
            before_output: Required observations within this same startup deadline.
        """
        self.runtime: Runtime
        self.clock: Clock
        self.budgets: ExitBudgets
        self.runtime, self.clock, self.budgets = runtime, clock, budgets
        self.startup_timing: dict[str, float] | None = None
        self.preparation_started: float | None = preparation_started
        self.before_output = before_output
        self.exit_deadline: float | None = None

    def _startup_deadline(self) -> float:
        """Anchor optional preparation at phase entry, otherwise use normal startup."""
        clock, budgets = self.clock, self.budgets
        started = (
            clock.now()
            if self.preparation_started is None
            else self.preparation_started
        )
        if (
            not math.isfinite(started)
            or isinstance(started, bool)
            or started > clock.now()
            or (self.preparation_started is not None and budgets.preparation is None)
        ):
            message = "Invalid emulator preparation phase entry"
            raise TransitionError(message)
        deadline = started + (
            budgets.startup if budgets.preparation is None else budgets.preparation
        )
        if budgets.preparation is not None:
            self.startup_timing = {
                "preparation_started": started,
                "preparation_deadline": deadline,
            }
        return deadline

    def _check_startup_deadline(self, deadline: float) -> None:
        """Reject expired selected preparation/render work before another callback."""
        if self.startup_timing is not None and self.clock.now() >= deadline:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)

    def _observe_startup_deadline(self, row: Observation, deadline: float) -> float:
        """Transition once at the original validated pin, never after first use."""
        timing = self.startup_timing
        if timing is None:
            return deadline
        if "emulator_pinned" in timing:
            if (
                row.emulator is None
                or row.emulator_pinned_at != timing["emulator_pinned"]
            ):
                message = "Original emulator pin disappeared or changed"
                raise TransitionError(message)
        elif row.emulator is not None:
            pinned_at = row.emulator_pinned_at
            if (
                pinned_at is None
                or isinstance(pinned_at, bool)
                or not math.isfinite(pinned_at)
                or not timing["preparation_started"] <= pinned_at < deadline
                or pinned_at > self.clock.now()
            ):
                message = "Original emulator pin missed preparation boundary"
                raise TransitionError(message)
            deadline = pinned_at + self.budgets.startup
            timing["emulator_pinned"] = pinned_at
            timing["render_deadline"] = deadline
        self._check_startup_deadline(deadline)
        return deadline

    @staticmethod
    def _pin_startup_observation(
        row: Observation, pinned: ProcessIdentity | None
    ) -> ProcessIdentity | None:
        """Retain the first emulator identity and refuse launcher or actor loss."""
        if row.forced_teardown or row.launcher_code is not None:
            message = "Launcher exited before native chord"
            raise TransitionError(message)
        if row.emulator is not None:
            if pinned is None:
                pinned = row.emulator
            if row.emulator != pinned or not row.alive:
                message = "Pinned emulator changed or died before chord"
                raise TransitionError(message)
        return pinned

    def _ready_output(self) -> Iterator[tuple[ProcessIdentity, float]]:
        """Yield continuously live output for the same pinned emulator."""
        runtime, clock, budgets = self.runtime, self.clock, self.budgets
        deadline = self._startup_deadline()
        if self.before_output is not None:
            self.before_output(deadline)
            if clock.now() >= deadline:
                message = "Emulator transition deadline expired"
                raise TransitionError(message)
        pinned: ProcessIdentity | None = None
        ready_since: float | None = None
        while True:
            runtime.permission()
            self._check_startup_deadline(deadline)
            row = runtime.observe()
            pinned = self._pin_startup_observation(row, pinned)
            deadline = self._observe_startup_deadline(row, deadline)
            output = (
                pinned is not None
                and row.alive
                and row.active_pid == pinned.pid
                and row.core_loaded
                and row.rendered_content
                and row.transport_ready
            )
            if output and pinned is not None:
                if ready_since is None:
                    ready_since = clock.now()
                if clock.now() - ready_since >= budgets.before_chord:
                    if self.startup_timing is not None:
                        self.startup_timing["output_ready"] = clock.now()
                    yield pinned, deadline
                    ready_since = None
            else:
                ready_since = None
            self.pause(deadline)

    def _capture_live_output(
        self, pinned: ProcessIdentity, *, name: str = "emulator-before-exit"
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Capture then recheck the same live emulator at the input boundary."""
        runtime = self.runtime
        before = runtime.checkpoint(name)
        # Capture may block or race an exit. Re-observe at the injection boundary.
        row = runtime.observe()
        if (
            row.emulator != pinned
            or not row.alive
            or row.launcher_code is not None
            or row.active_pid != pinned.pid
            or not row.core_loaded
            or not row.rendered_content
            or not row.transport_ready
            or row.forced_teardown
        ):
            message = "Emulator lost live/output barrier during capture"
            raise TransitionError(message)
        # Retain the final pre-chord sample, not output observed during shutdown.
        display: dict[str, object] = {
            "active_pid": pinned.pid,
            "exact_core_loaded": True,
            "rendered_content": True,
            "live": True,
            **(row.backend_display or {}),
        }
        return before, display

    def _wait_for_exit(self, pinned: ProcessIdentity) -> None:
        """Observe bounded same-process death without forcing teardown."""
        runtime, clock, budgets = self.runtime, self.clock, self.budgets
        deadline = clock.now() + budgets.exit
        while True:
            runtime.permission()
            row = runtime.observe()
            if row.emulator != pinned or row.forced_teardown:
                message = "Exit process identity changed or was forcibly torn down"
                raise TransitionError(message)
            if row.launcher_code is not None and row.launcher_code != 0:
                message = "Stock launcher failed after chord"
                raise TransitionError(message)
            if not row.alive and row.launcher_code == 0:
                self.exit_deadline = deadline
                break
            if row.launcher_code == 0 and row.alive:
                message = "Launcher completed while pinned emulator remained live"
                raise TransitionError(message)
            self.pause(deadline)

    def run(self) -> dict[str, object]:
        """Require live output, one native chord and the pinned emulator's exit.

        Returns:
            Nonprivate process, display, input and capture evidence.

        Raises:
            TransitionError: If readiness, input or exit proof fails.
        """
        ready = self._ready_output()
        while True:
            pinned, deadline = next(ready)
            self.runtime.permission()
            try:
                before, display = self._capture_live_output(pinned)
            except BlankCheckpointError:
                continue
            if self.clock.now() >= deadline:
                message = "Emulator transition deadline expired"
                raise TransitionError(message)
            break
        self.runtime.permission()
        if self.runtime.guide_start() is not True:
            message = "Native Guide+Start press/release incomplete"
            raise TransitionError(message)
        self._wait_for_exit(pinned)
        result: dict[str, object] = {
            "emulator": {"pid": pinned.pid, "start": pinned.start},
            "stock_launch_display": display,
            "live_before_chord_seconds": self.budgets.before_chord,
            "native_guide_start": True,
            "same_emulator_exited": True,
            "launcher_code": 0,
            "forced_teardown": False,
            "captures": [before],
        }
        if self.startup_timing is not None:
            result["startup_timing"] = self.startup_timing
        return result

    def pause(self, deadline: float) -> None:
        """Wait one poll interval without crossing an expired deadline.

        Args:
            deadline: Absolute monotonic transition deadline, in seconds.

        Raises:
            TransitionError: If the deadline expires before or during the wait.
        """
        remaining = deadline - self.clock.now()
        if remaining <= 0:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)
        self.clock.sleep(min(self.budgets.poll, remaining))
        if self.clock.now() >= deadline:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)
