"""Lookup probe fixtures."""

import json
import subprocess
import sys
from collections.abc import (
    Mapping,
    Sequence,
)
from functools import (
    partial,
)
from pathlib import (
    Path,
)
from typing import (
    override,
)

import pytest

from batocera_gow.common.records import (
    record,
)
from batocera_gow.runtime.diagnostics.emulators.entrypoint import execute_probe
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import ExitBudgets
from batocera_gow.runtime.emulators.media.catalog import (
    MRBOOM_CONTENT,
)
from batocera_gow.runtime.emulators.media.selection import (
    select_stock_mrboom,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)
from batocera_gow.runtime.stock_contract import (
    StockContract,
)

from .global_patches import patch_original_global
from .resources import HELPERS
from .selection_probe_fixtures import SelectionOnlyProbe


class LauncherOnlyProbe(SelectionOnlyProbe):
    """Use the real media and launch path without a native display or device."""

    @override
    def permission(self) -> None:
        """A local fixture owns its child and cannot generate native input."""

    @override
    def run(self) -> None:
        """Execute the actual launch operation with one local stock-shaped child."""
        assert self.media.select()
        fixture = HELPERS / "runtime_evidence_child.py"
        self.integrity.stock_paths = [fixture]
        self.integrity.stock_baseline = {str(fixture): fixture.read_bytes()}
        self.integrity.stock_evidence = {"unchanged": False}
        self.integrity.result["stock_integrity"] = self.integrity.stock_evidence
        self.launcher_runtime.launch(())


def run_lookup_child(
    *,
    directory: Path,
    selection: ImageSelection,
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
    case: str = "nes-fceumm",
) -> dict[str, object]:
    """Collect real process evidence while replacing only native prerequisites."""
    directory.mkdir(mode=0o700)
    roms = directory / "roms"
    relative = "nes/case.nes" if case == "nes-fceumm" else "mrboom/MrBoom.libretro"
    media = roms / relative
    media.parent.mkdir(parents=True)
    media.write_bytes(b"synthetic local fixture")
    if case == "mrboom-mrboom":
        stock_root = directory / "stock"
        stock_media = stock_root / MRBOOM_CONTENT.lstrip("/")
        stock_media.parent.mkdir(parents=True)
        stock_media.write_bytes(media.read_bytes())
        patch_original_global(
            monkeypatch=monkeypatch,
            name="select_stock_mrboom",
            value=partial(select_stock_mrboom, stock_root=stock_root),
        )
    spawn = subprocess.Popen

    def launcher(
        arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None,
    ) -> subprocess.Popen[bytes]:
        return spawn(
            [
                sys.executable,
                str(HELPERS / "runtime_evidence_child.py"),
                "lookup-refusal",
                selection.release,
                mode,
                "/userdata/roms/" + relative,
                *arguments,
            ],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )

    with monkeypatch.context() as sandbox:
        sandbox.setattr(subprocess, "Popen", launcher)
        if mode == "cleanup":
            patch_original_global(
                monkeypatch=sandbox,
                name="ExitBudgets",
                value=partial(ExitBudgets, startup=1),
            )
        probe = LauncherOnlyProbe(
            directory=directory,
            control="launcher-error",
            roms_view=roms,
            reproduction=directory / "absent-request.json",
            catalog_path=Path("tests/assets/media")
            / StockContract(selection).catalog_asset,
            case=case,
            image_selection=selection,
        )
        assert execute_probe(probe) == 1
    return record(json.loads((directory / "emulator-probe.json").read_bytes()))
