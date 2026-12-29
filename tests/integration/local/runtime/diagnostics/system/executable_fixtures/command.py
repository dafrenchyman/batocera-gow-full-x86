"""Maintained command process fixture with owned cleanup."""

import os
import signal
import sys
import time


def _command_child() -> int:
    """Emit binary original output and run the requested child mode."""
    os.write(1, b"child stdout\x00\xff\n")
    os.write(2, b"original child stderr\x00\xfe\n")
    if sys.argv[1] == "signal-parent":
        os.kill(os.getppid(), signal.SIGTERM)
        time.sleep(10)
        return 0
    if sys.argv[1] == "hang":
        time.sleep(10)
        return 0
    return int(sys.argv[1])


if __name__ == "__main__":
    raise SystemExit(_command_child())
