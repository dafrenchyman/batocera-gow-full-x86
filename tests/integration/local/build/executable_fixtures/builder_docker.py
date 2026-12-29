"""Report controlled Docker builder provenance through the process boundary."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Retain the selected base and supply package and interpreter transcripts."""
    args = sys.argv[1:]
    if args[:2] == ["image", "inspect"]:
        digests = (
            ["debian@sha256:" + "d" * 64]
            if os.environ["BUILD_FIXTURE_VALID_PROVENANCE"] == "1"
            else []
        )
        sys.stdout.write(json.dumps([{"RepoDigests": digests}]) + "\n")
    elif args[0] == "build":
        base = args[args.index("--build-arg") + 1]
        Path("selected-base").write_text(base, encoding="utf-8")
    elif "dpkg-query" in args:
        sys.stdout.write("tar\t1.35\nacl\t2.3\n")
    elif "/opt/batocera-gow/bin/python" in args:
        sys.stdout.write("3.12.8 fixture interpreter\n")
    elif args[0] != "pull":
        raise SystemExit(11)


if __name__ == "__main__":
    main()
