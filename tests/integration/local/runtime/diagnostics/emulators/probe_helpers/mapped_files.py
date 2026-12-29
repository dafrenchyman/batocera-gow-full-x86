"""Hold real read-only mappings until a private unmap request or stdin closure."""

import mmap
import sys
from contextlib import ExitStack
from pathlib import Path


def main() -> None:
    """Publish readiness only after every requested file is actually mapped."""
    with ExitStack() as resources:
        for value in sys.argv[1:]:
            stream = resources.enter_context(Path(value).open("rb"))
            resources.enter_context(
                mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
            )
        sys.stdout.write("ready\n")
        sys.stdout.flush()
        request = sys.stdin.buffer.readline()
    if request == b"unmap\n":
        sys.stdout.write("unmapped\n")
        sys.stdout.flush()
        sys.stdin.buffer.readline()


if __name__ == "__main__":
    main()
