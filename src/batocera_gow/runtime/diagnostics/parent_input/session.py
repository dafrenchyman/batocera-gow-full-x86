# pyright: reportImportCycles=false
# startup imports StockSession only at invocation, after runtime startup.
"""Observe the exact production-owned stock session and its final withdrawal."""

import errno
import json
import os
import select
import struct
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, override

from batocera_gow.runtime.diagnostics.input.inspection.reader import (
    stock_game_stop_receipt,
)
from batocera_gow.runtime.session.labwc import NativeSession
from batocera_gow.runtime.session.process import ProcessFactory

from .records import ROOT, record

if TYPE_CHECKING:
    from batocera_gow.runtime.input.shortcut.service import StockShortcutService


EVENT = struct.Struct("llHHi")

MAX_INPUT_EVENTS = 256


class StockSession(NativeSession):
    """Observe only the exact session-owned final and inject its pointer control."""

    def __init__(
        self,
        process: ProcessFactory,
        now: Callable[[], float],
        sleep: Callable[[float], None],
        *,
        disconnect: bool = False,
    ) -> None:
        """Initialize independent observation state before any native allocation."""
        super().__init__(process, now, sleep)
        self.final_reader: int | None = None
        self.final_events: list[list[int]] = []
        self.final_summary: dict[str, object] | None = None
        self.motion_sent = False
        self.source_reader: int | None = None
        self.source_summary: dict[str, object] | None = None
        self.source_removed = False
        self.held_guide_observed = False
        self.source_events: list[list[int]] = []
        self.source_held: set[int] = set()
        self.guide_code: int | None = None
        self.disconnect = disconnect

    @override
    def check(self, children: Sequence[subprocess.Popen[bytes]]) -> None:
        """Revalidate the already pinned frontend and input observation."""
        super().check(children)
        service = self._shortcut
        if service is None or service.final.node is None:
            return
        if self.final_reader is None:
            self.final_reader = service.final.node.open()
            self.final_summary = service.final.summary()
        if (ROOT / "final-motion").exists() and not self.motion_sent:
            self.send_final_motion(service)
        while select.select([self.final_reader], [], [], 0)[0]:
            data = os.read(self.final_reader, EVENT.size * 64)
            if not data or len(data) % EVENT.size:
                message = "Invalid owned final observation"
                raise RuntimeError(message)
            self.final_events.extend(
                [kind, code, value]
                for _seconds, _microseconds, kind, code, value in EVENT.iter_unpack(
                    data
                )
                if kind in (1, 2)
            )
        if len(self.final_events) > MAX_INPUT_EVENTS:
            message = "Owned final input observation bound exceeded"
            raise RuntimeError(message)
        record(
            ROOT / "final-observation.json",
            {
                "schema": 1,
                "source": self.final_summary,
                "events": self.final_events,
                "motion_sent": self.motion_sent,
            },
        )
        if self.disconnect:
            self.observe_source(service)

    @override
    def close(self, grace: float = 3) -> None:
        """Collect the original root callback before NativeSession removes its root."""
        try:
            try:
                receipt = stock_game_stop_receipt()
            except FileNotFoundError:
                pass
            else:
                record(ROOT / "stock-evidence/stock-game-stop-receipt.json", receipt)
        finally:
            super().close(grace)

    def send_final_motion(self, service: "StockShortcutService") -> None:
        """Write the explicit evdev comparison only through its exact owned creator."""
        creator = service.final.creator
        if creator is None:
            message = "Owned final creator is missing"
            raise RuntimeError(message)
        for kind, code, value in ((2, 0, 7), (2, 1, -4), (0, 0, 0)):
            payload = EVENT.pack(0, 0, kind, code, value)
            if os.write(creator, payload) != len(payload):
                message = "Partial owned final input write"
                raise RuntimeError(message)
        self.motion_sent = True

    def observe_source(self, service: "StockShortcutService") -> None:
        """Independently retain actual Guide hold and original source withdrawal."""
        if self.source_removed:
            return
        pad = service.controls.pad
        if self.source_reader is None:
            if pad is None or pad.source is None or pad.source.node is None:
                return
            self.source_reader = pad.source.node.open()
            self.source_summary = pad.source.summary()
            guide = pad.definition["guide_code"]
            if not isinstance(guide, int):
                raise AssertionError
            self.guide_code = guide
        removed = self.read_source_events(self.source_reader)
        self.held_guide_observed |= self.guide_code in self.source_held
        if len(self.source_events) > MAX_INPUT_EVENTS:
            message = "Owned gamepad observation bound exceeded"
            raise RuntimeError(message)
        record(
            ROOT / "source-observation.json",
            {
                "schema": 1,
                "source": self.source_summary,
                "held_guide": self.guide_code in self.source_held,
                "events": self.source_events,
            },
        )
        if removed:
            os.close(self.source_reader)
            self.source_reader = None
            self.source_removed = True
            if self.source_summary is None:
                raise AssertionError
            node_absent = not Path(str(self.source_summary["node"])).exists()
            sysfs_absent = not Path(
                "/sys/devices/virtual/input",
                str(self.source_summary["sysname"]),
            ).exists()
            record(
                ROOT / "source-withdrawal.json",
                {
                    "schema": 1,
                    "status": "passed"
                    if self.held_guide_observed and node_absent and sysfs_absent
                    else "failed",
                    "source": self.source_summary,
                    "held_guide": self.held_guide_observed,
                    "reader_enodev": True,
                    "node_absent": node_absent,
                    "sysfs_absent": sysfs_absent,
                    "mechanism": (
                        "installed probe peer loss; production automatic source "
                        "neutralization and withdrawal"
                    ),
                    "events": self.source_events,
                },
            )

    def read_source_events(self, reader: int) -> bool:
        """Retain actual source edges until drained or the kernel reports ENODEV."""
        while select.select([reader], [], [], 0)[0]:
            try:
                data = os.read(reader, EVENT.size * 64)
            except OSError as error:
                if error.errno != errno.ENODEV:
                    raise
                return True
            if not data or len(data) % EVENT.size:
                message = "Invalid owned source observation"
                raise RuntimeError(message)
            for _seconds, _microseconds, kind, code, value in EVENT.iter_unpack(data):
                if kind != 1:
                    continue
                self.source_events.append([kind, code, value])
                if value == 1:
                    self.source_held.add(code)
                elif value == 0:
                    self.source_held.discard(code)
        return False

    def retain_withdrawal(self) -> None:
        """Inspect the original owned node after normal full-session teardown."""
        if self.source_reader is not None:
            os.close(self.source_reader)
            self.source_reader = None
        source = self.final_summary
        if source is None:
            return
        reader_removed = False
        if self.final_reader is not None:
            try:
                os.read(self.final_reader, EVENT.size * 64)
            except OSError as error:
                if error.errno != errno.ENODEV:
                    raise
                reader_removed = True
            finally:
                os.close(self.final_reader)
                self.final_reader = None
        node = Path(str(source["node"]))
        sysfs = Path("/sys/devices/virtual/input", str(source["sysname"]))
        node_absent = not node.exists()
        sysfs_absent = not sysfs.exists()
        terminal = ROOT / "parent-terminal-request.json"
        record(
            ROOT / "final-withdrawal.json",
            {
                "schema": 1,
                "status": "passed"
                if reader_removed and node_absent and sysfs_absent
                else "failed",
                "source": source,
                "reader_enodev": reader_removed,
                "node_absent": node_absent,
                "sysfs_absent": sysfs_absent,
                "scope": (
                    "terminal parent display teardown after successful stock lifecycle"
                )
                if terminal.exists()
                else (
                    "owned full-session teardown; "
                    "stock lifecycle reported independently"
                ),
                "held_parent": json.loads(terminal.read_text(encoding="utf-8"))
                if terminal.exists()
                else None,
            },
        )
