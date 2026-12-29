"""Produce bounded binary image-save output and controlled failure modes."""

import os
import sys
import time
from pathlib import Path


def main() -> None:
    """Record the child PID beside the copied script for cleanup assertions."""
    Path(__file__).with_suffix(".pid").write_text(str(os.getpid()), encoding="utf-8")
    mode, operation, action, image = sys.argv[1:]
    assert (operation, action) == ("image", "save")
    assert image == "sha256:fixture" or (
        image.startswith("sha256:") and len(image) == 71
    )
    if mode in ("raw-limit", "raw-over", "encoded-over"):
        count = 4096 + int(mode == "raw-over")
        data = os.urandom(count) if mode == "encoded-over" else b"\0" * count
        os.write(1, data)
        if mode == "raw-over":
            time.sleep(60)
        return
    if mode != "empty-timeout":
        os.write(1, b"archive\x00\xff\n")
    if mode == "closed-timeout":
        os.close(1)
    if mode == "busy-timeout":
        while True:
            os.write(1, b"\0" * 1024)
            time.sleep(0.01)
    if mode in ("timeout", "closed-timeout", "empty-timeout"):
        time.sleep(60)
    if mode == "failure":
        sys.stderr.write("synthetic-private-diagnostic\n")
        raise SystemExit(17)


if __name__ == "__main__":
    main()
