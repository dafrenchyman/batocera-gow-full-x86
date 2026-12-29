"""Create executable scripts shared by isolated packaged-runtime fixtures."""

import shutil
from pathlib import Path


def executable(path: Path, content: str) -> str:
    """Create an executable fixture script and return its absolute path."""
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def fixture_executable(path: Path, fixture: Path) -> str:
    """Copy maintained source under a synthetic executable name with mode 0755."""
    shutil.copyfile(fixture, path)
    path.chmod(0o755)
    return str(path)
