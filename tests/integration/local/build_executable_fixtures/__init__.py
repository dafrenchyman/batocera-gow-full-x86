"""Maintain local build-test children and install named command fixtures."""

import shutil
import sys
from pathlib import Path

FIXTURES = Path(__file__).parent


def install_executable(name: str, destination: Path) -> None:
    """Copy an unchanged fixture with the current interpreter available on PATH."""
    shutil.copyfile(FIXTURES / name, destination)
    destination.chmod(0o700)
    interpreter = destination.parent / "python3"
    if not interpreter.exists():
        interpreter.symlink_to(sys.executable)
