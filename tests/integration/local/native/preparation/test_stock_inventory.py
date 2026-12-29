"""Test stock inventory."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.inventory import load_integrity
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.native.preparation.integrity_fixtures import (
    retain_mismatched_preservation,
    stage_integrity_runtime,
)
from tests.integration.local.native.validation.session_inputs import fixture_inventory


@pytest.mark.parametrize("release", ["43.1", "44"])
@pytest.mark.parametrize(
    ("selector", "core", "info"),
    [
        ("nes/fceumm", "fceumm", "fceumm"),
        ("snes/snes9x", "snes9x", "snes9x"),
        ("megadrive/genesisplusgx", "genesisplusgx", "genesis_plus_gx"),
        ("atari2600/stella", "stella", "stella"),
    ],
)
def test_stock_inventory_selection_uses_installed_python_inventory(
    tmp_path: Path, selector: str, core: str, info: str, release: str
) -> None:
    """Use exact selected ABI, catalog, launcher and regular core metadata."""
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    contract = StockContract(selection)
    names = (
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        contract.package_root + "/evmapy/controller.py",
        contract.launcher,
        contract.launcher_source,
        "/usr/bin/udevadm",
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        *contract.input_sources,
        *emulator_case(
            {
                "nes/fceumm": "nes-fceumm",
                "snes/snes9x": "snes-snes9x",
                "megadrive/genesisplusgx": "megadrive-genesisplusgx",
                "atari2600/stella": "atari2600-stella",
            }[selector]
        ).inventory_paths(selection),
    )
    canonical_info = "/usr/share/libretro/info/genesis_plus_gx_libretro.info"
    alias_info = "/usr/share/libretro/info/genesisplusgx_libretro.info"
    entries: dict[str, object] = fixture_inventory(*names)
    entries[canonical_info] = {
        **record(fixture_inventory(canonical_info)[canonical_info]),
        "size": 1024,
    }
    entries[alias_info] = {"type": 40960, "target": "genesis_plus_gx_libretro.info"}
    catalog_name = "/usr/share/emulationstation/es_systems.cfg"
    stock, build, runtime = (
        tmp_path / "stock.json",
        tmp_path / "build.json",
        tmp_path / "runtime",
    )
    source, wrapper, catalog = stage_integrity_runtime(runtime)
    (runtime / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    build_record: dict[str, object] = {
        "schema": 2,
        "status": "success",
        "inventory_verified": True,
        **selection.record(),
        "image_id": "sha256:" + "a" * 64,
        "adapter_revision": "worktree",
        "build_id": "c" * 32,
        "input_sha256": "d" * 64,
    }

    def retain_inventory(values: dict[str, object]) -> None:
        stock.write_text(json.dumps({"schema": 2, "entries": values}), encoding="utf-8")
        build_record["preservation"] = {
            "schema": 2,
            "image": "sha256:" + "a" * 64,
            "build_id": "c" * 32,
        }
        build.write_text(json.dumps(build_record), encoding="utf-8")

    retain_inventory(entries)
    image, revision, input_sha256, inventory = load_integrity(build, stock, (selector,))
    assert (image, revision, input_sha256) == (
        "sha256:" + "a" * 64,
        "worktree",
        "d" * 64,
    )
    assert inventory[catalog_name] == entries[catalog_name]
    assert inventory[contract.launcher_source] == entries[contract.launcher_source]
    assert all(inventory[name] == entries[name] for name in names)
    if selector == "megadrive/genesisplusgx":
        assert inventory[canonical_info] == entries[canonical_info]
    else:
        assert canonical_info not in inventory
    assert alias_info not in inventory
    for asset in (wrapper, catalog):
        asset.write_bytes(asset.read_bytes() + b"\n")
        assert load_integrity(build, stock, (selector,))[3] == inventory
    for missing in (
        "/usr/lib/libretro/" + core + "_libretro.so",
        "/usr/share/libretro/info/" + info + "_libretro.info",
        contract.launcher_source,
        contract.package_root + "/evmapy/controller.py",
    ):
        incomplete = dict(entries)
        del incomplete[missing]
        retain_inventory(incomplete)
        with pytest.raises(NativeError, match="inventory is incomplete"):
            load_integrity(build, stock, (selector,))
    retain_inventory(entries)
    stock.write_text(stock.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert load_integrity(build, stock, (selector,))[3] == inventory
    retain_inventory(entries)
    other = (
        ImageSelection("44", "v3", "stock-labwc")
        if release == "43.1"
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    (runtime / "image-selection.json").write_text(
        json.dumps(other.record()), encoding="utf-8"
    )
    retain_mismatched_preservation(build, build_record)
    with pytest.raises(NativeError, match="preservation evidence differs"):
        load_integrity(build, stock, (selector,))
    retain_inventory(entries)
    (runtime / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    (runtime / "batocera_gow/runtime/emulators/media/catalog.py").write_bytes(
        source + b"\n"
    )
    assert load_integrity(build, stock, (selector,))[3] == inventory
