"""Retain the frontend's actual environment before its controlled session exit."""

import json
import os
import sys
from pathlib import Path


def main() -> int:
    """Write environment evidence to the owned argv path and exit with status 17."""
    Path(sys.argv[1]).write_text(json.dumps(dict(os.environ)), encoding="utf-8")
    return 17


if __name__ == "__main__":
    raise SystemExit(main())
