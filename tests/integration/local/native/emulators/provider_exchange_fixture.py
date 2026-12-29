"""Deliver modeled renderer evidence over the real foreground observer pipes."""

import json
import sys
import time
from pathlib import Path


def main() -> int:
    """Wait for the modeled actor's evidence without acquiring native GPU proof."""
    request = json.load(sys.stdin)
    if request["action"] != "provider-observe":
        return 2
    path = Path(sys.argv[1]) / (request["case_id"] + ".json")
    deadline = time.monotonic() + request["timeout"]
    while time.monotonic() < deadline:
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            time.sleep(0.01)
        else:
            sys.stdout.buffer.write(data)
            return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
