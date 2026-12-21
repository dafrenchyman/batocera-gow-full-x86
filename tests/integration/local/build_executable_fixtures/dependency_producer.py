#!/usr/bin/env python3
"""Model Nix's command protocol over selected, real tiny filesystem outputs."""

import json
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
        sys.stdout.write("\n".join(arguments[2:]) + "\n")
    elif command == "nix":
        paths = arguments[arguments.index("--json") + 1 :]
        sys.stdout.write(
            json.dumps(
                {
                    path: {
                        "narSize": sum(
                            entry.stat().st_size
                            for entry in Path(path).rglob("*")
                            if entry.is_file()
                        )
                    }
                    for path in paths
                }
            )
            + "\n"
        )
    else:
        message = "Unexpected fixture producer command"
        raise ValueError(message)


if __name__ == "__main__":
    main()
