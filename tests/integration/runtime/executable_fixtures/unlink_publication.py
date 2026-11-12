"""Require the app identity to be denied unlinking a publication source."""

import sys
from pathlib import Path


def main() -> None:
    """Attempt the supplied unlink without accepting an unexpected success."""
    try:
        Path(sys.argv[1]).unlink()
    except PermissionError:
        return
    message = "app could substitute publication source"
    raise SystemExit(message)


if __name__ == "__main__":
    main()
