"""Record a real Docker inspection boundary and return supplied image metadata."""

import sys
from pathlib import Path


def main() -> None:
    """Separate receipt and JSON data paths from the actual Docker arguments."""
    observed, response, *arguments = sys.argv[1:]
    Path(observed).write_text("inspected", encoding="utf-8")
    assert arguments[:2] == ["image", "inspect"]
    print(Path(response).read_text(encoding="utf-8"))  # noqa: T201 - Docker response.


if __name__ == "__main__":
    main()
