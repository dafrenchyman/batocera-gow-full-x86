"""Real pinned child observations borrowed by lifecycle process-exit cases."""

import dataclasses
import os
import select
import signal
import subprocess
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import Observation
from batocera_gow.runtime.diagnostics.emulators.lifecycle.termination import (
    stock_termination,
)
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.output import PrivateOutput

from .fixtures import Runtime

EXECUTABLE_FIXTURES = Path(__file__).with_name("executable_fixtures")


class ProcessRuntime(Runtime):
    """Use real pidfds and filesystem readiness at the same public boundary."""

    def __init__(self, child: subprocess.Popen[bytes], ready: Path) -> None:
        """Pin the owned child with a pidfd and borrow its readiness path."""
        super().__init__()
        self.child: subprocess.Popen[bytes]
        self.ready: Path
        self.child, self.ready = child, ready
        self.descriptor: int = os.pidfd_open(child.pid)
        self.emulator: ProcessIdentity = ProcessIdentity(child.pid, 1)
        self.emulator_pinned_at: float | None = None
        self.sent: bool = False

    def observe(self) -> Observation:
        """Observe real pidfd liveness and launcher completion independently."""
        row = super().observe()
        alive = not bool(select.select([self.descriptor], [], [], 0)[0])
        code = self.child.poll()
        termination = None
        if code is not None:
            termination = "signaled" if code < 0 else "exited"
        return dataclasses.replace(
            row,
            alive=alive,
            launcher_code=code,
            rendered_content=self.ready.is_file(),
            emulator_termination=termination,
            emulator_pinned_at=self.emulator_pinned_at,
        )

    def guide_start(self) -> bool:
        """Send the exit request through the owned child's input pipe."""
        # This is a host process seam, not synthetic native input proof.
        super().guide_start()
        stream = self.child.stdin
        if stream is None:
            message = "Process fixture has no owned input channel"
            raise RuntimeError(message)
        stream.write(b"exit\n")
        stream.flush()
        self.child.wait(timeout=2)
        return True


class DiagnosticProcessRuntime(ProcessRuntime):
    """Keep real process exit independent of rejected private diagnostics."""

    def __init__(
        self, child: subprocess.Popen[bytes], ready: Path, output: PrivateOutput
    ) -> None:
        """Borrow the private output consumer alongside the pinned child."""
        super().__init__(child, ready)
        self.output: PrivateOutput = output

    def observe(self) -> Observation:
        """Attach only complete private diagnostics to actual process state."""
        row = super().observe()
        complete = (
            self.output.read_complete(timeout=2)
            if row.launcher_code is not None
            else None
        )
        return dataclasses.replace(
            row,
            emulator_termination=(
                stock_termination(complete).kind if complete is not None else None
            ),
        )


class SignaledProcessRuntime(ProcessRuntime):
    """Track a test-sent signal even when the launcher normalizes its status."""

    def observe(self) -> Observation:
        """Keep teardown attribution even when the launcher normalizes status."""
        row = super().observe()
        return dataclasses.replace(
            row,
            launcher_code=0 if not row.alive else None,
            forced_teardown=self.sent,
        )

    def guide_start(self) -> bool:
        """Terminate only the pinned child and record the forced teardown."""
        Runtime.guide_start(self)
        self.sent: bool = True
        signal.pidfd_send_signal(self.descriptor, signal.SIGTERM)
        self.child.wait(timeout=2)
        return True
