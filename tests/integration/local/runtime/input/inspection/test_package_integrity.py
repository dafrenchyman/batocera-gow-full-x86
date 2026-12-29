"""Test package integrity."""

import dataclasses
import json
import os
import stat
from pathlib import Path
from typing import override

import pytest

from batocera_gow.builder.inventory.snapshot import Inventory
from batocera_gow.common.records import record
from batocera_gow.host.native.inventory import load_integrity
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.selection import LEGACY_SELECTION
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)


@pytest.mark.parametrize("damage", ["writable", "acl"])
def test_runtime_files_retains_additive_package_permission_refusals(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """Root metadata modeling must not hide unsafe package permissions or ACLs."""
    target = runtime_files.root / "opt/gow-full-x86/runtime.py"
    if damage == "writable":
        target.chmod(0o666)
    else:
        original_listxattr = os.listxattr

        def observed_listxattr(
            path: int | str | bytes | os.PathLike[str] | os.PathLike[bytes],
            *,
            follow_symlinks: bool = True,
        ) -> list[str]:
            if path == target:
                return ["system.posix_acl_access"]
            return original_listxattr(path, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(os, "listxattr", observed_listxattr)
    with pytest.raises(DiagnosticError, match="Additive package"):
        runtime_files.inspect()


@pytest.mark.parametrize("change", ["none", "regular-size", "symlink-target"])
def test_stock_inventory_metadata_reaches_actual_inspector_and_coordinator(
    runtime_files: RuntimeFiles, tmp_path: Path, change: str
) -> None:
    """Full stock entries admit real lstat observations, including symlink metadata."""
    contract = StockContract(LEGACY_SELECTION)
    names = {
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        contract.launcher,
        contract.launcher_source,
        "/usr/bin/udevadm",
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        contract.package_root + "/evmapy/controller.py",
        *contract.input_sources,
    }
    for name in names:
        path = runtime_files.root / name.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"stock-like installed file\n")
    binary = runtime_files.root / "usr/bin/hotkeygen"
    binary.unlink()
    (binary.parent / "hotkeygen-real").write_bytes(b"longer regular target bytes\n")
    binary.symlink_to("hotkeygen-real")
    snapshot = Inventory(runtime_files.root).capture()
    # RuntimeFiles models container-root ownership while retaining real file types,
    # sizes, link targets, modes, timestamps and extended-attribute observations.
    entries = {name: {**entry, "uid": 0} for name, entry in snapshot["entries"].items()}
    assert "mtime_ns" in entries["/usr/bin/evmapy"]
    assert "xattrs" in entries["/usr/bin/evmapy"]
    stock = tmp_path / "stock-inspection.json"
    stock.write_text(json.dumps({**snapshot, "entries": entries}), encoding="utf-8")
    build = tmp_path / "build-inspection.json"
    build.write_text(
        json.dumps(
            {
                "schema": 2,
                "status": "success",
                "inventory_verified": True,
                **LEGACY_SELECTION.record(),
                "image_id": "sha256:" + "a" * 64,
                "adapter_revision": "worktree",
                "build_id": "e" * 32,
                "input_sha256": "c" * 64,
                "preservation": {
                    "schema": 2,
                    "image": "sha256:" + "a" * 64,
                    "build_id": "e" * 32,
                },
            }
        ),
        encoding="utf-8",
    )
    inventory = load_integrity(build, stock, ("frontend/full",))[3]
    link = record(inventory["/usr/bin/hotkeygen"])
    assert link["type"] == stat.S_IFLNK
    assert link["size"] == 0
    assert link["link"] == "hotkeygen-real"
    assert "mtime_ns" not in record(inventory["/usr/bin/evmapy"])
    assert "xattrs" not in record(inventory["/usr/bin/evmapy"])
    runtime_files.inventory = inventory
    if change == "regular-size":
        (runtime_files.root / "usr/bin/evmapy").write_bytes(b"changed stock size")
    elif change == "symlink-target":
        (binary.parent / "hotkeygen-other").write_bytes(
            b"longer regular target bytes\n"
        )
        binary.unlink()
        binary.symlink_to("hotkeygen-other")

    class InspectedWorld(World):
        """Keep modeled lifecycle effects but use the real installed inspector."""

        @override
        def _prerequisites(self, action: str) -> dict[str, object]:
            if action == "integrity":
                return runtime_files.inspect()
            return super()._prerequisites(action)

    coordinator, report = execute(
        tmp_path,
        InspectedWorld(FakeClock()),
        native_config=dataclasses.replace(
            config(("frontend/full",)), inventory=inventory
        ),
    )
    assert report["status"] == (
        "visual review pending" if change == "none" else "failed"
    )
    assert all(case.cleanup["status"] == "passed" for case in coordinator.cases)
    if change != "none":
        assert (
            "Incomplete packaged integrity/input observations"
            in coordinator.cases[0].errors
        )


def test_stock_libudev_inspection_allows_only_exact_inventory_path(
    runtime_files: RuntimeFiles,
) -> None:
    """Observe installed metadata without opening arbitrary /lib inspection paths."""
    library = runtime_files.root / "lib/libudev.so.1.6.3"
    library.parent.mkdir()
    library.write_bytes(b"synthetic stock libudev bytes")
    runtime_files.inventory["/lib/libudev.so.1.6.3"] = {}
    observed = record(runtime_files.inspect()["inventory"])
    assert record(observed["/lib/libudev.so.1.6.3"])["size"] == library.stat().st_size
    library.write_bytes(b"changed")
    changed = record(runtime_files.inspect()["inventory"])
    assert record(changed["/lib/libudev.so.1.6.3"])["size"] == len(b"changed")
    del runtime_files.inventory["/lib/libudev.so.1.6.3"]
    runtime_files.inventory["/lib/private.so"] = {}
    with pytest.raises(DiagnosticError, match="Invalid inventory inspection path"):
        runtime_files.inspect()
