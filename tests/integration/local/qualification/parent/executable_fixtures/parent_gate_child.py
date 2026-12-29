"""Perform only the work explicitly released by a real parent-resource gate."""

import sys
from pathlib import Path


def main() -> None:
    """Provide file, output and refusal markers without embedded Python source."""
    operation = sys.argv[1]
    if operation == "work":
        Path(sys.argv[2]).touch()
    elif operation == "released":
        sys.stdout.write("released\n")
        sys.stdout.flush()
    elif operation == "marker":
        sys.stdout.write(sys.argv[2])
    else:
        msg = "Unknown parent gate fixture operation"
        raise ValueError(msg)


if __name__ == "__main__":
    main()
