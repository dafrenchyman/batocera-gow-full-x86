#!/usr/bin/env python3
"""Read local Nix transcripts according to the installed executable name."""

import sys
from pathlib import Path


def main() -> None:
    """Resolve fixture data relative to the copied bin directory."""
    root = Path(__file__).resolve().parents[1]
    name = Path(sys.argv[0]).name
    if name == "nix-instantiate":
        sys.stdout.write((root / "outputs.json").read_text(encoding="utf-8") + "\n")
    elif name == "nix":
        sys.stdout.write((root / "sizes.json").read_text(encoding="utf-8") + "\n")
    elif name == "nix-store":
        if "--requisites" in sys.argv:
            sys.stdout.write(str(root / "store with space") + "\n")
            sys.stdout.write(str(root / "store with space") + "\n")
        else:
            sys.stdout.write("sha256:fixture-closure-hash\n")


if __name__ == "__main__":
    main()
