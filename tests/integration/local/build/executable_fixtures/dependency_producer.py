#!/usr/bin/env python3
"""Model Nix's command protocol over selected, real tiny filesystem outputs."""

import json
import os
import sys
from pathlib import Path


def selected(expression: str) -> dict[str, str]:
    """Read the fixture producer input, independently of project runtime files."""
    raw: object = json.loads(Path(expression).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not all(
        isinstance(key, str) and isinstance(value, str) for key, value in raw.items()
    ):
        message = "Invalid fixture producer selection"
        raise ValueError(message)
    return {str(key): str(value) for key, value in raw.items()}


def main() -> None:
    """Expose output selection, realization, requisites and size inventory."""
    command = Path(sys.argv[0]).name
    arguments = sys.argv[1:]
    if command == "nix-instantiate":
        position = arguments.index("bridgePath")
        sys.stdout.write(json.dumps(selected(arguments[position + 1])) + "\n")
    elif command == "nix-build":
        outputs = selected(arguments[0])
        path = Path(outputs[arguments[arguments.index("-A") + 1]])
        if not (path / "bin/setpriv").is_file():
            message = "Fixture producer output is missing"
            raise ValueError(message)
        sys.stdout.write(str(path) + "\n")
    elif command == "nix-store":
        paths = arguments[2:]
        # Nix may report the same requisite more than once across outputs.
        sys.stdout.write("\n".join(paths + paths) + "\n")
    elif command == "nix":
        paths = arguments[arguments.index("--json") + 1 :]
        sizes = {
            path: {
                "narSize": sum(
                    entry.stat().st_size
                    for entry in Path(path).rglob("*")
                    if entry.is_file()
                )
            }
            for path in paths
        }
        response = (
            list(sizes.values())
            if os.environ.get("GOW_TEST_NIX_SIZE_SHAPE") == "list"
            else sizes
        )
        sys.stdout.write(json.dumps(response) + "\n")
    else:
        message = "Unexpected fixture producer command"
        raise ValueError(message)


if __name__ == "__main__":
    main()
