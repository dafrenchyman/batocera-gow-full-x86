"""Resolve and copy maintained session subprocess fixtures."""

import shutil
from pathlib import Path

EXECUTABLE_FIXTURES = Path(__file__).with_name("executable_fixtures")


def fixture_executable(path: Path) -> None:
    """Copy the maintained appliance-tool fixture under its required stock name."""
    shutil.copyfile(EXECUTABLE_FIXTURES / "appliance_tool.py", path)
    path.chmod(0o700)
