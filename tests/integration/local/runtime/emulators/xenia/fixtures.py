"""Disposable executable Wine protocol and launcher fixtures shared by local tests."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).with_name("executable_fixtures")


@pytest.fixture
def wine(tmp_path: Path) -> Path:
    """Provide an executable process fixture, never generated Python source."""
    executable = tmp_path / "wine/bin/wine64"
    executable.parent.mkdir(parents=True)
    reference = tmp_path / "wine/share/wine/wine.inf"
    reference.parent.mkdir(parents=True)
    reference.write_text("Wine INF fixture\n", encoding="utf-8")
    os.utime(reference, (1700000000, 1700000000))
    shutil.copyfile(FIXTURES / "wine64.py", executable)
    executable.chmod(0o755)
    shutil.copyfile(executable, executable.with_name("wineserver"))
    executable.with_name("wineserver").chmod(0o755)
    return executable


@pytest.fixture
def environment(tmp_path: Path) -> dict[str, str]:
    """Keep inherited graphics configuration and Wine diagnostics private."""
    return {
        **os.environ,
        "XENIA_FIXTURE_HISTORY": str(tmp_path / "history.jsonl"),
        "LD_LIBRARY_PATH": "/fixture/graphics:/fixture/wine",
        "WINEDLLOVERRIDES": "dxgi=n,b",
    }


def history(environment: dict[str, str]) -> list[dict[str, object]]:
    """Read externally observed commands, not an internal collaborator mock."""
    path = Path(environment["XENIA_FIXTURE_HISTORY"])
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def invoke_launcher(
    prefix: Path,
    wine: Path,
    environment: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    """Run the maintained main-entrypoint fixture with a real stock-like exec target."""
    return subprocess.run(  # noqa: S603 - Checked executable fixtures and owned prefix.
        [
            sys.executable,
            str(FIXTURES / "launch.py"),
            str(prefix),
            str(wine),
            str(FIXTURES / "stock_launcher.py"),
            "-system",
            "xbox360",
            "-rom",
            "private game with spaces.iso",
            "-p1index",
            "0",
        ],
        env={**environment, "XENIA_FIXTURE_LAUNCHED": str(prefix.parent / "launched")},
        text=True,
        capture_output=True,
        check=False,
        timeout=10,
    )
