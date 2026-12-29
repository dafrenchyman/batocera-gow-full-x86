"""Test replay reader."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.inspection.reader import qualified_input
from batocera_gow.runtime.emulators.media.catalog import load_catalog
from batocera_gow.runtime.emulators.media.discovery import inspect_media
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.media.records import write_selection
from batocera_gow.runtime.emulators.media.selection import select_media
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract


@pytest.mark.parametrize("image_profile", ["batocera-v43.1-generic", "batocera-v44-v3"])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "catalog",
        "media",
        "selection",
        "system",
        "profile",
        "writable-firmware",
        "image-selection",
    ],
)
# Keep the complete stock replay and each real filesystem mutation in one scenario.
def test_installed_qualified_replay_uses_selected_stock_catalog(  # noqa: PLR0915
    tmp_path: Path, damage: str, image_profile: str
) -> None:
    """Real packaged readers bind paths, stock structure and controller mapping."""
    installed = tmp_path / "opt/gow-full-x86"
    installed.mkdir(parents=True)
    packaged = profile_selection(image_profile)
    (installed / "image-selection.json").write_text(
        json.dumps(packaged.record()), encoding="utf-8"
    )
    catalog = tmp_path / "usr/share/emulationstation/es_systems.cfg"
    catalog.parent.mkdir(parents=True)
    catalog.write_bytes(
        (
            Path("tests/assets/media") / StockContract(packaged).catalog_asset
        ).read_bytes()
    )
    roms = tmp_path / "home/retro/userdata/roms"
    (roms / "nes").mkdir(parents=True)
    (tmp_path / "userdata").symlink_to(roms.parent, target_is_directory=True)
    media = roms / "nes/synthetic.nes"
    media.write_bytes(b"not executable console content")
    selection = select_media(
        inspect_media(load_catalog(catalog, selection=packaged).system("nes"), roms),
        lambda _count: 0,
    )
    replay = tmp_path / "home/retro/.native-replay"
    replay.mkdir(parents=True, mode=0o700)
    write_selection(replay / "selection.json", selection)
    template = installed / "suite-es-input.cfg"
    template.write_text("synthetic mapping {guid}", encoding="utf-8")
    definition = installed / "suite-gamepad.json"
    definition.write_text("synthetic controller definition", encoding="utf-8")
    expected: dict[str, object] = {
        "image_selection": packaged.record(),
        "backend": "libretro",
        "system": selection.system,
        "media": {"identity": selection.identity},
        "profile": {
            "guid": "a" * 32,
            "mapping": "synthetic mapping " + "a" * 32,
            "template": "/opt/gow-full-x86/suite-es-input.cfg",
            "definition": "/opt/gow-full-x86/suite-gamepad.json",
        },
    }
    if damage == "image-selection":
        expected["image_selection"] = {}
    if damage == "catalog":
        catalog.write_text("<systemList><system>", encoding="utf-8")
    elif damage == "media":
        media.write_bytes(b"changed synthetic content")
    elif damage == "selection":
        alternate = roms / "nes/alternate.nes"
        alternate.write_bytes(b"different synthetic non-ROM content")
        replacement = select_media(
            inspect_media(
                load_catalog(catalog, selection=packaged).system("nes"), roms
            ),
            lambda _count: 0,
        )
        (replay / "selection.json").unlink()
        write_selection(replay / "selection.json", replacement)
    elif damage == "system":
        expected["system"] = "snes"
    elif damage == "profile":
        template.write_text("changed mapping", encoding="utf-8")
    elif damage == "writable-firmware":
        expected["backend"] = "xemu"
        bios = tmp_path / "userdata/bios"
        bios.mkdir()
        (bios / "mcpx_1.0.bin").write_bytes(b"synthetic non-firmware")
        (bios / "Complex_4627.bin").write_bytes(b"synthetic non-firmware")
        hdd = tmp_path / "usr/share/xemu/data/xbox_hdd.qcow2"
        hdd.parent.mkdir(parents=True)
        hdd.write_bytes(b"synthetic non-firmware")
        expected["prerequisites"] = {
            "mcpx": {"identity": "/userdata/bios/mcpx_1.0.bin"},
            "bios": {"identity": "/userdata/bios/Complex_4627.bin"},
            "hdd": {"source_identity": "/usr/share/xemu/data/xbox_hdd.qcow2"},
        }
    errors = {
        "catalog": MediaError,
        "media": MediaError,
        "writable-firmware": ValueError,
    }
    if damage in errors:
        with pytest.raises(errors[damage]):
            qualified_input(expected, root=tmp_path)
    else:
        assert qualified_input(expected, root=tmp_path) is (damage == "none")
    assert not (tmp_path / "home/retro/.native-control/lease").exists()


def test_qualified_reader_process_refuses_private_malformed_request(
    tmp_path: Path,
) -> None:
    """The installed process returns only a refusal for malformed private input."""
    # Fixed installed module argv; private input travels only over stdin.
    process = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "batocera_gow.runtime.diagnostics.input.inspection.reader",
            "qualified",
        ],
        input=json.dumps({"private": str(tmp_path / "private-title")}),
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert process.returncode == 0
    assert json.loads(process.stdout) == {"matched": False}
    assert process.stderr == ""
