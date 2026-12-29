"""Immutable observations, borrowed operations and finite transition budgets."""

import math
from dataclasses import dataclass
from typing import Protocol

from batocera_gow.runtime.emulators.identity import ProcessIdentity


class TransitionError(RuntimeError):
    """A stock launch, native chord or pinned-process exit observation failed."""


class BlankCheckpointError(TransitionError):
    """The owned display capture succeeded but did not contain rendered output."""

    def __init__(self) -> None:
        """Report the rejected frame without including private capture details."""
        super().__init__("Emulator output became blank at exit barrier")


@dataclass(frozen=True)
class Observation:
    """Independent runtime observations at a single monotonic instant."""

    emulator: ProcessIdentity | None
    alive: bool
    launcher_code: int | None
    active_pid: int | None
    core_loaded: bool
    rendered_content: bool
    transport_ready: bool = False
    forced_teardown: bool = False
    emulator_termination: str | None = None
    backend_display: dict[str, object] | None = None
    emulator_pinned_at: float | None = None


class Runtime(Protocol):
    """Borrowed native operations; no final-key or exit-command operation exists."""

    def observe(self) -> Observation:
        """Observe actual processes, display, core and stock readiness."""
        ...

    def checkpoint(self, name: str) -> dict[str, object]:
        """Capture the authenticated owned display, or raise."""
        ...

    def guide_start(self) -> bool:
        """Press/release owned native controls; return whether both completed."""
        ...

    def permission(self) -> None:
        """Require the coordinator's current inspection/discovery lease."""
        ...


class Clock(Protocol):
    """Inject monotonic seconds and bounded observation intervals."""

    def now(self) -> float:
        """Return monotonic seconds."""
        ...

    def sleep(self, seconds: float) -> None:
        """Wait for the requested bounded interval in seconds."""
        ...


@dataclass(frozen=True)
class ExitBudgets:
    """Finite seconds for optional preparation, output and shortcut exit."""

    startup: float = 40
    before_chord: float = 2
    exit: float = 15
    poll: float = 0.05
    preparation: float | None = None

    def __post_init__(self) -> None:
        """Reject budgets that cannot enforce positive finite deadlines.

        Raises:
            ValueError: If any interval is nonpositive or nonfinite.
        """
        if any(
            not math.isfinite(value) or value <= 0
            for value in (
                self.startup,
                self.before_chord,
                self.exit,
                self.poll,
            )
        ):
            message = "Exit deadlines must be positive finite seconds"
            raise ValueError(message)
        if self.preparation is not None and (
            not math.isfinite(self.preparation) or self.preparation <= 0
        ):
            message = "Emulator preparation deadline must be positive and finite"
            raise ValueError(message)
