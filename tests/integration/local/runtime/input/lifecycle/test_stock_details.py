"""Read a real private D-Bus synthetic peer, not stock Hotkeygen or kernel input."""

import asyncio
import os
import shutil

import pytest

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.bus import bus_connection_identity
from batocera_gow.runtime.input.shortcut.protocol import output_admitted

from .executable_fixtures.stock_details import (
    observed_details,
    private_peer,
)


@pytest.fixture(autouse=True)
def protocol_prerequisites() -> None:
    """Require ordinary-user execution and installed daemon/identity tools."""
    if os.getuid() == 0:
        pytest.skip("private protocol peer requires an ordinary user")
    if shutil.which("dbus-daemon") is None or shutil.which("dbus-send") is None:
        pytest.skip("requires dbus-daemon and dbus-send")


def test_wire_details_normalize_and_admit_only_actual_mapped_output() -> None:
    """Real nested Variants and uint64 keys reach existing consumer admission."""
    with private_peer("valid") as peer:
        assert peer.service is not None
        environment = {
            "DBUS_SYSTEM_BUS_ADDRESS": peer.address,
            "PATH": os.environ.get("PATH", os.defpath),
        }
        assert bus_connection_identity(environment, "org.freedesktop.DBus") == (
            peer.daemon.pid,
            os.getuid(),
        )
        details = asyncio.run(observed_details(peer.address))
        assert (details["owner"], details["pid"], details["uid"]) == (
            peer.owner,
            peer.service.pid,
            os.getuid(),
        )
        assert details["context"] == [
            "libretro",
            {
                "menu": [29, 59],
                "exit": 1,
                "metadata": {
                    "enabled": True,
                    "wide": {"18446744073709551615": "opaque"},
                },
            },
        ]
        assert output_admitted(
            details=details,
            node="/synthetic/event83",
            configured={"1": [139, 174], "2": []},
        )
        assert not output_admitted(
            details=details, node="/synthetic/absent", configured={"1": [139], "2": []}
        )
        with pytest.raises(RuntimeError):
            output_admitted(
                details=details,
                node="/synthetic/event83",
                configured={"1": [57], "2": []},
            )
        with pytest.raises(RuntimeError):
            output_admitted(
                details=details,
                node="/synthetic/event83",
                configured={"1": [139], "2": [0]},
            )


@pytest.mark.parametrize("outcome", ["malformed", "error", "missing-owner"])
def test_bad_details_refuse_and_withdraw_reader_connection(outcome: str) -> None:
    """Shape errors, explicit method errors and absent owners never become details."""
    with private_peer(outcome) as peer, pytest.raises(DiagnosticError):
        asyncio.run(observed_details(peer.address))
