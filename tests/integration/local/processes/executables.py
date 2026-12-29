"""Install maintained command fixtures with the selected test interpreter."""

import shutil
import sys
from pathlib import Path


def install_executable(source: Path, destination: Path) -> None:
    """Copy an unchanged fixture with the current interpreter available on PATH."""
    shutil.copyfile(source, destination)
    destination.chmod(0o700)
    interpreter = destination.parent / "python3"
    if not interpreter.exists():
        interpreter.symlink_to(sys.executable)
