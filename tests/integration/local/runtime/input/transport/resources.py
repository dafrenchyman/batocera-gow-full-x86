"""Resolve maintained diagnostic executables and shared inert child resources."""

from pathlib import Path

import tests
from tests.integration.local.processes import sleep_child
from tests.integration.local.runtime.diagnostics.input.transport import (
    executable_fixtures,
)

FIXTURE_DIRECTORY = Path(executable_fixtures.__file__).resolve().parent
SLEEP_FIXTURE = Path(sleep_child.__file__).resolve()
PROJECT_ROOT = Path(tests.__file__).resolve().parents[1]
