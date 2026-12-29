"""Run the production finite diagnostic over real Unix peers and owned resources.

Only stock processes, kernel input syscalls and udev notifications are modeled.
The service, generation constructor/cleanup and all eight diagnostic steps remain
production code. Ordinary files/pipes stand for devices, never native acceptance.
"""

import json
import sys
import tempfile
from pathlib import Path

from tests.integration.local.runtime.input.transport import children, display, fixture


def main() -> None:
    """Keep every model effect in actual owned fixture files and processes."""
    role = sys.argv[1]
    if role == "display":
        display.display(
            channel_fd=int(sys.argv[2]),
            final_fd=int(sys.argv[3]),
            log_fd=int(sys.argv[4]),
            receiver=(Path(sys.argv[5]), Path(sys.argv[6])),
            extra=Path(sys.argv[7]),
        )
    elif role == "holder":
        children.holder(int(sys.argv[2]), int(sys.argv[3]))
    elif role == "final-consumer":
        children.final_consumer(Path(sys.argv[2]))
    elif role == "api":
        children.api(int(sys.argv[2]), [int(value) for value in sys.argv[3:]])
    else:
        with tempfile.TemporaryDirectory(
            prefix="native-transport-lifecycle-", dir="/run"
        ) as directory:
            sys.stdout.write(json.dumps(fixture.run(Path(directory), role)))


if __name__ == "__main__":
    main()
