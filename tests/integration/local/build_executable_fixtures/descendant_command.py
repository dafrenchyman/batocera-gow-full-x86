"""Add an escaped child before execing a stream endpoint's unchanged command."""

import os
import subprocess
import sys
from pathlib import Path


def main() -> None:
    """Wait only for the direct creator's readiness; the subreaper owns its child."""
    helper = Path(__file__).with_name("escaped_stream_child.py")
    subprocess.run([sys.executable, str(helper), sys.argv[1]], check=True)  # noqa: S603 - fixed maintained helper, variable data only.
    os.execv(sys.argv[2], sys.argv[2:])  # noqa: S606 - trusted test argv is preserved through the descendant-ownership wrapper.


if __name__ == "__main__":
    main()
