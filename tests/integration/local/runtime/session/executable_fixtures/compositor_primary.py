"""Model an owned primary exiting before the compositor releases its resources."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import FrameType


def main() -> int:
    """Keep primary argv, parentage and exit status real at the session boundary."""
    gate = Path(os.environ["GOW_TEST_PRIMARY_GATE"])
    mode = os.environ["GOW_TEST_PRIMARY_MODE"]
    if sys.argv[1] == "native-client":
        gate.with_suffix(".ready").write_text(str(os.getpid()), encoding="ascii")
        deadline = time.monotonic() + 5
        while not mode.startswith("primary-short") and not gate.exists():
            if time.monotonic() >= deadline:
                return 8
            time.sleep(0.005)
        return 7 if mode.endswith("7") else 0

    def stop(_number: int, _frame: FrameType | None) -> None:
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    child = subprocess.Popen(  # noqa: S603 - fixed host interpreter and owned copied fixture.
        [
            sys.executable,
            sys.argv[2],
            "native-client",
            "/usr/bin/emulationstation-standalone",
        ],
        env=os.environ,
    )
    try:
        status = child.wait(timeout=6)
        gate.with_suffix(".withdrawn").touch()
        if mode == "primary-compositor-live":
            time.sleep(10)
        # Real compositor teardown can outlive an input-monitor interval.
        time.sleep(0.08)
        return status
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)


if __name__ == "__main__":
    raise SystemExit(main())
