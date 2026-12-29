"""Selected receiver pointer preparation and passive observation."""

import time
from collections.abc import Mapping
from typing import TYPE_CHECKING

from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.input.shortcut.client import request as native_request
from batocera_gow.runtime.input.shortcut.controls import (
    POINTER_CASE,
    POINTER_FINISH_SECONDS,
)

from . import scenarios
from .evidence import CaseRow, Event, ProbeError, require
from .pointer import prepare_labwc_pointer
from .x11_receiver import Receiver

if TYPE_CHECKING:
    from .native_pointer_contract import NativePointerOwner


def pointer_context(state: dict[str, object], name: str) -> dict[str, object]:
    """Project only the selected menu route from the already reached GetDetails."""
    live = state.get("context")
    keys = live.get("keys") if isinstance(live, dict) else None
    shortcut = state.get("shortcut")
    node = shortcut.get("event") if isinstance(shortcut, dict) else None
    mappings = state.get("mappings")
    association: bool | None = None
    if isinstance(node, str) and isinstance(mappings, list):
        matches: list[object] = []
        for mapping in mappings:
            match mapping:
                case [[str(path), *_], [_, dict(actions)]] if path == node:
                    matches.append(actions.get("139"))
        association = matches == ["menu"]
    return {
        "observed_ns": time.monotonic_ns(),
        "trial_context": live.get("name") == name if isinstance(live, dict) else None,
        "menu_is_btn_left": (
            keys.get("menu") in (272, [272]) if isinstance(keys, dict) else None
        ),
        "key_menu_maps_to_menu": association,
    }


def _check_motion_only(
    *, receiver: Receiver, preparation: dict[str, object], events: list[Event]
) -> None:
    if receiver.unknown or any(event["kind"] != "motion" for event in events):
        preparation["status"] = "unexpected-preparation-input"
        message = "Unexpected key or button during LabWC pointer preparation"
        raise ProbeError(message)


def _pointer_preparation_failure(
    result: dict[str, object], error: DiagnosticError | OSError
) -> None:
    result["status"] = "timeout" if isinstance(error, TimeoutError) else "unavailable"
    result["error_class"] = type(error).__name__
    result["error"] = error.errno if isinstance(error, OSError) else str(error)


def _confirm_x11_pointer(
    *, desktop: Desktop, receiver: Receiver, trace: dict[str, object], deadline: float
) -> None:
    target: dict[str, object] = {"route": "owned-x11-core-query-pointer"}
    trace["x11_after_motion"] = target
    try:
        child = desktop.native_pointer_child(deadline=deadline)
    except InterruptedError:
        raise
    except (DiagnosticError, OSError) as error:
        _pointer_preparation_failure(target, error)
    else:
        target["observed_ns"] = time.monotonic_ns()
        target["status"] = (
            "owned-receiver"
            if child and child == receiver.window
            else "other-x11-window"
            if child
            else "root-or-other-screen"
        )
    require(
        target["status"] == "owned-receiver",
        "X11 pointer target was not proven to be the owned receiver",
    )


def pad_request(
    self: "NativePointerOwner", value: Mapping[str, object]
) -> dict[str, object]:
    # Arm inside the existing Guide write request. No separate readiness
    # handshake or observed input is required to send the original chord.
    """Send the fixed pad request while retaining pointer-arm observations."""
    trace = self.pointer_trace
    if trace is None:
        return native_request(value)
    if self.pointer_arm_pending and value.get("operation") == "edge":
        self.pointer_arm_pending = False
        value = {**value, "observe_pointer": True}
    result = native_request(value)
    if "pointer_before_release" in result:
        trace["before_release"] = result["pointer_before_release"]
        trace["armed"] = result.get("pointer_armed")
    return result


