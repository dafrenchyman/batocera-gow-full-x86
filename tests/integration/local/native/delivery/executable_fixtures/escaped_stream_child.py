"""Create an escaped adopted descendant with a deterministic readiness boundary."""

import json
import os
import signal
import sys
from pathlib import Path


def main() -> None:
    """Publish this child's actual kernel lifetime before its creator exits."""
    reader, writer = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(reader)
        os.setsid()
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        fields = (
            Path("/proc/self/stat")
            .read_text(encoding="ascii")
            .rsplit(") ", 1)[1]
            .split()
        )
        Path(sys.argv[1]).write_text(
            json.dumps({"pid": os.getpid(), "start": int(fields[19])}), encoding="utf-8"
        )
        os.write(writer, b"R")
        os.close(writer)
        os.close(0)
        while True:
            signal.pause()
    os.close(writer)
    try:
        if os.read(reader, 1) != b"R":
            message = "Escaped child did not publish readiness"
            raise RuntimeError(message)
    finally:
        os.close(reader)


if __name__ == "__main__":
    main()
