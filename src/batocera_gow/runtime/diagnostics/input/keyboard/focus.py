"""Observe actual stock frontend focus and effective keyboard policy."""

import json
import os
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend import (
    identity,
    keyboard_configuration,
    native_capture,
)
from batocera_gow.runtime.diagnostics.frontend.legacy import frontend_ready_flag
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.control import keyboard_control_object


def focus_observation() -> dict[str, object]:
    """Observe active stock ES, its original ready flag and effective binding."""
    if os.getuid() == 0 or not native_capture.active_frontend():
        message = "Actual native ES app-ID is not uniquely active"
        raise DiagnosticError(message)
    status = keyboard_control_object(
        json.loads(Path("/run/gow-full-x86-input-transport.json").read_bytes())
    )
    compositor = status.get("compositor_pid")
    if type(compositor) is not int:
        message = "Actual native compositor PID absent"
        raise DiagnosticError(message)
    frontend = identity.find_frontend_identity(compositor)
    flag = frontend_ready_flag(Path("/tmp/emulationstation.ready"), os.getuid())  # noqa: S108 - stock ES private-container ready flag.
    configuration = keyboard_configuration.inspect_keyboard_configuration(
        user=keyboard_configuration.USER_KEYBOARD,
        stock=keyboard_configuration.STOCK_KEYBOARD,
    )
    if flag is None:
        message = "Stock frontend readiness or keyboard policy differs"
        raise DiagnosticError(message)
    return {
        "pid": frontend["pid"],
        "process": frontend,
        "active_app_id": "emulationstation",
        "focus_identity_limit": (
            "foreign-toplevel app-ID activity is not a PID/window join"
        ),
        "ready_flag_identity": flag,
        "configuration": configuration,
    }
