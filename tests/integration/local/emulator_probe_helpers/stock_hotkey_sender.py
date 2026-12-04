#!/usr/bin/env python3
"""Model stock43's sender delays and exact event bytes, without kernel input."""

import json
import os
import struct
import sys
import time
from pathlib import Path


def main() -> int:
    """Read test data beside the copied script and emit its configured events."""
    if sys.argv[1:] != ["--send", "menu"]:
        return 2
    raw: object = json.loads(Path(__file__).with_suffix(".json").read_bytes())
    if not isinstance(raw, dict):
        message = "Sender fixture object required"
        raise TypeError(message)
    values: dict[str, object] = {str(key): value for key, value in raw.items()}
    marker, event_pipe, events = (
        values["marker"],
        values["event_pipe"],
        values["events"],
    )
    ready_pipe = values["ready_pipe"]
    returncode = values["returncode"]
    if (
        not isinstance(marker, str)
        or not isinstance(ready_pipe, str)
        or not isinstance(event_pipe, str)
        or not isinstance(events, list)
        or not isinstance(returncode, int)
    ):
        message = "Sender fixture values malformed"
        raise TypeError(message)
    if values["fast_exit"]:
        return 0
    Path(marker).write_text(str(os.getpid()), encoding="utf-8")
    ready = os.open(ready_pipe, os.O_WRONLY)
    try:
        os.write(ready, b"R")
    finally:
        os.close(ready)
    descriptor = os.open(event_pipe, os.O_WRONLY)
    try:
        # The actual stock sender pauses for device discovery and key duration.
        time.sleep(0.1)
        for event in events:
            if not isinstance(event, list) or len(event) != 3:
                message = "Sender fixture event malformed"
                raise TypeError(message)
            kind, code, value = event
            if not all(isinstance(item, int) for item in (kind, code, value)):
                message = "Sender fixture event values malformed"
                raise TypeError(message)
            os.write(descriptor, struct.pack("llHHi", 0, 0, kind, code, value))
        time.sleep(0.3)
    finally:
        os.close(descriptor)
    return returncode


if __name__ == "__main__":
    raise SystemExit(main())
