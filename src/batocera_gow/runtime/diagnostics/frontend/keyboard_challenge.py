"""Observe one raw keyboard challenge and retain its pending visual evidence."""

import os
import time
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend.legacy import frontend_ready_flag
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.input.lease import input_permitted

from . import identity as identities
from . import keyboard_client, keyboard_configuration, native_capture


def keyboard_checkpoint(
    checkpoint: dict[str, object],
) -> tuple[dict[str, object], dict[str, object], list[int], int]:
    """Reuse the pinned returned frontend and reject a replaced current flag."""
    status = object_value(checkpoint["transport"])
    frontend = object_value(checkpoint["frontend"])
    flag = frontend_ready_flag(identities.FRONTEND_READY, os.getuid())
    if flag is None or frontend.get("ready_flag_identity") != flag:
        message = "Native keyboard original frontend flag changed"
        raise DiagnosticError(message)
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native compositor identity is absent"
        raise DiagnosticError(message)
    return status, frontend, flag, compositor


def probe_keyboard(
    *,
    directory: Path,
    mode: ProducerMode,
    checkpoint: dict[str, object],
    deadline: float,
    captures: list[dict[str, object]],
) -> dict[str, object]:
    """Capture one raw MENU-to-stock-SPACE challenge, never a shortcut UI pass.

    Sampling does not decide whether a menu was visible. Immutable snapshots
    remain pending until the coordinator reviews no MAIN MENU to MAIN MENU.
    """
    status, frontend, flag, compositor = keyboard_checkpoint(checkpoint)
    configuration = keyboard_configuration.inspect_keyboard_configuration(
        user=keyboard_configuration.USER_KEYBOARD,
        stock=keyboard_configuration.STOCK_KEYBOARD,
    )

    def check() -> None:
        input_permitted()
        if time.monotonic() >= deadline:
            message = "Native raw keyboard observation deadline expired"
            raise DiagnosticError(message)
        if (
            identities.native_status(identities.INPUT_STATUS) != status
            or frontend_ready_flag(identities.FRONTEND_READY, os.getuid()) != flag
            or not native_capture.active_frontend()
            or keyboard_configuration.inspect_keyboard_configuration(
                user=keyboard_configuration.USER_KEYBOARD,
                stock=keyboard_configuration.STOCK_KEYBOARD,
            )
            != configuration
        ):
            message = (
                "Native raw keyboard focus, configuration or input identity changed"
            )
            raise DiagnosticError(message)
        identity = identities.find_frontend_identity(compositor)
        if any(frontend.get(key) != value for key, value in identity.items()):
            message = "Native frontend identity differs from original candidate"
            raise DiagnosticError(message)

    check()
    before = native_capture.frontend_checkpoint(
        capture_path=directory / "frontend-keyboard-before.png",
        mode=mode,
        status=status,
        frontend=frontend,
        deadline=deadline,
    )
    before["captured_monotonic_ns"] = time.monotonic_ns()
    captures.append(before)
    phases: list[dict[str, object]] = []
    after: list[dict[str, object]] = []
    with keyboard_client.KeyboardClient(deadline=deadline) as client:
        try:
            for phase in ("idle", "down", "up"):
                check()
                phases.append(client.request(phase))
                check()
            for index in (1, 2):
                capture = native_capture.frontend_checkpoint(
                    capture_path=directory / f"frontend-keyboard-after-{index}.png",
                    mode=mode,
                    status=status,
                    frontend=frontend,
                    deadline=deadline,
                )
                capture["captured_monotonic_ns"] = time.monotonic_ns()
                captures.append(capture)
                after.append(capture)
                check()
            phases.append(client.request("withdraw"))
        finally:
            # This cleanup must remain callable after lease/focus/deadline loss.
            if not phases or phases[-1].get("phase") != "withdrawn":
                client.request("abort")
    return {
        "status": "observed",
        "visual_review": "pending",
        "shortcut_transition": "pending-visual-review",
        "expected_transition": "no MAIN MENU to MAIN MENU",
        "configuration": configuration,
        "before": before,
        "after": after,
        "phases": phases,
        "scope": (
            "one raw KEY_MENU down/up, not Guide/controller or gameplay acceptance"
        ),
    }
