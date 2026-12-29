"""Verify stdin and cwd while returning invalid UTF-8 and a chosen exit kind."""

import os
import signal
import sys
from pathlib import Path


def main() -> None:
    """Keep target stdout and stderr independent of the owner's status pipe."""
    assert sys.stdin.read() == "private stdin\n"
    assert Path.cwd() == Path(os.environ["EXPECTED_DIRECTORY"])
    sys.stdout.buffer.write(b"out\xff\n")
    sys.stdout.flush()
    sys.stderr.buffer.write(b"err\xfe\n")
    sys.stderr.flush()
    if int(sys.argv[1]) < 0:
        os.kill(os.getpid(), signal.SIGTERM)
    else:
        raise SystemExit(37)


if __name__ == "__main__":
    main()
