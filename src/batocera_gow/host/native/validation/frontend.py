"""Effect-free frontend evidence validation shared by live and retained readers."""

import re

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.input import INODE_ID_FIELDS
from batocera_gow.host.native.validation.keyboard import validate_native_keyboard


def validate_native_consumers(
    case: NativeCase,
    report: dict[str, object],
    status: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Require logical protocols, exact selected contexts and real X11 identity."""
    protocols = (("wayland", "wayland"), ("x11", "gl_sdl"))
    command_prefix = [
        "/usr/bin/retroarch",
        "--menu",
        "--verbose",
        "--config",
        "/etc/retroarch.cfg",
        "--appendconfig",
    ]
    consumers = [record(value) for value in sequence(report.get("consumers"))]
    if len(consumers) != len(protocols):
        msg = "Native Wayland/X11 consumer observations are incomplete"
        raise NativeError(msg)
    for consumer, (protocol, context) in zip(consumers, protocols, strict=True):
        name = "retroarch-" + protocol
        identity = record(consumer.get("process"))
        cleanup = record(consumer.get("cleanup"))
        command = sequence(consumer.get("argv"))
        pid, start = identity.get("pid"), identity.get("start")
        if (
            consumer.get("status") != "passed"
            or consumer.get("name") != name
            or consumer.get("executable") != "/usr/bin/retroarch"
            or command[: len(command_prefix)] != command_prefix
            or len(command) != len(command_prefix) + 1
            or consumer.get("display_protocol") != protocol
            or consumer.get("observed_gl_context") != context
            or consumer.get("capture") != name + ".png"
            or consumer.get("log") != name + ".log"
            or case.name + "-" + name + ".log" not in case.captures
            or identity.get("uid") != settings.uid
            or identity.get("gid") != settings.gid
            or identity.get("ancestor") != status.get("compositor_pid")
            or identity.get("capability_free") is not True
            or identity.get("no_new_privileges") is not True
            or type(pid) is not int
            or pid <= 1
            or type(start) is not int
            or start <= 0
            or cleanup.get("owned_group_terminated") is not True
            or type(cleanup.get("returncode")) is not int
            or cleanup.get("natural_game_exit") != "not tested"
        ):
            msg = "Native stock consumer identity, display or cleanup differs"
            raise NativeError(msg)
        if protocol == "x11":
            window = record(consumer.get("x11_window"))
            listener = record(window.get("listener"))
            if (
                consumer.get("pid_window_join") != "authenticated-X11-window"
                or window.get("pid") != pid
                or window.get("start") != start
                or type(window.get("window")) is not int
                or number(window.get("window")) <= 0
                or window.get("active") is not True
                or listener.get("uid") != settings.uid
                or listener.get("gid") != settings.gid
                or listener.get("pid") != status.get("compositor_pid")
                or listener.get("start") != status.get("compositor_start")
                or listener.get("executable") != "/usr/bin/labwc"
                or listener.get("authentication")
                != "SO_PEERCRED-owned-compositor-listener"
            ):
                msg = "Native X11 consumer window or owned listener identity differs"
                raise NativeError(msg)
        elif (
            consumer.get("pid_window_join")
            != "not provided by foreign-toplevel protocol"
            or consumer.get("x11_window") is not None
        ):
            msg = "Native Wayland consumer window evidence differs"
            raise NativeError(msg)


def validate_native_frontend(
    case: NativeCase, report: dict[str, object], *, settings: ValidationSettings
) -> list[dict[str, object]]:
    """Validate confined candidate and same-frontend return capture observations."""
    frontend = record(report.get("frontend"))
    status = record(report.get("transport"))
    integrity = record(record(case.isolation).get("packaged_integrity"))
    approved = sequence(integrity.get("approved_process_ids"))
    flag = sequence(frontend.get("ready_flag_identity"))
    expected = [record(item) for item in sequence(report.get("captures"))]
    capture_names: tuple[str, ...] = (
        "frontend-ready",
        "retroarch-wayland",
        "retroarch-x11",
        "frontend-returned",
        "frontend-keyboard-before",
        "frontend-keyboard-after-1",
        "frontend-keyboard-after-2",
    )
    if settings.frontend_scope == "display":
        capture_names = capture_names[:4]
    if (
        status != integrity.get("native_input")
        or frontend.get("pid") not in approved
        or frontend.get("ancestor") != status.get("compositor_pid")
        or frontend.get("uid") != settings.uid
        or frontend.get("gid") != settings.gid
        or frontend.get("capability_free") is not True
        or frontend.get("no_new_privileges") is not True
        or frontend.get("active_app_id") != "emulationstation"
        or frontend.get("pid_window_join")
        != "not provided by foreign-toplevel protocol"
        or frontend.get("executable") != "emulationstation"
        or frontend.get("initialization_candidate") is not True
        or frontend.get("visual_review") != "pending"
        or "completed_initialization" in frontend
        or record(report.get("returned_frontend")) != frontend
        or len(flag) != INODE_ID_FIELDS
        or flag[2] != settings.uid
        or len(expected) != len(capture_names)
        or expected[0].get("path") != "frontend-ready.png"
        or expected[0].get("width") != settings.requested_mode.width
        or expected[0].get("height") != settings.requested_mode.height
        or expected[0].get("producer_refresh") != settings.requested_mode.refresh
    ):
        msg = (
            "Native frontend candidate, return, producer "
            "or independent identity differs"
        )
        raise NativeError(msg)
    validate_native_consumers(
        case=case, report=report, status=status, settings=settings
    )
    if settings.frontend_scope == "full":
        validate_native_keyboard(case, report)
    elif (
        "keyboard_source" in report
        or case.keyboard_binding is not None
        or case.keyboard_observation is not None
        or any("keyboard" in name for name in case.captures)
    ):
        msg = "Unexpected keyboard evidence in display frontend scope"
        raise NativeError(msg)
    by_name = {text(capture.get("path")): capture for capture in expected}
    if set(by_name) != {name + ".png" for name in capture_names}:
        msg = "Native consumer capture identities are missing or duplicated"
        raise NativeError(msg)
    positions = {
        text(capture.get("path")): index for index, capture in enumerate(expected)
    }
    overlays = [
        positions[name + ".png"] for name in ("retroarch-wayland", "retroarch-x11")
    ]
    ordered = (
        (
            "frontend-ready",
            "frontend-keyboard-before",
            "frontend-keyboard-after-1",
            "frontend-keyboard-after-2",
        )
        if settings.frontend_scope == "full"
        else ("frontend-ready",)
    )
    indices = [positions[name + ".png"] for name in ordered]
    if not (
        indices == sorted(indices)
        and indices[-1]
        < min(overlays)
        <= max(overlays)
        < positions["frontend-returned.png"]
    ):
        msg = "Native capture order differs from selected frontend scope"
        raise NativeError(msg)
    if settings.frontend_scope == "display" and overlays != sorted(overlays):
        msg = "Display scope requires Wayland then X11 capture order"
        raise NativeError(msg)
    for capture in expected:
        if (
            capture.get("width") != settings.requested_mode.width
            or capture.get("height") != settings.requested_mode.height
            or capture.get("producer_refresh") != settings.requested_mode.refresh
        ):
            msg = "Native consumer capture differs from the actual session mode"
            raise NativeError(msg)
    return expected


def validate_frontend(
    report: dict[str, object], *, settings: ValidationSettings
) -> list[dict[str, object]]:
    """Validate actual frontend readiness and pinned final input ownership."""
    frontend, transport = (
        record(report.get("frontend")),
        record(report.get("transport")),
    )
    if (
        frontend.get("active_window") is not True
        or frontend.get("completed_initialization") is not True
        or frontend.get("pinned_final_source_live") is not True
        or frontend.get("executable") != "emulationstation"
        or len(sequence(frontend.get("ready_flag_identity"))) != INODE_ID_FIELDS
        or transport.get("ready") is not True
        or transport.get("worker_connected") is not True
    ):
        msg = "Normal frontend readiness or final worker evidence missing"
        raise NativeError(msg)
    final = record(transport.get("final"))
    approved = sequence(transport.get("approved_process_ids"))
    flag = sequence(frontend.get("ready_flag_identity"))
    if (
        transport.get("app_uid") != settings.uid
        or final.get("role") != "final"
        or final.get("name") != "batocera hotkeys"
        or final.get("source_pid") not in approved
        or frontend.get("pid") not in approved
        or flag[2] != settings.uid
        or not re.fullmatch(r"input[0-9]+", text(final.get("sysname")))
        or not re.fullmatch(r"/dev/input/event[0-9]+", text(final.get("node")))
    ):
        msg = "Pinned frontend/final-source observation is incomplete"
        raise NativeError(msg)
    expected = [record(v) for v in sequence(report.get("captures"))]
    if len(expected) != 1 or expected[0].get("path") != "frontend-ready.png":
        msg = "Normal frontend readiness capture missing"
        raise NativeError(msg)
    return expected
