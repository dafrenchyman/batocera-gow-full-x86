"""Write actual terminal child output only after the owned admission gate."""

import sys
import time
from pathlib import Path


def main() -> int:
    """Fail with caller-selected output, without any application implementation."""
    gate = Path(sys.argv[1])
    deadline = time.monotonic() + 5
    while not gate.exists():
        if time.monotonic() >= deadline:
            return 8
        time.sleep(0.01)
    sys.stdout.write("discarded-prefix\n" + "x" * 32768 + "\n" + sys.argv[2] + "\n")
    sys.stdout.flush()
    return 7


if __name__ == "__main__":
    raise SystemExit(main())
