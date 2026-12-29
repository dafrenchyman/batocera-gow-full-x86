"""Shared disposable catalog fixtures and exact private file observations."""

import os
from pathlib import Path

import pytest

from batocera_gow.runtime.emulators.overrides import install_override

XENIA_OVERRIDE = "es_systems_gow_xenia.cfg"


@pytest.fixture
def xenia_asset(pytestconfig: pytest.Config) -> Path:
    """Select the packaged partial Xbox360 catalog."""
    return pytestconfig.rootpath / "build-assets/runtime" / XENIA_OVERRIDE


@pytest.fixture
def profile(tmp_path: Path) -> tuple[Path, Path]:
    """Provide an existing application-owned catalog directory."""
    home = tmp_path / "home"
    directory = home / "userdata/system/configs/emulationstation"
    directory.mkdir(parents=True)
    return home, directory


def install_xenia(home: Path, asset: Path) -> str:
    """Install with the real local identity and the selected Xbox360 scope."""
    return install_override(
        home,
        os.getuid(),
        os.getgid(),
        asset,
        system_name="xbox360",
        override_name=XENIA_OVERRIDE,
    )


def file_identity(path: Path) -> tuple[int, int, int, int, int, int]:
    """Record metadata that must survive repeated installation unchanged."""
    info = path.stat()
    return (
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )
