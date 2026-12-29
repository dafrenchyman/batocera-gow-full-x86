"""Provide function-scoped DuckStation installation and native-library models."""

import ctypes
from pathlib import Path

import pytest

from .display_libraries import DisplayLibraries


@pytest.fixture
def override_asset(pytestconfig: pytest.Config) -> Path:
    """Provide the declared build input, not a Python-module-adjacent resource."""
    return pytestconfig.rootpath / "build-assets/runtime/es_systems_gow_duckstation.cfg"


@pytest.fixture(params=("legacy", "v44"))
def installation_asset(override_asset: Path, request: pytest.FixtureRequest) -> Path:
    """Exercise identical conservative ownership for both shipped PSX commands."""
    if request.param == "v44":
        return override_asset.with_name("es_systems_gow_duckstation_v44.cfg")
    return override_asset


@pytest.fixture
def profile(tmp_path: Path) -> tuple[Path, Path]:
    """Create owned userdata containing an unrelated catalog to preserve."""
    home = tmp_path / "home"
    destination = home / "userdata/system/configs/emulationstation"
    destination.mkdir(parents=True)
    (destination / "es_systems_other.cfg").write_text(
        "<systemList><system><name>nes</name><command>user-nes</command></system></systemList>",
        encoding="utf-8",
    )
    return home, destination


@pytest.fixture
def libraries(monkeypatch: pytest.MonkeyPatch) -> DisplayLibraries:
    """Replace library loading only, leaving all discovery methods untouched."""
    driver = DisplayLibraries()
    monkeypatch.setattr(ctypes, "CDLL", driver.load)
    monkeypatch.setenv("DISPLAY", ":73.2")
    monkeypatch.setenv("XAUTHORITY", "/session/private.Xauthority")
    monkeypatch.delenv("PREFER_GLES_CONTEXT", raising=False)
    return driver
