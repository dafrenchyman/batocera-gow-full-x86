"""Real child faults for resolution evidence, never native mode proof."""

import os
import sys
import time
from pathlib import Path


def main() -> int:
    """Leave original partial response and stream bytes until the parent timeout."""
    if sys.argv[1] == "outputs":
        print(sys.argv[2])  # noqa: T201 - synthetic backend output is the child protocol.
        return 0
    receipt = Path(os.environ["GOW_RESOLUTION_RECEIPT_DIR"]) / "outcome-partial.json"
    receipt.write_bytes(b'{"stage":')
    receipt.chmod(0o600)
    os.write(1, b"original partial stdout\x00\xff\n")
    os.write(2, b"original partial stderr\x00\xfe\n")
    time.sleep(10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
