"""Executable fixtures."""

import os
import shutil
import sys
from pathlib import Path

import pytest


def install_fixture_tools(
    root: Path, monkeypatch: pytest.MonkeyPatch, tools: dict[str, Path]
) -> None:
    """Copy checked executable bytes and select the test's exact interpreter."""
    interpreter = root / "python3"
    if not interpreter.exists():
        interpreter.symlink_to(sys.executable)
    for command, fixture in tools.items():
        executable = root / command
        shutil.copyfile(fixture, executable)
        executable.chmod(0o700)
    monkeypatch.setenv("PATH", str(root) + os.pathsep + os.environ.get("PATH", ""))
