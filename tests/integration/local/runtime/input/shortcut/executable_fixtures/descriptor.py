"""Retain an unlinked ordinary file, never a device, for shortcut reader tests."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Expose a real child FD and lifetime through a bounded stdin handshake."""
    path = Path(sys.argv[1])
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_CLOEXEC, 0o600)
    try:
        if sys.argv[2] == "extra-link":
            path.with_name("retained-link").hardlink_to(path)
        if sys.argv[2] != "linked":
            path.unlink()
        if sys.argv[2] == "inheritable":
            os.set_inheritable(descriptor, True)  # noqa: FBT003 - real API's positional-only inheritable flag.
        sys.stdout.write(json.dumps({"fd": descriptor}) + "\n")
        sys.stdout.flush()
        sys.stdin.buffer.read(1)
    finally:
        os.close(descriptor)


if __name__ == "__main__":
    main()
