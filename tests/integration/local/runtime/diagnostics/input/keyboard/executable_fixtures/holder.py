"""Run the fixed production holder on a pipe, never a UInput descriptor.

Only the unavailable creator open/ioctls/sysname are modeled. Production seed,
confinement, signal handlers, edge grammar, event writes and finally all run.
"""

import fcntl
import json
import os
import socket
import sys
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.input.keyboard import holder as keyboard
from batocera_gow.runtime.diagnostics.input.keyboard import protocol
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.lease import require_input_lease


class LeaseObservation:
    """Checkpoint actual lease I/O without treating open as successful validation."""

    def __init__(self, connection: socket.socket, fault: str) -> None:
        """Borrow the observation socket and capture the unpatched open boundary."""
        self.connection = connection
        self.fault = fault
        self.remaining = 2 if fault == "renewed-lease" else 1
        self.identity: list[int] = []
        self.original_open = os.open

    def report(self, stage: str, **details: object) -> None:
        """Publish observed inode identity and the actual validation outcome."""
        self.connection.send(
            json.dumps({"stage": stage, "identity": self.identity, **details}).encode()
        )

    def resume(self) -> None:
        """Require explicit parent release within the original three-second bound."""
        if self.connection.recv(16) != b"continue":
            message = "Lease observation handshake closed"
            raise RuntimeError(message)

    def validate(self, path: Path) -> None:
        """Observe completed real validation, then pause before another lease read."""
        try:
            require_input_lease(path)
        except (OSError, ValueError, DiagnosticError) as error:
            if self.remaining:
                self.report("refused", error=type(error).__name__, reason=str(error))
            raise
        if self.remaining:
            self.report("validated")
            if self.fault in ("renewed-lease", "renewed-lease-before-read"):
                self.resume()
            self.remaining -= 1

    def open(self, path: str | os.PathLike[str], flags: int) -> int:
        """Observe the real opened inode; only the race control pauses before read."""
        descriptor = self.original_open(path, flags)
        if Path(path).name == "lease" and self.remaining:
            info = os.fstat(descriptor)
            self.identity[:] = [info.st_dev, info.st_ino]
            if self.fault == "renewed-lease-before-read":
                self.report("opened")
                self.resume()
        return descriptor


def main() -> None:
    """Use inherited ordinary descriptors and an owned root lease."""
    channel, writer = int(sys.argv[1]), int(sys.argv[2])
    protocol.HOME = Path(sys.argv[3])
    with socket.socket(fileno=int(sys.argv[4])) as observation:
        observation.settimeout(3)
        lease = LeaseObservation(observation, sys.argv[5])

        def open_boundary(path: str | os.PathLike[str], flags: int) -> int:
            if path == "/dev/uinput":
                return os.dup(writer)
            return lease.open(path, flags)

        with (
            patch.object(os, "open", open_boundary),
            patch.object(keyboard, "require_input_lease", lease.validate),
            patch.object(fcntl, "ioctl", return_value=0),
            patch.object(keyboard, "sysname", return_value="input-local-keyboard"),
        ):
            try:
                keyboard.run_holder(channel)
            except InterruptedError:
                # The holder must still execute production finally on lease loss.
                pass
            finally:
                os.close(writer)


if __name__ == "__main__":
    main()
