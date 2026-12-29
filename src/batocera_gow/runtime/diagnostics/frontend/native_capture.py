"""Capture the pinned native frontend within its original display lifetime."""

import json
import math
import os
import select
import struct
import subprocess
import time
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend.legacy import frontend_ready_flag
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.input.processes import process_identity
from batocera_gow.runtime.resources import publish_bytes

from . import identity as identities

PNG_HEADER_BYTES = 24


def frontend_capture_remaining(deadline: float | None) -> float:
    """Return the original remaining capture interval, refusing expiration."""
    if deadline is None:
        return math.inf
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        message = "Native frontend capture deadline expired"
        raise DiagnosticError(message)
    return remaining


def active_frontend(*, deadline: float | None = None) -> bool:
    """Require actual matching list output, not wlrctl's potentially masked zero."""
    result = subprocess.run(
        [
            "/usr/bin/wlrctl",
            "toplevel",
            "list",
            "app_id:emulationstation",
            "state:active",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=min(5, frontend_capture_remaining(deadline)),
    )
    lines = result.stdout.splitlines()
    return (
        result.returncode == 0
        and not result.stderr
        and len(lines) == 1
        and lines[0].startswith("emulationstation: ")
    )


def capture_native(
    path: Path, mode: ProducerMode, *, deadline: float | None = None
) -> dict[str, object]:
    """Capture matching output geometry within the caller's deadline if provided."""
    data, receipt = read_native_capture(path=path, mode=mode, deadline=deadline)
    publish_bytes(path, data)
    return receipt


def read_native_capture(
    path: Path, mode: ProducerMode, *, deadline: float | None
) -> tuple[bytes, dict[str, object]]:
    """Get the original grim bytes and geometry without publishing evidence."""
    query = subprocess.run(
        ["/usr/bin/wlr-randr", "--json"],
        check=True,
        capture_output=True,
        text=True,
        timeout=min(5, frontend_capture_remaining(deadline)),
    )
    raw: object = json.loads(query.stdout)
    if not isinstance(raw, list):
        message = "Native output query is not an array"
        raise DiagnosticError(message)
    outputs = [object_value(item) for item in raw]
    enabled = [output for output in outputs if output.get("enabled") is True]
    if len(enabled) != 1 or not isinstance(enabled[0].get("name"), str):
        message = "Expected one actual native output"
        raise DiagnosticError(message)
    output = enabled[0]
    modes = output.get("modes")
    if not isinstance(modes, list):
        message = "Native output modes are absent"
        raise DiagnosticError(message)
    current = [
        object_value(item)
        for item in modes
        if object_value(item).get("current") is True
    ]
    if len(current) != 1 or (current[0].get("width"), current[0].get("height")) != (
        mode.width,
        mode.height,
    ):
        message = "Native output differs from immutable producer geometry"
        raise DiagnosticError(message)
    screenshot = subprocess.run(  # noqa: S603 - stock grim with a validated real output name as one argv element.
        ["/usr/bin/grim", "-o", str(output["name"]), "-"],
        check=True,
        capture_output=True,
        timeout=min(10, frontend_capture_remaining(deadline)),
    )
    data = screenshot.stdout
    if (
        len(data) < PNG_HEADER_BYTES
        or data[:8] != b"\x89PNG\r\n\x1a\n"
        or data[12:16] != b"IHDR"
        or struct.unpack("!II", data[16:24]) != (mode.width, mode.height)
    ):
        message = "Native screenshot has incorrect PNG geometry"
        raise DiagnosticError(message)
    frontend_capture_remaining(deadline)
    return data, {
        "path": path.name,
        "width": mode.width,
        "height": mode.height,
        "output": output["name"],
        "mechanism": "stock grim/wlr-screencopy",
        "visual_review": "pending",
        "producer_refresh": mode.refresh,
        "native_refresh": current[0].get("refresh"),
    }


def frontend_checkpoint(
    *,
    capture_path: Path,
    mode: ProducerMode,
    status: dict[str, object],
    frontend: dict[str, object],
    deadline: float,
) -> dict[str, object]:
    """Require the original live identities and activation around one capture."""
    frontend_capture_remaining(deadline)
    compositor = identities.frontend_compositor(status)
    identity = identities.find_frontend_identity(compositor)
    flag = frontend["ready_flag_identity"]
    if identities.frontend_candidate(identity, flag) != frontend:
        message = "Native frontend identity differs from original candidate"
        raise DiagnosticError(message)
    pid, sources = identity["pid"], status["sources"]
    if not isinstance(sources, list):
        message = "Native final source list is absent"
        raise DiagnosticError(message)
    final_pid = object_value(sources[0]).get("source_pid")
    if not isinstance(pid, int) or not isinstance(final_pid, int):
        message = "Native frontend/final process identity is absent"
        raise DiagnosticError(message)
    with ExitStack() as pins:
        handles: list[int] = []
        for value in (pid, compositor, final_pid):
            handle = os.pidfd_open(value)
            pins.callback(os.close, handle)
            handles.append(handle)
        if (
            status.get("app_uid") != os.getuid()
            or status.get("app_gid") != os.getgid()
            or process_identity(compositor)[1] != status.get("compositor_start")
            or process_identity(final_pid)[1] != status.get("final_source_start")
        ):
            message = "Native input/compositor start or app identity differs"
            raise DiagnosticError(message)

        def check() -> None:
            input_permitted()
            if (
                select.select(handles, [], [], 0)[0]
                or not active_frontend(deadline=deadline)
                or frontend_ready_flag(identities.FRONTEND_READY, os.getuid()) != flag
                or identities.native_status(identities.INPUT_STATUS) != status
                or identities.confined_process(
                    pid,
                    uid=os.getuid(),
                    gid=os.getgid(),
                    ancestor=compositor,
                )
                != identity
            ):
                message = "Native frontend/input identity changed during capture"
                raise DiagnosticError(message)
            frontend_capture_remaining(deadline)

        check()
        capture = capture_native(path=capture_path, mode=mode, deadline=deadline)
        check()
    return capture


def wait_frontend_activation(
    deadline: float,
    status: dict[str, object],
    flag: list[int],
    frontend: dict[str, object],
) -> None:
    """Wait for actual ES activation after menu exit within the original deadline."""
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native compositor identity is absent"
        raise DiagnosticError(message)
    while time.monotonic() < deadline:
        input_permitted()
        if (
            identities.native_status(identities.INPUT_STATUS) != status
            or frontend_ready_flag(identities.FRONTEND_READY, os.getuid()) != flag
        ):
            message = "Native frontend/input identity changed during capture"
            raise DiagnosticError(message)
        identity = identities.find_frontend_identity(compositor)
        if any(frontend.get(key) != value for key, value in identity.items()):
            message = "Native frontend identity differs from original candidate"
            raise DiagnosticError(message)
        active = active_frontend()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if active:
            return
        time.sleep(min(0.05, remaining))
    message = "Native frontend return activation deadline expired"
    raise DiagnosticError(message)
