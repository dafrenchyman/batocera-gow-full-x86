"""Observe private bus ownership without falling back to the host bus."""

import os
import shutil
from pathlib import Path

import pytest

from batocera_gow.runtime.input.bus import bus_connection_identity


def test_private_bus_reports_actual_owner_and_missing_name(
    private_bus: tuple[dict[str, str], int],
) -> None:
    """Read actual daemon credentials; an absent hotkey service is not ready."""
    environment, pid = private_bus
    assert bus_connection_identity(environment, "org.freedesktop.DBus") == (
        pid,
        os.getuid(),
    )
    assert bus_connection_identity(environment, "org.batocera.Hotkeygen") is None


def test_unreachable_private_bus_refuses_instead_of_using_host_bus(
    tmp_path: Path,
) -> None:
    """An unavailable selected bus cannot silently become the machine bus."""
    if shutil.which("dbus-send") is None:
        pytest.skip("requires dbus-send")
    environment = dict(
        os.environ, DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + str(tmp_path / "absent")
    )
    with pytest.raises(RuntimeError, match="Private bus owner query failed"):
        bus_connection_identity(environment, "org.batocera.Hotkeygen")
