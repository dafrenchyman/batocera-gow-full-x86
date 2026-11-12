#!/usr/bin/env python3
"""Signal an unsafe stock launch after a failed prefix-readiness check."""

import os
from pathlib import Path


def main() -> int:
    """Create an externally observable launch effect in disposable state."""
    Path(os.environ["XENIA_FIXTURE_LAUNCHED"]).write_text(
        "stock launcher ran\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
