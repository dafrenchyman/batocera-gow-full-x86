"""Tiny independent wlr-randr command model for adapter boundary tests."""

import json
import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    """Serve fixture state and retain actual command operations on disk."""
    root = Path(os.environ["TEST_RESOLUTION_BACKEND"])
    args = sys.argv[1:]
    with (root / "commands.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(args) + "\n")
    if args in ([], ["--json"]):
        exit_code = int(os.environ.get("TEST_QUERY_EXIT", "0"))
        if (root / "applied").exists():
            exit_code = int(os.environ.get("TEST_AFTER_QUERY_EXIT", str(exit_code)))
        if exit_code:
            sys.stderr.write("real query failed\n")
            return exit_code
        path = root / ("state.json" if args else "state.txt")
        sys.stdout.write(path.read_text(encoding="utf-8"))
        return 0
    (root / "applied").touch()
    exit_code = int(os.environ.get("TEST_APPLY_EXIT", "0"))
    if exit_code:
        sys.stderr.write("real apply failed\n")
        return exit_code
    replacement = root / "next-state.json"
    if replacement.exists():
        shutil.copyfile(replacement, root / "state.json")
    sys.stdout.write("backend applied\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
