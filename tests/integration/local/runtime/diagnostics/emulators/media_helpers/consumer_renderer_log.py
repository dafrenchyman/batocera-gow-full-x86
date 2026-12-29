"""Hold renderer log bytes buffered until the owned process receives shutdown."""

import os
import pathlib
import sys


def main() -> None:
    """Publish open-log readiness before flushing the buffered renderer record."""
    pid = os.fork()
    if pid != 0:
        _, status = os.waitpid(pid, 0)
        raise SystemExit(os.waitstatus_to_exitcode(status))
    data = pathlib.Path(sys.argv[2]).read_bytes()
    with pathlib.Path(sys.argv[1]).open("wb", buffering=8192) as stream:
        stream.write(data)
        sys.stdout.write(f"opened {os.getpid()}\n")
        sys.stdout.flush()
        sys.stdin.buffer.readline()


if __name__ == "__main__":
    main()
