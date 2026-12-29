"""Model Docker/kernel observations, never native admission or real cgroups."""

import sys
from pathlib import Path


def main() -> None:
    """Read independently modeled Docker and kernel receipts for the requested role."""
    inspection = Path(sys.argv[1])
    kernel = Path(sys.argv[2])
    operation = sys.argv[3]
    if operation == "inspect":
        sys.stdout.write(inspection.read_text(encoding="utf-8") + "\n")
    elif operation == "exec":
        sys.stdout.write(kernel.read_text(encoding="utf-8"))
    else:
        msg = "Unexpected modeled resource observation"
        raise RuntimeError(msg)


if __name__ == "__main__":
    main()
