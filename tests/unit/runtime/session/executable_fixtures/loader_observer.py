"""Observe the stock child's actual loader values, stderr and exit status."""

import json
import os
import sys


def main() -> int:
    """Retain only the original allowlisted synthetic environment keys."""
    sys.stdout.write(
        json.dumps(
            {
                key: os.environ[key]
                for key in ("LD_PRELOAD", "LD_LIBRARY_PATH", "GOW_BOUNDARY_VALUE")
                if key in os.environ
            }
        )
        + "\n"
    )
    sys.stderr.write("stock-child-stderr\n")
    return 23


if __name__ == "__main__":
    raise SystemExit(main())
