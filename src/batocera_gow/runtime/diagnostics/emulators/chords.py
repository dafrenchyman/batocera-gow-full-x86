"""Owned emulator chords operations."""

import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import LAUNCH_ROMS
from batocera_gow.runtime.diagnostics.emulators.lifecycle.mrboom import MrBoomCompletion
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.xenia import install as xenia_install
from batocera_gow.runtime.input.process_pins import live, process_stat
from batocera_gow.runtime.input.shortcut.client import request as native_request

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Chords:
    """Borrow the probe lifetime for chords operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def stock_chord(self, action: str) -> dict[str, object]:
        """Require observed ordinary Guide edges at the unchanged final keyboard."""
        if self.probe.stock.legacy:
            return self.probe.legacy_chords.legacy_stock_chord(action)
        receipt = native_request({"command": "stock-chord", "action": action})
        keys = receipt.get("expected_keys")
        require(
            isinstance(keys, list)
            and bool(keys)
            and all(type(key) is int for key in keys),
            "Stock chord final key declaration missing",
        )
        if not isinstance(keys, list):
            message = "Stock chord key record malformed"
            raise ProbeError(message)
        expected = [[1, key, value] for value in (1, 0) for key in keys]
        require(
            receipt.get("status") == "passed"
            and receipt.get("action") == action
            and receipt.get("shortcut_api_used") is False
            and receipt.get("neutral") is True
            and receipt.get("events") == expected
            and receipt.get("route")
            == "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
            "Ordinary controller chord lacks exact-once press/release/neutral proof",
        )
        return receipt

    def menu(self) -> bool:
        """Toggle real QuickMenu only through the ordinary Guide+B source route."""
        self.probe.permission()
        require(
            self.probe.case.system == "mrboom",
            "Stock menu interaction requires the selected MrBoom case",
        )
        receipt = self.stock_chord("menu")
        menus = self.probe.result.setdefault("menu_chords", [])
        require(isinstance(menus, list), "Menu evidence record malformed")
        if isinstance(menus, list):
            menus.append(receipt)
        return True

    def require_original_emulator(self) -> None:
        """Refuse replacement processes before original-window disappearance proof."""
        for path in Path("/proc").iterdir():
            if not path.name.isdecimal():
                continue
            try:
                executable = (path / "exe").resolve(strict=True)
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
            if self.probe.case.backend == "xenia-canary":
                try:
                    command = (
                        os.fsdecode((path / "cmdline").read_bytes())
                        .rstrip("\0")
                        .split("\0")
                    )
                except (FileNotFoundError, PermissionError, ProcessLookupError):
                    continue
                if not xenia_install.selected_canary_command(
                    command,
                    str(LAUNCH_ROMS / self.probe.selection.entry),
                    selection=self.probe.stock.selection,
                ):
                    continue
            elif executable != Path(self.probe.case.executable):
                continue
            pinned = self.probe.pinned_emulator()
            require(
                int(path.name) == pinned.pid,
                "A replacement emulator prevents original-window disappearance proof",
            )
            try:
                start = process_stat(int(path.name))[1]
            except (FileNotFoundError, ProcessLookupError):
                # The original can exit after its executable was resolved.
                continue
            require(
                start == pinned.start,
                "A replacement emulator prevents original-window disappearance proof",
            )

    def completion(self) -> MrBoomCompletion:
        """Observe disappearance and live default reset without manufacturing either."""
        self.probe.permission()
        state = (
            {}
            if self.probe.stock.legacy
            else native_request({"command": "stock-state"})
        )
        self.probe.native_state = state
        protocol = self.probe.result.get("display_protocol")
        if protocol == "wayland":
            absent = not self.probe.display.native_windows(active=False)
        elif (
            protocol == "x11"
            and self.probe.desktop is not None
            and self.probe.original_x11_window is not None
        ):
            absent = (
                self.probe.desktop.cardinal(
                    self.probe.original_x11_window, "_NET_WM_PID"
                )
                is None
            )
        else:
            message = "Original emulator window identity missing at stock exit"
            raise ProbeError(message)
        self.require_original_emulator()
        if self.probe.stock.legacy:
            if (
                absent
                and not live(self.probe.emulator_descriptor())
                and self.probe.active_launcher().poll() == 0
                and self.probe.legacy_reset_receipt is None
            ):
                self.probe.legacy_reset_receipt = (
                    self.probe.legacy_default.legacy_live_default_check()
                )
                self.probe.result["legacy_stock_completion"] = (
                    self.probe.legacy_reset_receipt
                )
            return MrBoomCompletion(
                window_absent=absent,
                default_context_reset=self.probe.legacy_reset_receipt is not None,
                hook_receipt=None,
            )
        receipt = state.get("receipt")
        if isinstance(receipt, dict) and receipt.get("event") == "gameStop":
            emulator = record(receipt.get("emulator"))
            launcher = record(receipt.get("launcher"))
            pinned = self.probe.pinned_emulator()
            require(
                emulator.get("pid") == pinned.pid
                and emulator.get("start") == pinned.start
                and launcher.get("pid") == self.probe.active_launcher().pid
                and launcher.get("start") == self.probe.launcher_start
                and receipt.get("arguments")
                == [
                    "gameStop",
                    self.probe.case.system,
                    self.probe.case.backend,
                    self.probe.case.core,
                    str(LAUNCH_ROMS / self.probe.selection.entry),
                ],
                "Independent stock receipt does not belong to this exact launch",
            )
        return MrBoomCompletion(
            window_absent=absent,
            default_context_reset=state.get("default_context_reset") is True,
            hook_receipt=record(receipt) if receipt is not None else None,
        )

    def guide_start(self) -> bool:
        """Return true only after native Guide+Start press and release complete."""
        self.probe.permission()
        if self.probe.stock.legacy and isinstance(
            self.probe.launcher, SourceLogLauncher
        ):
            self.probe.legacy_chords.observe_legacy_mapper_before_chord(
                self.probe.launcher
            )
        self.probe.publication.retain_boundary("before-chord")
        self.probe.permission()
        require(
            live(self.probe.emulator_descriptor()),
            "Emulator died at native chord boundary",
        )
        if self.probe.control == "withhold-chord":
            self.probe.result["intentional_fault"] = {
                "control": self.probe.control,
                "boundary": "native-chord",
                "applied": True,
                "pressed": False,
                "released": False,
            }
            return False
        # The early-exit control tests the stock exit chord during startup,
        # not Canary's later guest-input observation and screenshot sequence.
        if (
            self.probe.case.backend == "xenia-canary"
            and self.probe.control != "early-native-exit"
        ):
            self.probe.xenia_input.xenia_guest_input()
        if (
            self.probe.case.system == "mrboom"
            or self.probe.case.backend == "xenia-canary"
            or (
                not self.probe.stock.legacy and self.probe.case.backend == "duckstation"
            )
        ):
            receipt = self.stock_chord("exit")
            self.probe.result["chord"] = {
                "route": receipt["route"],
                "pressed": True,
                "released": True,
                "ordinary_forwarding": receipt,
            }
            self.probe.publication.retain_boundary("chord-released")
            return True
        codes = [
            self.probe.definition["guide_code"],
            self.probe.definition["start_code"],
        ]
        self.probe.result["chord"] = {
            "route": (
                "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
                if self.probe.stock.legacy
                else "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final"
            ),
            "pressed": False,
            "released": False,
        }
        if self.probe.stock.legacy and isinstance(
            self.probe.launcher, SourceLogLauncher
        ):
            record(self.probe.result["chord"])["started_ns"] = time.monotonic_ns()
        for code in codes:
            self.probe.active_pad().write(self.probe.evdev.ecodes.EV_KEY, code, 1)
        self.probe.active_pad().syn()
        record(self.probe.result["chord"])["pressed"] = True
        end = time.monotonic() + 0.25
        try:
            self.probe.publication.retain_boundary("chord-pressed")
            while time.monotonic() < end:
                self.probe.permission()
                time.sleep(0.025)
        finally:
            self.release_input()
        record(self.probe.result["chord"])["released"] = True
        self.probe.publication.retain_boundary("chord-released")
        return True

    def release_input(self) -> None:
        """Release owned controls even when permission is revoked."""
        if self.probe.pad is not None:
            for code in self.probe.definition["buttons"]:
                self.probe.active_pad().write(self.probe.evdev.ecodes.EV_KEY, code, 0)
            for code in self.probe.definition["axes"] + self.probe.definition["hat"]:
                self.probe.active_pad().write(self.probe.evdev.ecodes.EV_ABS, code, 0)
            self.probe.active_pad().syn()

    def stock_completion_receipt(self) -> dict[str, object]:
        """Select synchronous43 return or independently dispatched44 completion."""
        completed = self.completion()
        receipt = completed.hook_receipt
        require(
            completed.window_absent
            and completed.default_context_reset
            and (
                receipt is None
                if self.probe.stock.legacy
                else receipt is not None and receipt.get("status") == "passed"
            ),
            "Original window, default reset or selected stock completion incomplete",
        )
        return {
            "window_absent": completed.window_absent,
            "default_context_reset": completed.default_context_reset,
            "hook_receipt": receipt,
            "autonomous_launcher_exit": self.probe.stock.legacy,
        }
