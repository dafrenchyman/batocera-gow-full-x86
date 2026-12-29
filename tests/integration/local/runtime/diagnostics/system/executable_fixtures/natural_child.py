"""Maintained natural child process fixture with owned cleanup."""

import os
import sys
import time
from pathlib import Path


def natural_wait_fixture(directory: Path, action: str, mode: str) -> int:
    """Keep the actual inherited stderr open until the waiter lets it finish."""
    release = directory / "release-writer"
    closed = directory / "writer-closed"
    if action == "natural-leader":
        os.write(2, b"registry leader stderr\n")
        if mode == "already-closed" or os.fork() != 0:
            return 0
        os.close(1)
        deadline = time.monotonic() + 5
        while not release.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        if release.exists():
            os.write(2, b"late inherited stderr\x00\xfd\n")
            os.close(2)
            closed.touch()
        os._exit(0)

    os.write(1, b"independent waiter stdout\n")
    os.write(2, b"independent waiter stderr\n")
    if mode == "waiter-timeout":
        time.sleep(5)
        return 1
    if mode == "still-open":
        return 0
    release.touch()
    deadline = time.monotonic() + 5
    while not closed.exists() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not closed.exists():
        return 1
    return 41 if mode == "waiter-refused" else 0


if __name__ == "__main__":
    raise SystemExit(natural_wait_fixture(Path(sys.argv[2]), sys.argv[1], sys.argv[3]))
