"""Owned networkless private D-Bus fixture with independent child cleanup."""

import os
import select
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.runtime.session.process import ProcessSupervisor, launch_process


@pytest.fixture
def private_bus(tmp_path: Path) -> Iterator[tuple[dict[str, str], int]]:
    """Own a networkless Unix bus and reap it even if an observation fails."""
    daemon = shutil.which("dbus-daemon")
    if daemon is None or shutil.which("dbus-send") is None:
        pytest.skip("requires dbus-daemon and dbus-send")
    config = tmp_path / "bus.conf"
    address = "unix:path=" + str(tmp_path / "bus")
    config.write_text(
        "<busconfig><type>session</type><listen>"
        + address
        + '</listen><auth>EXTERNAL</auth><policy context="default">'
        '<allow user="*"/><allow own="*"/><allow send_destination="*"/>'
        '<allow receive_sender="*"/></policy></busconfig>',
        encoding="utf-8",
    )
    owner = ProcessSupervisor(launch_process, time.monotonic, time.sleep)
    try:
        child = owner.spawn(
            [daemon, "--nofork", "--print-address=1", "--config-file=" + str(config)],
            stdout=subprocess.PIPE,
        )
        assert child.stdout is not None
        try:
            readable, _, _ = select.select([child.stdout], [], [], 5)
            assert readable, "private bus did not publish readiness"
            assert child.stdout.readline().decode().startswith(address)
            yield dict(os.environ, DBUS_SYSTEM_BUS_ADDRESS=address), child.pid
        finally:
            child.stdout.close()
    finally:
        owner.close()
