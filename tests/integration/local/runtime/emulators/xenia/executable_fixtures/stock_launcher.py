#!/usr/bin/env python3
"""Record the stock-launch boundary after the real readiness entry point."""

import json
import os
import sys
from pathlib import Path


def main() -> int:
    """Create an externally observable launch effect in disposable state."""
    Path(os.environ["XENIA_FIXTURE_LAUNCHED"]).write_text(
        json.dumps(
            {
                "arguments": sys.argv[1:],
                "preload": os.environ.get("LD_PRELOAD"),
                "libraries": os.environ.get("LD_LIBRARY_PATH"),
                "dll_policy": os.environ.get("WINEDLLOVERRIDES"),
                "debug": os.environ.get("GOW_DEBUG"),
            }
        ),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
