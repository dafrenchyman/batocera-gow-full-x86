#!/proc/self/exe
"""Supply the owned stock-tool effects used by local session startup."""

# Linux resolves this interpreter from the Python caller without consulting PATH.
# ruff: noqa: EXE003 - Linux Python callers select their own interpreter via procfs.

import os
import sys
from pathlib import Path


def main() -> None:
    """Choose each tool's fixed protocol from the copied executable's basename."""
    name = Path(sys.argv[0]).name
    if name == "batocera-settings-get":
        sys.stdout.write("fr_FR\n")
    elif name == "xauth":
        Path(sys.argv[2]).write_bytes(b"fixture-cookie")
    elif name == "xset":
        assert Path(os.environ["XAUTHORITY"]).read_bytes() == b"fixture-cookie"
        assert os.environ["DISPLAY"] == ":0"
    else:
        filename = {
            "batocera-resolution": "resolution.json",
            "hotkeygen": "context.txt",
        }[name]
        destination = Path(os.environ["GOW_CHILD_RUNTIME"]) / filename
        destination.write_text(repr(sys.argv[1:]), encoding="utf-8")


if __name__ == "__main__":
    main()
