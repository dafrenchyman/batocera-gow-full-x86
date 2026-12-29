"""Run the dispatcher and a stock child against a real local session bus."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import NoReturn
from unittest.mock import patch

from batocera_gow.runtime import integration, resources
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.selection import ImageSelection, profile_selection


def _dispatch(root: Path) -> int:
    """Translate fixed stock paths at exec and keep all evidence in the fixture."""
    original_exec = os.execv

    def image_exec(path: str, argv: list[str]) -> NoReturn:
        if path == "/usr/bin/python3" and argv[0] == path:
            original_exec(sys.executable, [sys.executable, *argv[1:]])
        if path != "/usr/bin/dbus-run-session" or argv[:4] != [
            "/usr/bin/dbus-run-session",
            "--dbus-daemon=/usr/bin/dbus-daemon",
            "--",
            "/usr/bin/python3",
        ]:
            message = "Command does not use the fixed stock executables"
            raise ValueError(message)
        original_exec(
            os.environ["FIXTURE_DBUS_RUN_SESSION"],
            [
                argv[0],
                "--dbus-daemon=" + os.environ["FIXTURE_DBUS_DAEMON"],
                argv[2],
                sys.executable,
                *argv[4:],
            ],
        )

    def image_publish(path: Path, value: dict[str, object]) -> None:
        resources.publish_json(root / path.name, value)

    with (
        patch.object(integration, "RUNTIME_ROOT", root),
        patch.object(
            ImageSelection,
            "load",
            return_value=profile_selection(os.environ["FIXTURE_IMAGE_PROFILE"]),
        ),
        patch.object(integration, "publish_json", image_publish),
        patch.object(os, "execv", image_exec),
    ):
        return integration.main()


def _observe_bus() -> dict[str, object]:
    address = os.environ["DBUS_SESSION_BUS_ADDRESS"]
    bus_id = None
    if address != os.environ["FIXTURE_ORIGINAL_SESSION_ADDRESS"]:
        reply = subprocess.check_output(  # noqa: S603 - fixed local D-Bus method on the inherited address.
            [
                os.environ["FIXTURE_DBUS_SEND"],
                "--bus=" + address,
                "--print-reply",
                "--dest=org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus.GetId",
            ],
            timeout=2,
        )
        bus_id = reply.decode("ascii").split('"')[1]
    return {
        "address": address,
        "bus_id": bus_id,
        "system_address": os.environ["DBUS_SYSTEM_BUS_ADDRESS"],
        "debug": os.environ["GOW_DEBUG"],
        "uid": os.geteuid(),
        "gid": os.getegid(),
        "groups": os.getgroups(),
        "process_group": os.getpgrp(),
        "stdin_eof": not os.read(0, 1),
    }


def _probe(path: Path) -> int:
    # The probe cannot start before the dispatcher has published its manifest.
    (path.parent / "integration-manifest.json").read_bytes()
    probe = _observe_bus()
    output, writer = PrivateOutput.open_pipe()
    try:
        try:
            launcher = SourceLogLauncher.start(
                command=[sys.executable, str(path), "stock"], stdout=writer, env=None
            )
        finally:
            os.close(writer)
        try:
            launcher.owner.wait(timeout=2)
            proof = launcher.observation()
            payload = output.read_complete(timeout=1)
        finally:
            try:
                launcher.stop()
            finally:
                launcher.close()
    finally:
        output.close()
    if payload is None:
        message = "Stock console did not reach EOF"
        raise RuntimeError(message)
    sys.stdout.write(
        json.dumps(
            {
                "script": path.name,
                "arguments": sys.argv[1:],
                "case": os.environ["GOW_INTEGRATION_CASE"],
                "probe": probe,
                "stock": json.loads(payload),
                "settlement": proof["status"],
                "kernel_empty": proof["kernel_empty"],
                "report_eof": proof["report_eof"],
            }
        )
    )
    return launcher.returncode if launcher.returncode is not None else 1


def main() -> int:
    """Use the installed dispatcher and stand in at the probe and stock commands."""
    path = Path(__file__)
    if path.name == "integration.py":
        return _dispatch(path.parent)
    if sys.argv[1:] == ["stock"]:
        sys.stdout.write(json.dumps(_observe_bus()))
        return 23
    return _probe(path)


if __name__ == "__main__":
    raise SystemExit(main())
