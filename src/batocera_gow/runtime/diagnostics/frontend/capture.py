"""Authenticated screenshot children and joined original-drawable capture."""

import ctypes
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime import resources
from batocera_gow.runtime.diagnostics.emulators.xenia import (
    bootstrap as xenia_bootstrap,
)
from batocera_gow.runtime.display.x11 import X11_ERROR_LOCK, Desktop
from batocera_gow.runtime.display.x11_protocol import (
    X_ERROR_HANDLER,
    XErrorEvent,
    XWindowAttributes,
)
from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.resources import RUNTIME_ROOT

if TYPE_CHECKING:
    # ctypes exposes no public generic pointer annotation for its ABI pointers.
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]


CAPTURE_ARGUMENT_COUNT = 2

FAILURE_CAPTURE_ARGUMENT_COUNT = 5

BOOTSTRAP_CAPTURE_ARGUMENT_COUNT = 7


def publish_selected_log(directory: Path, lines: list[str]) -> None:
    """Publish caller-selected observations, never raw environment/config dumps.

    The caller must select nonsecret diagnostic lines. This function does not
    redact arbitrary input and never reads application logs itself.
    """
    resources.publish_bytes(
        directory / "selected.log", ("\n".join(lines) + "\n").encode("utf-8")
    )


def validate_timeout(timeout: float) -> None:
    """Reject nonfinite or nonpositive observation deadlines before side effects."""
    if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
        message = "Expected a finite positive diagnostic timeout"
        raise DiagnosticError(message)


def capture_checkpoint(
    path: Path,
    timeout: float = 10,
    *,
    selected: tuple[int, int, int] | None = None,
    launcher: tuple[int, int] | None = None,
) -> dict[str, object]:
    """Bound a fresh authenticated X11 capture in an owned app-UID child.

    Use the fixed installed launcher with its defining diagnostic module target.
    The child inherits the application credentials and authenticated environment.
    Captured output is consumed only as structured screenshot metadata.

    Raises:
        DiagnosticError: If the child cannot run, times out or rejects capture.
        ValueError: If successful child output is not valid JSON.
    """
    validate_timeout(timeout)
    command = [
        sys.executable,
        str(RUNTIME_ROOT / "native_diagnostics.py"),
        "capture" if selected is None and launcher is None else "capture-failure",
        str(path),
    ]
    if selected is not None or launcher is not None:
        command.extend(str(value) for value in (selected or (0, 0, 0)))
    if launcher is not None:
        command.extend(str(value) for value in launcher)
    try:
        # The interpreter and fixed installed launcher are owned, not request data.
        completed = subprocess.run(  # noqa: S603
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        message = "Owned screenshot capture unavailable or timed out"
        raise DiagnosticError(message) from error
    if completed.returncode:
        message = "Owned screenshot capture failed"
        raise DiagnosticError(message)
    return object_value(json.loads(completed.stdout))


def _capture_failure_drawable(
    desktop: Desktop, path: Path, window: int, result: dict[str, object]
) -> dict[str, object]:
    """Read only the original full-screen drawable in the existing capture child."""
    root = desktop.root
    errors: list[dict[str, int]] = []

    def error_handler(_display: int, event: "_Pointer[XErrorEvent]") -> int:
        """Contain capture errors in this single-display isolated child."""
        error = event.contents
        errors.append({"code": error.error_code, "request": error.request_code})
        return 0

    callback = X_ERROR_HANDLER(error_handler)

    x = desktop.x
    x.XGetWindowAttributes.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(XWindowAttributes),
    ]
    x.XGetWindowAttributes.restype = ctypes.c_int
    x.XTranslateCoordinates.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_ulong),
    ]
    x.XTranslateCoordinates.restype = ctypes.c_int
    with X11_ERROR_LOCK:
        x.XSync(desktop.display, 0)
        previous = x.XSetErrorHandler(ctypes.cast(callback, ctypes.c_void_p))
        try:
            attributes = XWindowAttributes()
            available = x.XGetWindowAttributes(
                desktop.display, window, ctypes.byref(attributes)
            )
            left, top, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
            translated = x.XTranslateCoordinates(
                desktop.display,
                window,
                root,
                0,
                0,
                ctypes.byref(left),
                ctypes.byref(top),
                ctypes.byref(child),
            )
            x.XSync(desktop.display, 0)
            result["geometry"] = {
                "width": attributes.width,
                "height": attributes.height,
                "depth": attributes.depth,
                "class": attributes.window_class,
                "map_state": attributes.map_state,
                "x": left.value,
                "y": top.value,
            }
            viewable = 2
            if (
                not available
                or not translated
                or errors
                or attributes.window_class != 1
                or attributes.map_state != viewable
                or attributes.root != root
                or (attributes.width, attributes.height) != desktop.dimensions()
                or (left.value, top.value) != (0, 0)
            ):
                msg = "Original drawable is not viewable/fullscreen"
                raise DiagnosticError(msg)
            desktop.root = window
            metadata = desktop.screenshot(
                path.with_name("emulator-failure-selected.png")
            )
            x.XSync(desktop.display, 0)
            if errors:
                msg = "Original drawable capture failed"
                raise DiagnosticError(msg)
            return metadata
        finally:
            desktop.root = root
            x.XSync(desktop.display, 0)
            x.XSetErrorHandler(previous)
            result["x_errors"] = errors


