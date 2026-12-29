#!/usr/bin/env python3
"""Replace only Docker transport around the real packaged inspection reader."""

import os
import sys
from pathlib import Path


def main() -> int:
    """Keep the packaged reader's argv flags and stdin intact across exec."""
    if sys.argv[1] == "ps":
        sys.stdout.write("e" * 64 + "\n")
    elif sys.argv[1] == "inspect":
        if sys.argv[2:] == [os.environ.get("INSPECTION_ABSENT_CONTAINER")]:
            sys.stdout.write("[]\n")
            sys.stderr.write("Error: No such object: " + sys.argv[2] + "\n")
            return 1
        sys.stdout.write(
            Path(os.environ["INSPECTION_CONTAINER"]).read_text(encoding="utf-8") + "\n"
        )
    elif sys.argv[1] == "exec":
        args = sys.argv[sys.argv.index("/usr/bin/python3") + 1 :]
        args[-2] = os.environ["INSPECTION_LAUNCHER"]
        # Replace only Docker transport with the test interpreter and checked launcher.
        os.execv(  # noqa: S606
            sys.executable, [sys.executable, *args]
        )
    else:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
