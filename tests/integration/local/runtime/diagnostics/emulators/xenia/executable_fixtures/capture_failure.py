"""Run the actual failure-capture child with fixture-owned userdata."""

import sys
from functools import partial
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.emulators.xenia import (
    bootstrap as xenia_bootstrap,
)
from batocera_gow.runtime.diagnostics.frontend import cli as frontend_cli

if __name__ == "__main__":
    # Run the actual capture command with a fixture-owned userdata root.
    userdata = Path(sys.argv.pop(1))
    with patch.object(
        xenia_bootstrap,
        "snapshot",
        partial(xenia_bootstrap.snapshot, userdata=userdata),
    ):
        raise SystemExit(frontend_cli.main())
