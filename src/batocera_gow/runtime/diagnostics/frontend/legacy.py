"""Observe the ordinary legacy frontend under one display and process lifetime."""

import contextlib
import os
import select
import stat
import time
from pathlib import Path

from batocera_gow.runtime import resources
from batocera_gow.runtime.diagnostics.frontend.capture import (
    capture_checkpoint,
    publish_selected_log,
    validate_timeout,
)
from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    confined_credentials,
)
from batocera_gow.runtime.diagnostics.input.inspection.legacy import transport_ready
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.input.processes import proc_fields
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

_FRONTEND_READY_NAME = "/tmp/emulationstation.ready"  # noqa: S108


def frontend_ready_flag(path: Path, uid: int) -> list[int] | None:
    """Read ES's stock post-splash readiness flag in the private container.

    Batocera ES 2c29a330e487210a7d51ad2650bb7b280ea44c86 sets this
    after closeSplashScreen, preload, input initialization and goToStart.
    """
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != uid:
        message = "Stock ES ready flag is not an app-owned regular file"
        raise DiagnosticError(message)
    return [info.st_dev, info.st_ino, info.st_uid]


def _frontend_observation(
    desktop: Desktop, directory: Path, handles: contextlib.ExitStack
) -> dict[str, object] | None:
    """Capture only a ready, confined ES window while pinning both live actors.

    Newly opened pidfds transfer to the observer's cleanup stack, including when
    later qualification fails. The display and cleanup stack remain borrowed.
    """
    ready = transport_ready(Path("/run/gow-full-x86-input-transport.json"))
    pid = desktop.active_pid()
    if ready is None or pid is None:
        return None
    approved = ready["approved_process_ids"]
    if not isinstance(approved, list) or pid not in approved:
        message = "Active ES window is not an approved app descendant"
        raise DiagnosticError(message)
    executable = Path(f"/proc/{pid}/exe").resolve().name
    flag = frontend_ready_flag(Path(_FRONTEND_READY_NAME), os.getuid())
    if executable != "emulationstation" or flag is None:
        return None
    try:
        confined_credentials(
            proc_fields(Path(f"/proc/{pid}/status")), os.getuid(), os.getgid()
        )
    except DiagnosticError as error:
        message = "Active frontend lost non-root capability-free identity"
        raise DiagnosticError(message) from error
    descriptor = os.pidfd_open(pid)
    handles.callback(os.close, descriptor)
    final = object_value(ready.get("final"))
    final_pid = final.get("source_pid")
    if type(final_pid) is not int or final_pid not in approved:
        message = "Final source process is not an approved app descendant"
        raise DiagnosticError(message)
    final_descriptor = os.pidfd_open(final_pid)
    handles.callback(os.close, final_descriptor)
    if select.select([descriptor, final_descriptor], [], [], 0)[0]:
        message = "Frontend died before readiness capture"
        raise DiagnosticError(message)
    capture = capture_checkpoint(directory / "frontend-ready.png")
    after = transport_ready(Path("/run/gow-full-x86-input-transport.json"))
    if (
        select.select([descriptor, final_descriptor], [], [], 0)[0]
        or desktop.active_pid() != pid
        or frontend_ready_flag(Path(_FRONTEND_READY_NAME), os.getuid()) != flag
        or after is None
        or after.get("final") != ready.get("final")
    ):
        message = "Pinned frontend/transport identity changed during capture"
        raise DiagnosticError(message)
    return {
        "status": "passed",
        "frontend": {
            "pid": pid,
            "executable": executable,
            "active_window": True,
            "completed_initialization": True,
            "ready_flag_identity": flag,
            "pinned_final_source_live": True,
        },
        "transport": ready,
        "captures": [capture],
    }


