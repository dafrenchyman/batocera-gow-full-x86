#!/usr/bin/env python3
"""Record the owned transport PID before deliberately exceeding its deadline."""

import os
import time
from pathlib import Path


def main() -> None:
    """Expose the exact process identity used by the timeout cleanup assertion."""
    Path(os.environ["NATIVE_TEST_PID"]).write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(60)


if __name__ == "__main__":
    main()