def prepare_pointer_button(self: "NativePointerOwner") -> None:
    """Establish the owned pointer position before the unchanged click sequence."""
    trace = self.pointer_trace
    if trace is None:
        self.active_receiver().reset_pointer()
        return
    preparation: dict[str, object] = {
        "route": "private-labwc-virtual-pointer",
        "status": "unavailable",
    }
    trace["preparation"] = preparation
    desktop, compositor, mode = self.desktop, self.compositor, self.mode
    if desktop is None or compositor is None or mode is None:
        message = "Owned LabWC, X11 display or producer mode is missing"
        raise ProbeError(message)
    receiver = self.active_receiver()
    deadline = time.monotonic() + POINTER_PREPARATION_SECONDS
    try:
        require(
            desktop.dimensions() == (mode.width, mode.height),
            "Owned X11 dimensions differ from the pointer preparation mode",
        )
        _check_motion_only(
            receiver=receiver, preparation=preparation, events=receiver.read()
        )
        x, y = prepare_labwc_pointer(
            compositor=compositor, mode=mode, deadline=deadline
        )
    except InterruptedError:
        raise
    except (DiagnosticError, OSError) as error:
        _pointer_preparation_failure(preparation, error)
        message = "LabWC pointer preparation did not complete"
        raise ProbeError(message) from error
    preparation["status"] = "motion-not-observed"
    preparation["expected_position"] = [x, y]
    self.observe_prepared_motion(
        receiver=receiver,
        preparation=preparation,
        position=(x, y),
        deadline=deadline,
    )
    _confirm_x11_pointer(
        desktop=desktop, receiver=receiver, trace=trace, deadline=deadline
    )
    _check_motion_only(
        receiver=receiver,
        preparation=preparation,
        events=receiver.collect(max(0.0, deadline - time.monotonic())),
    )


def observe_prepared_motion(
    *,
    receiver: Receiver,
    preparation: dict[str, object],
    position: tuple[int, int],
    deadline: float,
) -> None:
    """Observe the preparation movement without accepting unrelated input events."""
    x, y = position
    while (remaining := deadline - time.monotonic()) > 0:
        input_permitted()
        events = receiver.read()
        _check_motion_only(receiver=receiver, preparation=preparation, events=events)
        for event in events:
            if (
                event["kind"] == "motion"
                and max(abs(event["x"] - x), abs(event["y"] - y))
                <= POINTER_POSITION_TOLERANCE
                and time.monotonic() < deadline
            ):
                preparation["status"] = "owned-receiver-motion"
                preparation["motion"] = event
                return
        time.sleep(min(0.005, remaining))
    message = "Owned X11 receiver did not observe LabWC pointer motion"
    raise ProbeError(message)


def pointer_button(self: "NativePointerOwner", row: CaseRow) -> None:
    """Establish the pointer with motion before the unchanged stock click."""
    if self.selected_case != POINTER_CASE:
        scenarios.pointer_button(self, row)
        return
    trace: dict[str, object] = {"schema": 1, "status": "not-armed"}
    if self.pointer_context is not None:
        trace["context_before_canary"] = self.pointer_context
    row["pointer_observation"] = trace
    self.pointer_trace = trace
    self.pointer_arm_pending = True
    try:
        scenarios.pointer_button(self, row)
    finally:
        try:
            if not self.pointer_arm_pending:
                self.finish_pointer_observation(trace)
        finally:
            self.pointer_trace = None
            self.pointer_arm_pending = False


def finish_pointer_observation(trace: dict[str, object]) -> None:
    """Finish the already armed pointer observation within its original deadline."""
    try:
        result = native_request(
            {"command": "suite-pad", "operation": "pointer-finish"},
            timeout=POINTER_FINISH_SECONDS,
        )
    except InterruptedError:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        trace["status"] = "finish-unavailable"
        trace["error_class"] = type(error).__name__
        if isinstance(error, OSError):
            trace["errno"] = error.errno
    else:
        trace.update(
            (key, result[key])
            for key in ("status", "armed", "after_action")
            if key in result
        )


POINTER_PREPARATION_SECONDS = 0.05


POINTER_POSITION_TOLERANCE = 2  # wl_fixed and Xwayland root-coordinate rounding.