def _wait_frontend(
    desktop: Desktop,
    directory: Path,
    deadline: float,
    handles: contextlib.ExitStack,
) -> dict[str, object]:
    """Wait for the first lease, then require uninterrupted permission/readiness."""
    armed = False
    while time.monotonic() < deadline:
        try:
            input_permitted()
            armed = True
        except InterruptedError:
            if armed:
                raise
            # Before the first inspection lease this observer remains read-only.
            time.sleep(0.05)
            continue
        observation = _frontend_observation(desktop, directory, handles)
        if observation is not None:
            if os.environ.get("GOW_INTEGRATION_CASE", "").startswith("frontend/"):
                # Resolve diagnostic collection only at genuine ready state.
                from batocera_gow.runtime.diagnostics.system.resolution import (  # noqa: PLC0415 - resolve only after the frontend reaches ready state.
                    collection as resolution_collection,
                )

                observation["resolution_contract"] = (
                    resolution_collection.collect_resolution_contract(
                        selection=ImageSelection.load(
                            RUNTIME_ROOT / "image-selection.json"
                        ),
                        directory=directory,
                        deadline=deadline,
                    )
                )
            return observation
        time.sleep(0.05)
    message = "Normal frontend/ready worker/final source deadline expired"
    raise DiagnosticError(message)


def _failure_capture(directory: Path) -> list[dict[str, object]]:
    """Retain one actual failed-checkpoint capture or an explicit unavailability."""
    try:
        capture = capture_checkpoint(directory / "frontend-failure.png")
    except (OSError, DiagnosticError):
        return [{"status": "unavailable", "checkpoint": "frontend-failure"}]
    return [capture]


def _frontend_startup(directory: Path, timeout: float) -> tuple[Desktop, float]:
    """Validate the app observer, publish startup and transfer its open display."""
    if os.getuid() == 0:
        message = "Frontend observer must use app UID"
        raise DiagnosticError(message)
    validate_timeout(timeout)
    deadline = time.monotonic() + timeout
    resources.publish_json(
        directory / "startup.json",
        {
            "uid": os.getuid(),
            "gid": os.getgid(),
            "mode": "normal-frontend-observer",
        },
    )
    return Desktop(), deadline


def _observation_error(error: OSError | ValueError | DiagnosticError) -> str:
    """Keep explicit refusal reasons but discard arbitrary private OS/parser text."""
    if isinstance(error, DiagnosticError) or (
        isinstance(error, InterruptedError) and error.errno is None
    ):
        return str(error)
    if isinstance(error, OSError):
        return "Frontend runtime observation unavailable"
    return "Frontend runtime observation malformed"


def observe_frontend(directory: Path, timeout: float) -> int:
    """Observe the ordinary frontend's active ES window and stock ready flag.

    Both the stock post-splash flag and active pinned ES window are required.
    A splash, a process alone or arbitrary pixels cannot pass. The supplied
    directory must already be test-owned. Evidence is published exclusively,
    without replacing prior files. All opened displays/pidfds close on failure.

    Returns:
        Zero only after a qualified capture, otherwise one with failure evidence.

    Raises:
        OSError: If evidence publication or resource cleanup fails.
    """
    result: dict[str, object] = {
        "schema": 1,
        "status": "failed",
        "captures": [],
        "errors": [],
    }
    desktop: Desktop | None = None
    try:
        with contextlib.ExitStack() as handles:
            try:
                desktop, deadline = _frontend_startup(directory, timeout)
                handles.callback(desktop.close)
                result.update(_wait_frontend(desktop, directory, deadline, handles))
            except (OSError, ValueError, DiagnosticError) as error:
                result["errors"] = [_observation_error(error)]
                if desktop is not None:
                    result["captures"] = _failure_capture(directory)
    finally:
        selected_errors = result["errors"]
        lines = (
            [str(value) for value in selected_errors]
            if isinstance(selected_errors, list)
            else []
        )
        publish_selected_log(
            directory, ["normal frontend observation: " + str(result["status"]), *lines]
        )
        resources.publish_json(directory / "frontend-probe.json", result)
    return 0 if result["status"] == "passed" else 1
