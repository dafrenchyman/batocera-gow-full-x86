"""Owned emulator legacy chords operations."""

import contextlib
import importlib.util
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    LEGACY_CHORD_HOLD_SECONDS,
    LEGACY_CHORD_QUIET_SECONDS,
    LEGACY_CHORD_SECONDS,
    LEGACY_EXIT_AXIS_VALUE,
    LEGACY_EXIT_RELATIVE_EVENT,
    MAX_LEGACY_CHORD_EVENTS,
    MRBOOM_CORE_HZ,
)
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.display.session_timing import inspect_retroarch_hotkey_delay
from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.events import drain_input_events
from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat
from batocera_gow.runtime.input.processes import command_line
from batocera_gow.runtime.input.sources import node_identity

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class LegacyChords:
    """Borrow the probe lifetime for legacy chords operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def legacy_menu_modifier_seconds(self) -> float:
        """Use the original RetroArch actor's selected hotkey block policy."""
        pinned = self.probe.pinned_emulator()
        proc = Path(f"/proc/{pinned.pid}")
        require(
            self.probe.observation.observe_pinned_lifetime(pinned)
            and (proc / "exe").samefile(self.probe.case.executable),
            "Pinned MrBoom emulator changed before its menu chord",
        )
        frames = inspect_retroarch_hotkey_delay(
            argv=command_line(pinned.pid),
            cwd=(proc / "cwd").resolve(strict=True),
        )
        require(
            self.probe.observation.observe_pinned_lifetime(pinned),
            "Pinned MrBoom emulator exited before its menu chord",
        )
        # Like the maintained shortcut service, allow one tick for input phase.
        ticks = frames + 1
        available = (
            LEGACY_CHORD_SECONDS
            - LEGACY_CHORD_HOLD_SECONDS
            - LEGACY_CHORD_QUIET_SECONDS
        )
        require(
            ticks < available * MRBOOM_CORE_HZ,
            "Selected hotkey delay exceeds the original legacy chord bound",
        )
        return ticks / MRBOOM_CORE_HZ

    def legacy_press_chord(
        self, guide: int, button: int, *, modifier_seconds: float
    ) -> None:
        """Send an ordinary owned-pad chord and release it even on revocation."""
        pad = self.probe.active_pad()
        try:
            pad.write(1, guide, 1)
            if modifier_seconds:
                pad.syn()
                time.sleep(modifier_seconds)
                self.probe.permission()
            pad.write(1, button, 1)
            pad.syn()
            held_until = time.monotonic() + LEGACY_CHORD_HOLD_SECONDS
            while time.monotonic() < held_until:
                self.probe.permission()
                time.sleep(0.025)
        finally:
            self.probe.chords.release_input()

    def legacy_stock_chord(self, action: str) -> dict[str, object]:
        """Observe ordinary43 Guide edges and exact output from the pinned final."""
        require(
            self.probe.stock.legacy and action in ("menu", "exit"),
            "Unsupported legacy stock chord",
        )
        self.probe.permission()
        descriptor = self.probe.input_route.legacy_final_reader()
        identity = self.probe.final_identity
        require(
            descriptor is not None and identity is not None,
            "Legacy stock chord has no pinned final reader",
        )
        if descriptor is None or identity is None:
            message = "Legacy final reader is missing"
            raise ProbeError(message)
        context = self.probe.input_route.stock_context()
        declared = self.probe.stock.hotkey_context(self.probe.case.backend)
        configured = record(context["keys"]).get(action)
        require(
            context.get("name") == declared.get("name")
            and configured == record(declared["keys"]).get(action),
            "Legacy stock chord differs from the selected generator",
        )
        if self.probe.integrity.evdev is None:
            self.probe.integrity.evdev = importlib.import_module("evdev")
        numeric = self.probe.integrity.context_actions({action: configured})[action]
        keys = numeric if isinstance(numeric, list) else [numeric]
        require(
            keys and all(type(key) is int for key in keys),
            "Legacy stock chord is not a key action",
        )
        pending, removed = drain_input_events(descriptor)
        require(
            not pending
            and not removed
            and not read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96),
            "Legacy final is not neutral before the stock chord",
        )
        modifier_seconds = (
            self.legacy_menu_modifier_seconds() if action == "menu" else 0
        )
        button = (
            self.probe.definition["buttons"][0]
            if action == "menu"
            else self.probe.definition["start_code"]
        )
        started = time.monotonic()
        self.legacy_press_chord(
            self.probe.definition["guide_code"],
            button,
            modifier_seconds=modifier_seconds,
        )
        expected = [[1, key, value] for value in (1, 0) for key in keys]
        raw: list[list[int]] = []
        deadline = started + LEGACY_CHORD_SECONDS
        while True:
            self.probe.permission()
            batch, removed = drain_input_events(descriptor)
            raw.extend(batch)
            events = [event for event in raw if event[0] == 1]
            require(
                not removed
                and events == expected[: len(events)]
                and len(raw) <= MAX_LEGACY_CHORD_EVENTS,
                "Legacy stock chord emitted unexpected final events",
            )
            if events == expected:
                break
            require(time.monotonic() < deadline, "Legacy stock chord output timed out")
            time.sleep(0.01)
        time.sleep(LEGACY_CHORD_QUIET_SECONDS)
        batch, removed = drain_input_events(descriptor)
        raw.extend(batch)
        events = [event for event in raw if event[0] == 1]
        other = [event for event in raw if event[0] != 1]
        require(
            not removed
            and events == expected
            and not read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96)
            and all(
                action == "exit"
                and event[0] == LEGACY_EXIT_RELATIVE_EVENT
                and event[1] in (0, 1)
                and event[2] == LEGACY_EXIT_AXIS_VALUE
                for event in other
            ),
            "Legacy stock chord lacks exact-once release and neutral final state",
        )
        self.probe.input_route.pin_final(self.probe.input_route.input_status())
        require(
            self.probe.final_identity == identity, "Legacy stock chord final changed"
        )
        return {
            "status": "passed",
            "action": action,
            "route": "owned-uinput-stock-evmapy-adapter-stock-hotkeygen",
            "shortcut_api_used": False,
            "context": [
                context["name"],
                self.probe.integrity.context_actions(record(context["keys"])),
            ],
            "device": list(identity),
            "event_reader": {
                "fd": descriptor,
                "node_identity": list(node_identity(os.fstat(descriptor))),
            },
            "expected_keys": keys,
            "events": events,
            "non_key_events": other,
            "neutral": True,
            "started_monotonic": started,
            "completed_monotonic": time.monotonic(),
        }

    def observe_legacy_mapper_before_chord(self, launcher: SourceLogLauncher) -> None:
        """Identify the actual stock mapper without retaining its arguments."""
        observation: dict[str, object] = {"status": "unavailable"}
        self.probe.result["legacy_mapper_before_chord"] = observation
        try:
            sources = [
                source.get("source_pid")
                for source in self.probe.input_route.shortcut_sources()
                if source.get("name") == "evmapy" and source.get("role") == "shortcut"
            ]
            pid = sources[0] if len(sources) == 1 else None
            if type(pid) is not int or pid <= 0:
                return
            with contextlib.ExitStack() as owned:
                owner = OwnedProcess(launcher.owner.pid)
                owned.callback(owner.close)
                if owner.start != launcher.owner_start:
                    return
                mapper = OwnedProcess(pid, parent=owner)
                owned.callback(mapper.close)
                proc = Path(f"/proc/{pid}")
                script = Path("/usr/bin/evmapy").stat()
                executable = (proc / "exe").stat()
                python = Path("/usr/bin/python").stat()
                if (
                    command_line(pid) != ["/usr/bin/python", "/usr/bin/evmapy"]
                    or not os.path.samestat(
                        script, (proc / "root/usr/bin/evmapy").stat()
                    )
                    or not os.path.samestat(executable, python)
                    or not os.path.samestat(
                        (proc / "ns/pid").stat(), Path("/proc/self/ns/pid").stat()
                    )
                    or not mapper.valid()
                    or not owner.valid()
                    or process_stat(pid) != (owner.pid, mapper.start)
                ):
                    return
                observation.update(
                    status="observed",
                    pid=pid,
                    start=mapper.start,
                    executable=[executable.st_dev, executable.st_ino],
                    script=[script.st_dev, script.st_ino],
                )
        except (OSError, ValueError, ProbeError):
            # Supplemental only: unreadable or ambiguous identity is not a pass
            # and must not hold the actor or interfere with the stock chord.
            return
