"""Owned emulator media operations."""

import secrets
import stat
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.input.receiver.evidence import require
from batocera_gow.runtime.emulators.media.catalog import MRBOOM_CONTENT, load_catalog
from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.records import read_selection, write_selection
from batocera_gow.runtime.emulators.media.selection import (
    select_media,
    select_stock_mrboom,
)
from batocera_gow.runtime.emulators.media.xiso import inspect_xiso

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Media:
    """Borrow the probe lifetime for media operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def select(self) -> bool:
        """Select only after host effective-mount validation has opened the lease."""
        stock = load_catalog(
            self.probe.catalog_path, selection=self.probe.stock.selection
        )
        system = stock.system(self.probe.case.system)
        require(
            (self.probe.case.backend, self.probe.case.core) in system.backends,
            "Stock system/core declaration missing",
        )
        shipped = (
            select_stock_mrboom(self.probe.roms_view)
            if self.probe.case.system == "mrboom"
            else None
        )
        reproduction = self.probe.reproduction
        if self.probe.reproduce_required or reproduction.exists():
            self.probe.selection = read_selection(
                reproduction,
                self.probe.roms_view,
                catalog_path=self.probe.catalog_path,
                image_selection=self.probe.stock.selection,
            )
            require(
                self.probe.selection.system == self.probe.case.system,
                "Reproduction system does not match case",
            )
        elif shipped is not None:
            self.probe.selection = shipped
        else:
            eligible = inspect_media(system, self.probe.roms_view)
            if not eligible.candidates:
                self.probe.result.update(
                    status="skipped-no-media",
                    reason="Skipped: no compatible mounted media",
                    native_device_consumption={
                        "status": "untested",
                        "reason": "Skipped: no compatible mounted media",
                    },
                )
                return False
            self.probe.selection = select_media(eligible, secrets.randbelow)
        if shipped is not None:
            require(
                (
                    self.probe.selection.system,
                    self.probe.selection.entry,
                    self.probe.selection.members,
                )
                == (shipped.system, shipped.entry, shipped.members),
                "Selected MrBoom marker differs from shipped stock content",
            )
        write_selection(self.probe.directory / "selection.json", self.probe.selection)
        self.probe.result["media"] = {
            "identity": self.probe.selection.identity,
            "route": "existing-readonly-mounted-private-media",
            "catalog_id": stock.catalog_id,
            "private_record": "selection.json",
        }
        if shipped is not None:
            record(self.probe.result["media"]).update(
                origin="stock-datainit",
                stock_path=MRBOOM_CONTENT,
                entry=shipped.entry,
                route="stock-datainit-initialized-content",
            )
        return True

    def selected_disc_access(self, backend_display: dict[str, object]) -> bool:
        """Observe the selected regular disc inode through the pinned process."""
        selected = set()
        if self.probe.case.backend == "xemu":
            disc = self.probe.xemu.xemu_disc()
            backend_display["disc_format"] = {
                **inspect_xiso(disc),
                "media_identity": self.probe.selection.identity,
            }
            info = disc.stat()
            selected.add((info.st_dev, info.st_ino))
        else:
            for member in self.probe.selection.members:
                if Path(member.relative_path).suffix.lower() in (
                    ".cue",
                    ".toc",
                    ".ccd",
                    ".m3u",
                ):
                    continue
                if self.probe.case.backend == "duckstation":
                    # A replacement at the same path is not the selected inode.
                    device, inode, _, _ = member.identity
                else:
                    info = (self.probe.roms_view / member.relative_path).stat()
                    device, inode = info.st_dev, info.st_ino
                selected.add((device, inode))
        disc_open = False
        for path in Path(f"/proc/{self.probe.pinned_emulator().pid}/fd").iterdir():
            try:
                info = path.stat()
                if (
                    stat.S_ISREG(info.st_mode)
                    and (info.st_dev, info.st_ino) in selected
                ):
                    disc_open = True
            except FileNotFoundError:
                continue
        if disc_open and "media_consumption" not in self.probe.result:
            write_selection(
                self.probe.directory / "observed-selection.json", self.probe.selection
            )
            self.probe.result["media_consumption"] = {
                "identity": self.probe.selection.identity,
                "actor": {
                    "pid": self.probe.pinned_emulator().pid,
                    "start": self.probe.pinned_emulator().start,
                },
                "method": "original-actor-open-member-device-inode",
            }
        return disc_open
