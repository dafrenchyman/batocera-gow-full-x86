"""Fail assembly in a real child and perform production cleanup on request."""

import sys
from pathlib import Path

from batocera_gow.builder.stock.cleanup import clean_failed_assembly


def main() -> None:
    """Resolve the Docker work mount without altering unrelated products."""
    args = sys.argv[1:]
    if args == ["container", "ls", "--all", "--quiet", "--no-trunc"]:
        return
    mount = next(
        arg
        for arg in args
        if arg.startswith("type=bind,src=") and arg.endswith(",dst=/work")
    )
    output = Path(mount.split(",")[1].removeprefix("src="))
    if "cleanup" in args:
        clean_failed_assembly(output)
    else:
        (output / "root").mkdir()
        (output / "root/partial").write_bytes(b"unfinished")
        raise SystemExit(9)


if __name__ == "__main__":
    main()
