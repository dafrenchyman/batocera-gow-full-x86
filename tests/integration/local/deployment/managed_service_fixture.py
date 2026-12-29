"""Finite stdlib executable responses for managed-service process tests."""

import sys
import time
from pathlib import Path


def main(arguments: list[str]) -> None:
    """Emit bounded fixture bytes or deliberately fail or exceed a caller deadline."""
    mode = arguments[0]
    if mode == "show":
        sys.stdout.buffer.write(Path(arguments[1]).read_bytes())
    elif mode == "restart":
        sys.stdout.write("private output")
        sys.stderr.write("private secret")
        raise SystemExit(int(arguments[1]))
    elif mode == "emit":
        sys.stdout.write("x" * int(arguments[1]))
        raise SystemExit(int(arguments[2]))
    elif mode == "sleep":
        time.sleep(5)
    else:
        message = "Unknown fixture mode"
        raise ValueError(message)


if __name__ == "__main__":
    main(sys.argv[2:])
