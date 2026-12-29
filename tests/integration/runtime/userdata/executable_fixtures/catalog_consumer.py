#!/usr/bin/python3
"""Record the arguments delivered through the packaged DuckStation wrapper."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Publish the consumer argv to the explicitly selected witness file."""
    Path(os.environ["GOW_FIXTURE_WITNESS"]).write_text(
        json.dumps(sys.argv[1:]), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