def capture_failure_pair(
    desktop: Desktop, path: Path, selected: tuple[int, int, int]
) -> dict[str, object]:
    """Capture the root and selected window, retaining partial failure evidence.

    Args:
        desktop: The capture child's isolated X11 connection.
        path: Destination for the root image.
        selected: The original process PID, start time in ticks, and X11 window ID.

    Returns:
        Capture status, observed identity guards, and metadata for available images.
    """
    pid, start, window = selected
    result: dict[str, object] = {
        "status": "invalid",
        "stage": "pin",
        "captures": {},
        "guards": [],
    }
    captures: dict[str, object] = {}
    guards: list[dict[str, object]] = []
    result.update(captures=captures, guards=guards)
    pin: OwnedProcess | None = None
    root = desktop.root
    root_attempted = False

    def guard(process: OwnedProcess, stage: str) -> None:
        """Retain actual operands before rejecting an invalid original bracket."""
        observed = desktop.menu_window(process)
        live_pin = process.valid()
        valid = (
            live_pin
            and process.start == start
            and observed is not None
            and observed["window"] == window
            and observed["start"] == start
        )
        guards.append(
            {"stage": stage, "live": live_pin, "window": observed, "valid": valid}
        )
        if not valid:
            msg = "Original failure-capture actor/window changed"
            raise DiagnosticError(msg)

    try:
        pin = OwnedProcess(pid)
        guard(pin, "before-root")
        result["stage"] = "root"
        root_attempted = True
        captures["root"] = desktop.screenshot(path)
        guard(pin, "after-root")
        result["stage"] = "selected"
        captures["selected"] = _capture_failure_drawable(desktop, path, window, result)
        guard(pin, "after-selected")
        result.update(status="complete", stage="complete")
    except (OSError, RuntimeError, ValueError) as error:
        if not root_attempted:
            # Preserve the existing root diagnostic once, without claiming an
            # original-actor join when its admission failed before any capture.
            result["root_unjoined"] = True
            try:
                captures["root"] = desktop.screenshot(path)
            except (OSError, RuntimeError, ValueError) as root_error:
                result["root_error"] = {
                    "class": type(root_error).__name__,
                    "errno": getattr(root_error, "errno", None),
                }
        result["status"] = "partial" if captures else "invalid"
        result["error"] = {
            "class": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
    finally:
        desktop.root = root
        if pin is not None:
            pin.close()
    return result


def failure_checkpoint(arguments: list[str]) -> dict[str, object]:
    """Retain setup operands and pixels inside the existing capture child's bound."""
    selected = tuple(int(value) for value in arguments[2:5])
    bootstrap = (
        xenia_bootstrap.snapshot(
            (int(arguments[5]), int(arguments[6])),
            owner_pid=os.getppid(),
            directory=Path(arguments[1]).parent,
        )
        if len(arguments) == BOOTSTRAP_CAPTURE_ARGUMENT_COUNT
        else None
    )
    result: dict[str, object] = {
        "status": "invalid",
        "root_unjoined": True,
        "captures": {},
    }
    desktop = None
    try:
        desktop = Desktop()
        if selected[0]:
            result = capture_failure_pair(
                desktop=desktop,
                path=Path(arguments[1]),
                selected=(selected[0], selected[1], selected[2]),
            )
        else:
            result["captures"] = {"root": desktop.screenshot(Path(arguments[1]))}
    except (OSError, RuntimeError, ValueError) as error:
        result["error"] = {
            "class": type(error).__name__,
            "errno": getattr(error, "errno", None),
        }
    finally:
        if desktop is not None:
            desktop.close()
    if bootstrap is not None:
        result["bootstrap"] = bootstrap
    return result


def main() -> int:
    """Run the authenticated capture child with its original bounded modes."""
    arguments = sys.argv[1:]
    if len(arguments) == CAPTURE_ARGUMENT_COUNT and arguments[0] == "capture":
        desktop = Desktop()
        try:
            json.dump(desktop.screenshot(Path(arguments[1])), sys.stdout)
        finally:
            desktop.close()
        return 0
    if (
        len(arguments)
        in (FAILURE_CAPTURE_ARGUMENT_COUNT, BOOTSTRAP_CAPTURE_ARGUMENT_COUNT)
        and arguments[0] == "capture-failure"
    ):
        json.dump(failure_checkpoint(arguments), sys.stdout)
        return 0
    message = "Expected inspect or frontend diagnostic mode"
    raise DiagnosticError(message)


if __name__ == "__main__":
    raise SystemExit(main())
