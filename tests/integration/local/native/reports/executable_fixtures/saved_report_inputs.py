"""Produce original-format modeled evidence for the installed saved-reader smoke."""

import json
import sys
from pathlib import Path

from tests.integration.local.native.reports.producer_fixtures import produced


def main() -> None:
    """Publish each original through the maintained foreground producer once."""
    root = Path(sys.argv[1]).resolve(strict=True)
    transport, _ = produced(root / "transport", ("transport/lifecycle",))
    frontend, _ = produced(
        root / "frontend", ("frontend/full",), pulse_cleanup_measurements=True
    )
    sys.stdout.write(
        json.dumps({"transport": str(transport), "frontend": str(frontend)}) + "\n"
    )


if __name__ == "__main__":
    main()
