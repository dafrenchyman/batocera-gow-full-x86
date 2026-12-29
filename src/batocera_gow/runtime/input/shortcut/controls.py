"""Session-owned fixed input controls with exact peer and ancestry admission."""

import os
import select
import struct
import time
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.events import PointerButtonObservation
from batocera_gow.runtime.input.gamepad import SessionGamepad
from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat
from batocera_gow.runtime.input.processes import command_line
from batocera_gow.runtime.input.requests import transport_binding
from batocera_gow.runtime.input.stock_details import stock_details
from batocera_gow.runtime.resources import RUNTIME_ROOT

from .protocol import CHORD_REQUEST_SECONDS, PAIR_SIZE

if TYPE_CHECKING:
    from .contracts import ControlsAuthority

CHORD_HOLD_SECONDS = 0.25
CHORD_OBSERVE_SECONDS = 1.0
POINTER_CASE = "stock_context_pointer_button"
POINTER_FINISH_SECONDS = 0.25
_POINTER_SOUTH = 304
_SUITE_EDGE_FIELDS = {"command", "operation", "type", "code", "value"}
_POINTER_EDGE_FIELDS = _SUITE_EDGE_FIELDS | {"observe_pointer"}


class SessionControls:
    """Own fixed suite-pad authority, pointer observation and receiver process pins."""

    def __init__(self, owner: "ControlsAuthority") -> None:
        """Borrow the session while owning only suite-pad and receiver pin lifetimes."""
        self.owner = owner
        self.pad: SessionGamepad | None = None
        self.pad_owner: OwnedProcess | None = None
        self.pointer_observation: PointerButtonObservation | None = None
        self.receiver_owner: OwnedProcess | None = None
        self.receiver_binding: dict[str, object] | None = None

    def receiver_peer(self, peer: OwnedProcess) -> None:
        """Bind only the exact installed receiver and its live LabWC ancestry."""
        binding = transport_binding(self.owner.diagnostic_env)
        if command_line(peer.pid)[:2] != [
            "/usr/bin/python3",
            str(RUNTIME_ROOT / "transport_probe.py"),
        ] or not Path(f"/proc/{peer.pid}/exe").samefile("/usr/bin/python3"):
            message = "Receiver role requires the installed transport probe"
            raise PermissionError(message)
        if self.receiver_binding is not None and binding != self.receiver_binding:
            message = "Receiver diagnostic binding changed"
            raise PermissionError(message)
        if self.receiver_owner is not None and (
            not self.receiver_owner.valid()
            or (peer.pid, peer.start)
            != (self.receiver_owner.pid, self.receiver_owner.start)
        ):
            message = "Receiver role belongs to another pinned process"
            raise PermissionError(message)
        current = peer.pid
        while current != self.owner.compositor.pid:
            if current <= 1:
                message = "Receiver peer is outside owned LabWC ancestry"
                raise PermissionError(message)
            current, _start = process_stat(current)
        if not peer.valid() or not self.owner.compositor.valid():
            raise ProcessLookupError(peer.pid)
        if self.receiver_owner is None:
            self.receiver_owner = OwnedProcess(peer.pid)
            self.receiver_binding = binding

    def pad_peer(self, peer: OwnedProcess, *, receiver: bool = False) -> None:
        """Keep emulator admission; allow only the separately bound receiver."""
        if receiver and command_line(peer.pid)[:2] == [
            "/usr/bin/python3",
            str(RUNTIME_ROOT / "transport_probe.py"),
        ]:
            self.receiver_peer(peer)
        elif command_line(peer.pid)[:2] != [
            "/usr/bin/python3",
            str(RUNTIME_ROOT / "emulator_probe.py"),
        ] or not Path(f"/proc/{peer.pid}/exe").samefile("/usr/bin/python3"):
            msg = "Fixed suite pad requires the installed emulator probe"
            raise PermissionError(msg)
        if self.pad_owner is not None and (
            not self.pad_owner.valid()
            or self.pad_owner.pid != peer.pid
            or self.pad_owner.start != peer.start
        ):
            msg = "Fixed suite pad belongs to another live probe"
            raise PermissionError(msg)
        current = peer.pid
        while current != self.owner.compositor.pid:
            if current <= 1:
                msg = "Fixed suite pad peer is outside owned LabWC ancestry"
                raise PermissionError(msg)
            current, _start = process_stat(current)

    def close_pad(self) -> None:
        """Release the pointer observer and pad before closing its process pin."""
        if self.pointer_observation is not None:
            self.pointer_observation.close()
        try:
            if self.pad is not None:
                pad, self.pad = self.pad, None
                pad.close()
        finally:
            if self.pad_owner is not None:
                self.pad_owner.close()
                self.pad_owner = None

    def arm_pointer(self, peer: OwnedProcess) -> None:
        """Open the three case-owned inputs before the original Guide write."""
        pad = self.pad
        if not self.pointer_receiver(peer) or self.pad_owner is None or pad is None:
            message = "Pointer observation requires the selected receiver and its pad"
            raise PermissionError(message)
        if self.pointer_observation is not None:
            return
        source, active = pad.source, self.owner.active
        self.pointer_observation = PointerButtonObservation(
            {
                "pad": source.node if source is not None else None,
                "shortcut": active.node if active is not None else None,
                "final": self.owner.final.node,
            }
        )

    def pointer_receiver(self, peer: OwnedProcess) -> bool:
        """Match only the selected pointer receiver and original peer pin."""
        return (
            self.owner.diagnostic_env.get("GOW_INPUT_TRIAL_CASE") == POINTER_CASE
            and self.receiver_owner is not None
            and (peer.pid, peer.start)
            == (self.receiver_owner.pid, self.receiver_owner.start)
        )

    def finish_pointer(self) -> dict[str, object]:
        """Collect the armed pointer observation before closing its readers."""
        trace = self.pointer_observation
        if trace is None:
            return {"status": "not-armed"}
        try:
            return {
                "status": "collected",
                "armed": trace.armed,
                "after_action": trace.collect(),
            }
        finally:
            trace.close()

    def suite_edge(
        self, peer: OwnedProcess, pad: SessionGamepad, request: Mapping[str, object]
    ) -> dict[str, object]:
        """Validate and emit one original fixed-pad edge."""
        observe = (
            request.keys() == _POINTER_EDGE_FIELDS
            and request.get("observe_pointer") is True
        )
        if request.keys() != _SUITE_EDGE_FIELDS and not observe:
            msg = "Invalid fixed suite pad operation"
            raise ValueError(msg)
        kind, code, value = request["type"], request["code"], request["value"]
        if type(kind) is not int or type(code) is not int or type(value) is not int:
            msg = "Fixed suite pad edges require numeric values"
            raise ValueError(msg)
        if observe:
            if (kind, code, value) != (1, pad.definition["guide_code"], 1):
                msg = "Pointer observation must precede the original Guide edge"
                raise ValueError(msg)
            self.arm_pointer(peer)
        trace = self.pointer_observation
        before_release = (
            trace.collect()
            if trace is not None and (kind, code, value) == (1, _POINTER_SOUTH, 0)
            else None
        )
        pad.edges.edge(kind=kind, code=code, value=value)
        state = pad.state()
        if trace is not None and before_release is not None:
            state["pointer_before_release"] = before_release
            state["pointer_armed"] = trace.armed
        return state

    def suite(  # noqa: C901, PLR0912 - enforce each fixed-pad operation's exact request and current owner.
        self, peer: OwnedProcess, request: Mapping[str, object]
    ) -> dict[str, object]:
        """Dispatch only exact operations on this peer-owned fixed pad."""
        self.pad_peer(peer, receiver=True)
        operation = request.get("operation")
        if operation == "create" and set(request) == {"command", "operation"}:
            if self.pad is not None:
                msg = "Fixed suite pad already exists"
                raise RuntimeError(msg)
            owner = OwnedProcess(peer.pid)
            try:
                self.pad = SessionGamepad(gid=self.owner.gid, root=self.owner.root)
                self.pad_owner = owner
                if not peer.valid():
                    raise ProcessLookupError(peer.pid)  # noqa: TRY301 - close the newly owned pad on peer loss.
                return self.pad.state()
            except BaseException:
                if self.pad_owner is None:
                    owner.close()
                self.close_pad()
                raise
        if self.pad is None:
            msg = "Fixed suite pad is absent"
            raise RuntimeError(msg)
        if operation == "pointer-finish" and set(request) == {"command", "operation"}:
            if not self.pointer_receiver(peer):
                msg = "Pointer observation belongs to the selected receiver"
                raise PermissionError(msg)
            return self.finish_pointer()
        if operation == "edge":
            return self.suite_edge(peer, self.pad, request)
        if set(request) == {"command", "operation"} and operation in (
            "syn",
            "neutral",
            "close",
        ):
            if operation == "syn":
                self.pad.edges.writer.syn()
            elif operation == "neutral":
                self.pad.edges.neutral()
            else:
                self.close_pad()
                return {"phase": "stopped"}
        else:
            msg = "Invalid fixed suite pad operation"
            raise ValueError(msg)
        return self.pad.state()

    def chord(self, peer: OwnedProcess, action: object) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 - one bounded transaction retains original peer/device/admission, exact events and all cleanup.
        """Observe actual final EV_KEY from ordinary stock controller forwarding."""
        self.pad_peer(peer)
        if action not in ("menu", "exit") or self.pad is None or self.pad.edges.held:
            msg = "Stock chord requires a neutral owned pad and menu/exit"
            raise ValueError(msg)
        if (
            self.owner.stock.emulator is None
            or not self.owner.stock.emulator.valid()
            or self.owner.active is None
        ):
            msg = "Stock chord requires the pinned live emulator and evmapy generation"
            raise PermissionError(msg)
        self.owner.active.guard()
        before, admission_before = self.owner.stock.keyboard.state()
        details = stock_details(self.owner.env, self.owner.final, self.owner.uid)
        context = details["context"]
        if (
            not isinstance(context, list)
            or len(context) != PAIR_SIZE
            or not isinstance(context[1], dict)
        ):
            msg = "Stock chord context shape differs"
            raise ValueError(msg)
        keys = context[1].get(action)
        if type(keys) is int:
            keys = [keys]
        if (
            not isinstance(keys, list)
            or not keys
            or any(type(code) is not int for code in keys)
        ):
            msg = "Stock action is not an actual keyboard chord"
            raise ValueError(msg)
        if self.owner.final.node is None:
            msg = "Final keyboard node disappeared"
            raise RuntimeError(msg)
        modifier_seconds = (
            self.owner.stock.menu_modifier_seconds() if action == "menu" else 0
        )
        if (
            modifier_seconds + CHORD_HOLD_SECONDS + CHORD_OBSERVE_SECONDS
            >= CHORD_REQUEST_SECONDS
        ):
            msg = "Selected hotkey delay exceeds the original chord request bound"
            raise RuntimeError(msg)
        expected = [[1, code, value] for value in (1, 0) for code in keys]
        events: list[list[int]] = []
        event = struct.Struct("llHHi")
        descriptor = self.owner.final.node.open()
        try:
            if read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96):
                msg = "Final keyboard is not neutral before ordinary chord"
                raise RuntimeError(msg)
            guide = self.pad.definition["guide_code"]
            button = 304 if action == "menu" else self.pad.definition["start_code"]
            if type(guide) is not int or type(button) is not int:
                msg = "Invalid fixed suite chord definition"
                raise ValueError(msg)
            try:
                self.pad.edges.edge(kind=1, code=guide, value=1)
                if modifier_seconds:
                    self.pad.edges.writer.syn()
                    time.sleep(modifier_seconds)
                self.pad.edges.edge(kind=1, code=button, value=1)
                self.pad.edges.writer.syn()
                time.sleep(CHORD_HOLD_SECONDS)
            finally:
                self.pad.edges.neutral()
            deadline = time.monotonic() + CHORD_OBSERVE_SECONDS
            while time.monotonic() < deadline:
                if select.select([descriptor], [], [], 0.02)[0]:
                    data = os.read(descriptor, event.size * 64)
                    if len(data) % event.size:
                        msg = "Truncated ordinary final keyboard event"
                        raise RuntimeError(msg)
                    for _seconds, _micros, kind, code, value in event.iter_unpack(data):
                        if kind == 1:
                            events.append([kind, code, value])
                self.owner.check()
            neutral = not read_ioctl_bits(
                descriptor=descriptor, request=0x80604518, size=96
            )
            after, admission_after = self.owner.stock.keyboard.state()
            if (
                events != expected
                or not neutral
                or before != after
                or admission_before != admission_after
            ):
                msg = (
                    "Ordinary controller forwarding lost "
                    "exact-once/final/neutral invariants"
                )
                raise RuntimeError(msg)
            return {
                "status": "passed",
                "action": action,
                "route": "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
                "shortcut_api_used": False,
                "context": context,
                "expected_keys": keys,
                "events": events,
                "neutral": neutral,
                "modifier_seconds": modifier_seconds,
                "device": after,
                "admission": admission_after,
            }
        finally:
            os.close(descriptor)
