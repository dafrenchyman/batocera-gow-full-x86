"""Observe native frontend credentials, ancestry and final-input admission.

Foreign-toplevel supplies app IDs and activation, not PIDs or a native/X11
backend discriminator. Live executable/ancestry credentials are therefore
recorded independently, never misrepresented as an authenticated PID/window join.
"""

import json
import os
import stat
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    application_credential,
)
from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.input.processes import process_identity
from batocera_gow.runtime.selection import ImageSelection, profile_selection

FRONTEND_READY = Path("/tmp/emulationstation.ready")  # noqa: S108 - unchanged stock flag inside the owned container's private /tmp.


INPUT_STATUS = Path("/run/gow-full-x86-input-transport.json")


MAX_STATUS_BYTES = 65536


NATIVE_SELECTION = profile_selection("batocera-v44-v3")


def confined_process(
    pid: int,
    *,
    uid: int,
    gid: int,
    ancestor: int,
    selection: ImageSelection = NATIVE_SELECTION,
) -> dict[str, object]:
    """Read live identity and ancestry under an immutable image's app contract.

    The native default stays strict even for an X11 consumer. Only the explicit
    legacy image selection admits a retained bounding ceiling, never grants.
    Actual capability operands remain in the receipt for later diagnosis.

    Raises:
        DiagnosticError: If credentials, ancestry or the process lifetime differ.
    """
    parent, start = process_identity(pid)
    fields = dict(
        line.split(":", 1)
        for line in Path(f"/proc/{pid}/status").read_text().splitlines()
        if ":" in line
    )
    application_credential(
        fields=fields,
        pid=pid,
        uid=uid,
        gid=gid,
        selection=(
            "legacy-approved"
            if selection.display_backend == "xwayland-openbox"
            else "native-live"
        ),
    )
    visited = {pid}
    current = parent
    while current != ancestor:
        if current <= 1 or current in visited:
            message = "Native frontend is outside the owned compositor ancestry"
            raise DiagnosticError(message)
        visited.add(current)
        current, _ = process_identity(current)
    if process_identity(pid) != (parent, start):
        message = "Native frontend identity changed during inspection"
        raise DiagnosticError(message)
    return {
        "pid": pid,
        "parent": parent,
        "start": start,
        "uid": uid,
        "gid": gid,
        "groups": [int(value) for value in fields.get("Groups", "").split()],
        "capabilities": {
            key: fields.get(key, "").strip()
            for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs")
        },
        "capability_free": True,
        "no_new_privileges": True,
        "ancestor": ancestor,
    }


def native_status(path: Path) -> dict[str, object] | None:
    """Require root-owned final evdev admission and configured native parent routes.

    Route names describe configuration, not observed parent-client delivery.
    """
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > MAX_STATUS_BYTES
        ):
            message = "Unsafe native input admission status"
            raise DiagnosticError(message)
        status = object_value(json.load(stream))
    if status.get("error"):
        message = "Native input admission failed"
        raise DiagnosticError(message)
    if status.get("ready") is not True:
        return None
    sources = status.get("sources")
    if (
        status.get("display_backend") != "stock-labwc"
        or status.get("route") != "stock-final-keyboard-to-LabWC-libinput"
        or any(
            status.get(key) != "native-parent-seat-to-LabWC-wayland"
            for key in ("parent_keyboard_route", "parent_pointer_route")
        )
        or not isinstance(sources, list)
        or len(sources) != 1
    ):
        message = "Native final evdev or parent-seat route is not stock LabWC"
        raise DiagnosticError(message)
    final = object_value(sources[0])
    if final.get("role") != "final" or final.get("name") != "batocera hotkeys":
        message = "Native final keyboard identity is missing"
        raise DiagnosticError(message)
    for value in (status.get("compositor_pid"), final.get("source_pid")):
        if type(value) is not int or value <= 1:
            message = "Native display/input process identity is absent"
            raise DiagnosticError(message)
    if not isinstance(status.get("input_fds"), list) or not status["input_fds"]:
        message = "Native final keyboard FD admission is absent"
        raise DiagnosticError(message)
    return status


def find_frontend_identity(compositor: int) -> dict[str, object]:
    """Find one actual executable within the owned compositor's app ancestry."""
    candidates: list[dict[str, object]] = []
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            executable = (proc / "exe").resolve().name
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            # Unrelated root/nondumpable actors are intentionally not inspectable.
            # A matched frontend's credential/ancestry failures remain fatal below.
            continue
        if executable != "emulationstation":
            continue
        try:
            candidates.append(
                confined_process(
                    int(proc.name),
                    uid=os.getuid(),
                    gid=os.getgid(),
                    ancestor=compositor,
                )
            )
        except (FileNotFoundError, ProcessLookupError):
            continue
    if len(candidates) != 1:
        message = "Expected exactly one live owned native frontend executable"
        raise DiagnosticError(message)
    return candidates[0]


def frontend_compositor(status: dict[str, object]) -> int:
    """Require the pinned compositor identity from admitted transport evidence."""
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native compositor identity is absent"
        raise DiagnosticError(message)
    return compositor


def frontend_candidate(identity: dict[str, object], flag: object) -> dict[str, object]:
    """Record the stock candidate without claiming a visible menu."""
    return {
        **identity,
        "executable": "emulationstation",
        "initialization_candidate": True,
        "visual_review": "pending",
        "ready_flag_identity": flag,
        "active_app_id": "emulationstation",
        "pid_window_join": "not provided by foreign-toplevel protocol",
    }
