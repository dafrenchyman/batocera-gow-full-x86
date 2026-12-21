"""Actual finite process/pipe outcomes for the native control boundary tests."""

import os
import signal
import sys
import time


def main() -> int:
    """Emit a payload independently of exit and closure of the two real pipes."""
    action = sys.argv[1]
    data = (
        sys.stdin.buffer.read()
        if action == "echo-result"
        else sys.stdin.buffer.read(65536)
    )
    if action == "echo-result":
        sys.stdout.buffer.write(data)
        return 0
    if action == "payload-before-slow-settlement":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    sys.stdout.buffer.write(
        b'{"ok":true,"result":{"received":' + str(len(data)).encode() + b"}}\n"
    )
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(b"unclassified-private\x00\xff\n")
    sys.stderr.buffer.flush()
    if action == "closed-pipes-without-exit":
        os.close(1)
        os.close(2)
        time.sleep(2)
    elif action == "payload-without-eof":
        time.sleep(2)
    elif action == "payload-before-slow-settlement":
        time.sleep(1.6)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
