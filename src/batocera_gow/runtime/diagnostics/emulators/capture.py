"""Owned emulator capture operations."""

import os
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    BlankCheckpointError,
)
from batocera_gow.runtime.diagnostics.emulators.pixels import rendered_content
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.frontend.capture import capture_checkpoint
from batocera_gow.runtime.diagnostics.frontend.native_capture import capture_native
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.diagnostics.system.resolution.collection import (
    collect_resolution_contract,
)
from batocera_gow.runtime.display.producer import load_producer_mode
from batocera_gow.runtime.input.process_pins import live
from batocera_gow.runtime.resources import publish_json

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Capture:
    """Borrow the probe lifetime for capture operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def capture_image(self, path: Path) -> dict[str, object]:
        """Use the selected real compositor capture and its immutable geometry."""
        if self.probe.stock.legacy:
            return capture_checkpoint(path)
        mode = load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
        return capture_native(path, mode)

    def checkpoint(self, name: str) -> dict[str, object]:
        """Capture one barrier, requiring nonblank pre-exit pixels."""
        if (
            self.probe.case.backend == "xenia-canary"
            and self.probe.xenia_phase == "cold"
            and name == "emulator-before-exit"
        ):
            name = "xenia-cold-emulator-before-exit"
        if name not in self.probe.captures:
            path = self.probe.directory / (name + ".png")
            capture = self.capture_image(path)
            if name in (
                "emulator-before-exit",
                "xenia-cold-emulator-before-exit",
                "mrboom-title",
            ) and not rendered_content(path):
                message = "Emulator output became blank at exit barrier"
                if name == "mrboom-title":
                    raise ProbeError(message)
                # X11 publishes without overwriting. Leave the checkpoint
                # name free for another capture after readiness returns.
                path.unlink()
                raise BlankCheckpointError
            self.probe.captures[name] = capture
            if (
                name == "mrboom-title"
                and os.environ.get("GOW_PARENT_INPUT_CHECKPOINT") == "1"
            ):
                self.parent_input_checkpoint()
        return self.probe.captures[name]

    def parent_input_checkpoint(self) -> None:
        """Pause only the explicit owned input regression at its real title frame.

        The normal native qualifier never enables this rendezvous. The test
        briefly gives an independently owned receiver focus while this original
        stock emulator, controller, shortcut generation and final stay alive.
        Existing menu/exit and launcher deadlines start after focus is returned.
        """
        require(
            self.probe.case.system == "mrboom" and not self.probe.stock.legacy,
            "Parent input checkpoint requires the stock native MrBoom case",
        )
        root = Path("/shared")
        pinned = self.probe.pinned_emulator()
        publish_json(
            root / "stock-checkpoint.json",
            {
                "schema": 1,
                "pid": pinned.pid,
                "start": pinned.start,
                "probe_pid": os.getpid(),
                "final": self.probe.final_identity,
                "pad_device": self.probe.pad_device,
                "status": "waiting",
            },
        )
        held_control = os.environ.get("GOW_PARENT_INPUT_HOLD_SOURCE") == "1"
        guide_held = False
        deadline = time.monotonic() + (45 if held_control else 20)
        while not (root / "stock-continue").exists():
            self.probe.permission()
            self.probe.chords.require_original_emulator()
            require(
                live(self.probe.emulator_descriptor()),
                "Original emulator exited at parent checkpoint",
            )
            require(
                time.monotonic() < deadline, "Parent input checkpoint deadline expired"
            )
            if held_control and not guide_held and (root / "hold-guide").exists():
                self.probe.active_pad().write(
                    self.probe.evdev.ecodes.EV_KEY,
                    self.probe.definition["guide_code"],
                    1,
                )
                # Stock evmapy has no Guide-only action. Hold its real menu
                # chord so owner loss must release actual final keys.
                self.probe.active_pad().write(
                    self.probe.evdev.ecodes.EV_KEY,
                    self.probe.definition["buttons"][0],
                    1,
                )
                self.probe.active_pad().syn()
                guide_held = True
                publish_json(
                    root / "guide-held.json",
                    {
                        "schema": 1,
                        "probe_pid": os.getpid(),
                        "guide_code": self.probe.definition["guide_code"],
                        "release_sent": False,
                    },
                )
            time.sleep(0.01)
        self.probe.result["parent_input_checkpoint"] = {
            "status": "passed",
            "original_emulator_live": live(self.probe.emulator_descriptor()),
            "pid": pinned.pid,
            "start": pinned.start,
        }

    def retain_resolution_contract(self, deadline: float) -> None:
        """Retain required MrBoom mode evidence within its normal render budget."""
        self.probe.result["resolution_contract"] = collect_resolution_contract(
            selection=self.probe.stock.selection,
            directory=self.probe.directory,
            deadline=deadline,
        )

    def capture_legacy_xenia_failure(self) -> None:
        """Diagnose the original failed43 window before ordinary forced teardown."""
        path = self.probe.directory / "emulator-failure.png"
        launcher = (
            (self.probe.launcher.pid, self.probe.launcher_start)
            if self.probe.launcher is not None and self.probe.launcher_start is not None
            else None
        )
        diagnostic: dict[str, object] = {
            "status": "invalid",
            "stage": "owner-before",
            "captures": {},
        }
        self.probe.result["failure_capture_pair"] = diagnostic
        attempted = False
        try:
            pinned = self.probe.pinned_emulator()
            require(
                self.probe.original_x11_window is not None
                and live(self.probe.emulator_descriptor()),
                "Original Xenia failure-capture identity unavailable",
            )
            window = self.probe.display.legacy_xenia_window()
            require(
                window is not None
                and window["window"] == self.probe.original_x11_window,
                "Original Xenia failure-capture window unavailable",
            )
            if self.probe.original_x11_window is None:
                msg = "Original Xenia failure-capture identity unavailable"
                raise ProbeError(msg)
            attempted = True
            diagnostic = capture_checkpoint(
                path=path,
                selected=(pinned.pid, pinned.start, self.probe.original_x11_window),
                launcher=launcher,
            )
            self.probe.result["failure_capture_pair"] = diagnostic
            diagnostic["owner_stage"] = "after"
            after = self.probe.display.legacy_xenia_window()
            valid = (
                live(self.probe.emulator_descriptor())
                and after is not None
                and after["window"] == self.probe.original_x11_window
            )
            diagnostic["owner_after"] = {"live_window": valid, "window": after}
            if not valid:
                diagnostic["status"] = (
                    "partial" if diagnostic.get("captures") else "invalid"
                )
            elif diagnostic.get("status") == "complete":
                diagnostic["stage"] = "complete"
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            diagnostic["status"] = (
                "partial" if diagnostic.get("captures") else "invalid"
            )
            diagnostic["error"] = {
                "class": type(error).__name__,
                "errno": getattr(error, "errno", None),
            }
        if not attempted:
            diagnostic["root_unjoined"] = True
            try:
                if launcher is None:
                    diagnostic["bootstrap"] = {"status": "unknown", "reason": "no-pin"}
                    diagnostic["captures"] = {"root": self.capture_image(path)}
                else:
                    root_capture = capture_checkpoint(path=path, launcher=launcher)
                    diagnostic["captures"] = root_capture.get("captures", {})
                    diagnostic["bootstrap"] = root_capture.get(
                        "bootstrap", {"status": "unknown", "reason": "no-receipt"}
                    )
                    if "error" in root_capture:
                        diagnostic["root_error"] = root_capture["error"]
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                diagnostic["root_error"] = {
                    "class": type(error).__name__,
                    "errno": getattr(error, "errno", None),
                }
        diagnostic.setdefault(
            "bootstrap", {"status": "unknown", "reason": "no-receipt"}
        )
        captures = record(diagnostic.get("captures", {}))
        self.probe.result["failure_capture"] = captures.get(
            "root", {"status": "unavailable", "checkpoint": "emulator-failure"}
        )
        try:
            publish_json(
                self.probe.directory / "xenia-failure-captures.json", diagnostic
            )
        except OSError as error:
            diagnostic["publication_error"] = {"errno": error.errno}
