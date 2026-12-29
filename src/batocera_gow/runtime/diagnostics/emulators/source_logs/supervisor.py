"""Start stock under the dedicated subreaper without leaking control descriptors."""

import json
import os
import socket
import subprocess
import sys

from batocera_gow.runtime.input.process_pins import process_stat

from .adoption import become_subreaper, wait_owned
from .protocol import report


def main() -> int:
    """Run the subreaper before stock creation, with no stock control FD leak."""
    with socket.socket(fileno=int(sys.argv[1])) as channel:
        channel.set_inheritable(False)
        with os.fdopen(int(sys.argv[2]), "rb") as settings:
            environment = json.load(settings)
        try:
            become_subreaper()
            command = sys.argv[3:]
            child = subprocess.Popen(command, env=environment)  # noqa: S603 - validated stock argv.
        except OSError as error:
            report(channel, ["error", error.errno])
            return 1
        # The unreaped child cannot be replaced before this pidfd and start pin.
        pin = None
        force = False
        try:
            pin = os.pidfd_open(child.pid)
            report(
                channel=channel,
                values=["start", child.pid, process_stat(child.pid)[1]],
                pin=pin,
            )
        except OSError as error:
            force = True
            report(channel, ["error", error.errno])
        finally:
            if pin is not None:
                os.close(pin)
        # Only stock actors can keep the launcher's stdout/stderr pipe open.
        for descriptor in (0, 1, 2):
            os.close(descriptor)
        child.returncode = wait_owned(channel=channel, pid=child.pid, force=force)
        return int(force)


if __name__ == "__main__":
    raise SystemExit(main())
