"""Execute a source-only zip from memory-supplied bytes and remove it on exit."""

import base64
import runpy
import sys
import tempfile
from pathlib import Path


def main() -> None:
    """Read bounded checked source first; leave the private JSON request on stdin."""
    encoded = sys.stdin.buffer.readline(4 * 1024**2 + 1)
    if not encoded.endswith(b"\n") or len(encoded) > 4 * 1024**2:
        message = "Invalid checked source frame"
        raise ValueError(message)
    archive = base64.b64decode(encoded[:-1], validate=True)
    with tempfile.TemporaryDirectory(prefix="gow-remote-") as directory:
        path = Path(directory) / "source.zip"
        path.write_bytes(archive)
        sys.path.insert(0, str(path))
        runpy.run_path(str(path), run_name="__main__")


if __name__ == "__main__":
    main()
