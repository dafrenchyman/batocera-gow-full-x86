"""Create a fast-exiting intermediate and a detached SIGTERM-ignoring leaf."""

import json
import os
import signal
import sys
import time
from pathlib import Path


def main() -> None:
    """Publish the process tree only after the supervising stdin handshake."""
    marker = Path(sys.argv[1])
    completion = sys.argv[2]
    assert sys.stdin.readline() == "go\n"
    root = os.getpid()
    if os.fork():
        if completion == "normal":
            while not marker.exists():
                time.sleep(0.001)
            os._exit(23)
        time.sleep(60)
    middle = os.getpid()
    if os.fork():
        os._exit(0)
    os.setsid()
    null = os.open(os.devnull, os.O_RDWR)
    for number in (0, 1, 2):
        os.dup2(null, number)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    temporary = marker.with_suffix(".tmp")
    temporary.write_text(json.dumps([root, middle, os.getpid()]), encoding="utf-8")
    temporary.replace(marker)
    time.sleep(60)


if __name__ == "__main__":
    main()
