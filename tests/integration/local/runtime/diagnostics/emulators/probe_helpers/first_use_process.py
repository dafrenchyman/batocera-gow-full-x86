"""Produce bounded real child output for first-use diagnostic retention tests."""

import json
import sys
import time
from pathlib import Path


def main() -> None:
    """Either complete with the exact response or outlive the unchanged deadline."""
    if Path(__file__).with_suffix(".timeout").exists():
        sys.stdout.write("private helper partial output\n")
        sys.stdout.flush()
        sys.stderr.write("private helper diagnostic\n")
        sys.stderr.flush()
        time.sleep(30)
        return
    sys.stdout.write(
        json.dumps(
            {
                "schema": 1,
                "event": "first_use",
                "status": "passed",
                "action": "decline-quickstart-browser",
                "guest_input": False,
            }
        )
        + "\n"
    )
    sys.stdout.flush()


if __name__ == "__main__":
    main()
