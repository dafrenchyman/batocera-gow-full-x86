"""Supply a deterministic broker clock and harmless owned child processes."""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import batocera_gow.runtime.input.child_process as input_child_process


class Clock:
    """Advance only when the worker requests a readiness delay."""

    def __init__(self) -> None:
        """Start the deterministic clock at zero seconds."""
        self.now: float = 0.0
        self.delays: list[float] = []

    def monotonic(self) -> float:
        """Return elapsed fixture seconds."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Advance readiness time without delaying the host."""
        self.delays.append(seconds)
        self.now += 10


class BrokerProcesses:
    """Run harmless children in place of the stock worker and application."""

    def __init__(self) -> None:
        """Retain children for independent post-cleanup lifetime observations."""
        self.children: list[subprocess.Popen[bytes]] = []

    def __call__(
        self,
        command: list[str],
        *,
        pass_fds: tuple[int, ...] = (),
        preexec_fn: Callable[[], None] | None = None,
    ) -> subprocess.Popen[bytes]:
        """Launch only fixed Python sleepers, never the appliance command supplied."""
        del command
        child = input_child_process.start_process(
            [sys.executable, str(Path(__file__).parents[1] / "processes/sleeper.py")],
            pass_fds=pass_fds,
            preexec_fn=preexec_fn,
        )
        self.children.append(child)
        return child
