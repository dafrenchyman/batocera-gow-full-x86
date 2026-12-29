"""Borrow the fixture lifetime to drive pointer, finite-step and exit scenarios."""

import base64
import io
import json
import os
import stat
import subprocess
import sys
from contextlib import ExitStack, redirect_stderr
from typing import TYPE_CHECKING

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.session import labwc_processes
from tests.integration.local.runtime.input.transport.processes import (
    cleanup_process,
    start_holder,
)
from tests.integration.local.runtime.input.transport.protocol import CASES
from tests.integration.local.runtime.input.transport.resources import SLEEP_FIXTURE

if TYPE_CHECKING:
    from tests.integration.local.runtime.input.transport.contracts import FixtureContext


def retain_creator(self: "FixtureContext", name: str, resources: ExitStack) -> None:
    """Retain only the selected actual creator and register its owned cleanup."""
    retain_source = self.mode == "retained-creator" and name == "remove-source"
    retain_final = self.mode == "retained-final-creator" and name == "remove-final"
    if retain_source or retain_final:
        if retain_source:
            active = self.service.active
            if active is None or active.pin is None or active.creator is None:
                message = "No actual shortcut creator to retain"
                raise RuntimeError(message)
            copy = active.pin.duplicate(active.creator)
        else:
            copy = self.final.process.duplicate(self.final.number)
        try:
            self.kernel.retainer = start_holder(copy, self.env)
            resources.callback(cleanup_process, self.kernel.retainer)
        finally:
            os.close(copy)


def pointer_case(self: "FixtureContext") -> None:
    """Observe the original source, shortcut and final pointer edges in order."""
    selected = "stock_context_pointer_button"
    self.service.diagnostic_env["GOW_INPUT_TRIAL_CASE"] = selected
    self.drive({"command": "suite-pad", "operation": "create"})
    self.drive({"command": "start"})
    edge = {"command": "suite-pad", "operation": "edge", "type": 1}
    syn: dict[str, object] = {"command": "suite-pad", "operation": "syn"}
    self.result["arm"] = self.drive(
        {**edge, "code": 316, "value": 1, "observe_pointer": True}
    )
    self.drive({**edge, "code": 304, "value": 1})
    self.drive(syn)
    self.result["pre_release"] = self.drive({**edge, "code": 304, "value": 0})
    self.drive({**edge, "code": 316, "value": 0})
    self.drive(syn)
    self.result["finish"] = self.drive(
        {"command": "suite-pad", "operation": "pointer-finish"}
    )
    self.result["edges"] = self.kernel.trace.copy()


def run_cases(self: "FixtureContext", resources: ExitStack) -> bytes:
    """Drive the original finite protocol and retain its actual durable bytes."""
    self.drive({"command": "suite-pad", "operation": "create"})
    self.drive({"command": "start"})
    self.drive({"command": "transport-diagnostic", "operation": "prepare"})
    if self.mode in ("primary-failure", "dual-failure"):
        if self.mode == "dual-failure":
            self.endpoint.unlink()
        (self.root / "primary-missing").read_bytes()
    if self.mode == "early-complete":
        self.drive({"command": "transport-diagnostic", "operation": "complete"})
    else:
        if self.mode == "wrong-peer":
            self.result["wrong_peer"] = self.drive(
                {
                    "command": "transport-diagnostic",
                    "operation": "normal-native-initial",
                },
                peer_index=1,
            )
        for name in CASES:
            retain_creator(self, name, resources)
            response = self.drive(
                {"command": "transport-diagnostic", "operation": name}
            )
            if response.get("ok") is not True:
                break
            if self.mode == "replay" and name == "normal-native-initial":
                self.drive({"command": "transport-diagnostic", "operation": name})
                break
            if self.mode == "no-post-final-edges" and name == "remove-final":
                before = len(self.kernel.trace)
                self.result["post_final"] = self.drive(
                    {
                        "command": "suite-pad",
                        "operation": "edge",
                        "type": 1,
                        "code": 304,
                        "value": 1,
                    }
                )
                self.result["post_final_edge_delta"] = len(self.kernel.trace) - before
    raw = self.durable.read_bytes()
    info = self.durable.stat()
    self.result.update(
        receipt=json.loads(raw),
        durable_bytes=base64.b64encode(raw).decode(),
        durable_owner=[info.st_uid, info.st_gid],
        durable_mode=stat.S_IMODE(info.st_mode),
        durable_nlink=info.st_nlink,
        replies=self.replies,
        source_trace=self.kernel.trace.copy(),
    )
    return raw


def completed_exit(self: "FixtureContext", resources: ExitStack, raw: bytes) -> None:
    """Require actual compositor settlement and preserve the original receipt."""
    original_start = self.compositor_pin.start
    self.compositor_pin.start += 1
    try:
        labwc_processes.owned_compositor_live(self.compositor, self.compositor_pin)
    except RuntimeError as error:
        stale_refusal: str | None = str(error)
    else:
        stale_refusal = None
    finally:
        self.compositor_pin.start = original_start
    replacement = subprocess.Popen(  # noqa: S603 - fixed owned sleep fixture under the current interpreter.
        [sys.executable, str(SLEEP_FIXTURE)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    self.processes.children.append(replacement)
    resources.callback(cleanup_process, replacement)
    try:
        labwc_processes.owned_compositor_live(replacement, self.compositor_pin)
    except RuntimeError as error:
        replacement_refusal: str | None = str(error)
    else:
        replacement_refusal = None
    cleanup_process(replacement)
    loop_poll = self.compositor.poll()
    input_shortcut_protocol.send_packet(
        self.display_parent,
        {
            "stop": True,
            "exit": 7 if self.mode == "completed-nonzero" else 0,
            "signal": 15 if self.mode == "completed-signal" else 0,
        },
    )
    self.compositor.wait(timeout=3)
    try:
        settled: bool | None = labwc_processes.owned_compositor_live(
            self.compositor, self.compositor_pin
        )
    except RuntimeError as error:
        settled = None
        completion_refusal: str | None = str(error)
    else:
        completion_refusal = None
    wait_stderr = io.StringIO()
    wait_status: int | None = None
    if settled is False:
        with (
            self.log.open(encoding="utf-8") as stream,
            redirect_stderr(wait_stderr),
        ):
            wait_status = labwc_processes.wait_for_compositor_exit(
                self.compositor, stream
            )
    self.service.tick()
    self.result["completed_exit"] = {
        "returncode": self.compositor.returncode,
        "loop_poll": loop_poll,
        "wait_status": wait_status,
        "wait_stderr": wait_stderr.getvalue(),
        "compositor_live": self.compositor_pin.valid(),
        "settled_live": settled,
        "completion_refusal": completion_refusal,
        "stale_refusal": stale_refusal,
        "replacement_refusal": replacement_refusal,
        "receipt_unchanged": self.durable.read_bytes() == raw,
    }
