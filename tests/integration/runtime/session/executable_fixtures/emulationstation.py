#!/usr/bin/python3
"""Record frontend launches and perform the selected lifecycle scenario."""

import json
import os
import signal
import sys
import time
from pathlib import Path


def main() -> int:
    """Apply a fixture flag or signal behavior without changing frontend argv."""
    root = Path(os.environ["FIXTURE"])
    launches = root / "launches"
    with launches.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(sys.argv) + "\n")
    action = os.environ["FIXTURE_ES_ACTION"]
    if action == "exit":
        return 7
    if action == "ignore-term":
        (root / "es.pid").write_text(str(os.getpid()), encoding="utf-8")
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(60)
    elif action in {"restart.please", "suspend-once"}:
        if len(launches.read_text(encoding="utf-8").splitlines()) == 1:
            flag = "suspend.please" if action == "suspend-once" else action
            (root / flag).touch()
    else:
        (root / action).touch()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
