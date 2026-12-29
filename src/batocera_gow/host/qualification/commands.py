"""Finite host commands through the sole owned process and pipe boundary."""

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native_request import Exchange, RequestError, exchange


class ProcessCleanupError(NativeError):
    """Report an unresolved owned supervisor without raw argv or diagnostics."""

    def __init__(self, group: int) -> None:
        """Retain its owned session identifier for deliberate descendant recovery."""
        self.group: int = group
        super().__init__("Owned local process cleanup unresolved")


class SystemProcesses:
    """Run finite host children through the canonical owned stream boundary."""

    def __init__(self) -> None:
        """Retain original private exchange facts for the owning caller."""
        self.last_exchange: Exchange | None = None

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout: float,
        data: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Require independent target exit, both pipe EOFs and descendant cleanup."""
        self.last_exchange = None
        try:
            completed = exchange(
                command,
                b"" if data is None else data.encode(),
                cwd=cwd,
                environment=environment,
                timeout=timeout,
                max_response_bytes=1024**2,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            original = error.__cause__
            if isinstance(original, (TimeoutError, subprocess.TimeoutExpired)):
                raise subprocess.TimeoutExpired(
                    command,
                    timeout,
                    output=error.exchange.stdout,
                    stderr=error.exchange.stderr,
                ) from error
            if isinstance(original, OSError) and original.errno is not None:
                raise OSError(
                    original.errno,
                    "Owned local command could not start",
                    command[0],
                ) from error
            if error.exchange.facts.get("settled") is not True:
                role = record(error.exchange.facts.get("supervisor_role"))
                raise ProcessCleanupError(int(str(role.get("pid")))) from error
            raise
        self.last_exchange = completed
        return subprocess.CompletedProcess(
            command,
            int(str(completed.facts["returncode"])),
            completed.stdout.decode(errors="replace"),
            completed.stderr.decode(errors="replace"),
        )
