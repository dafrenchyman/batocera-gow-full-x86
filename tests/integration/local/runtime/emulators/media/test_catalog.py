"""Host-only stock catalog and mount configuration behavior."""

from pathlib import Path

import pytest

from batocera_gow.host.native.reports.coverage import advertised_coverage
from batocera_gow.host.qualification.signatures import load_cases
from batocera_gow.runtime.emulators.media.catalog import (
    Catalog,
    CatalogError,
    SystemRecord,
    array,
    emulator_cases,
    load_catalog,
    object_record,
    parse_systems,
)
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.media.roots import ContentRoots, EffectiveMount
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

SAMPLE_XML = b"""<systemList>
  <system>
    <name>demo</name><fullname>Example console</fullname>
    <path>/userdata/roms/demo</path><extension>.rom  .ZIP</extension>
    <command>emulatorlauncher -system %SYSTEM% -rom %ROM%</command>
    <emulators>
      <emulator name="libretro">
        <cores><core>first</core><core>second</core></cores>
      </emulator>
      <emulator name="standalone"/>
    </emulators>
  </system>
  <system>
    <name>other</name><fullname>Another console</fullname>
    <path>/userdata/roms/other</path><extension>.rom</extension>
    <command>batocera-launch -system %SYSTEM% -rom %ROM%</command>
    <emulators>
      <emulator name="libretro"><cores><core>first</core></cores></emulator>
    </emulators>
  </system>
  <system>
    <name>imageviewer</name><fullname>Pictures</fullname>
    <path>/userdata/screenshots</path><extension>.png</extension>
    <command>imageviewer %ROM%</command>
  </system>
</systemList>"""


def test_parser_preserves_fields_backend_shapes_and_both_launcher_forms() -> None:
    """Representative XML decodes records, not authenticated stock provenance."""
    systems = parse_systems(SAMPLE_XML)
    assert systems == (
        SystemRecord(
            system="demo",
            fullname="Example console",
            directory="/userdata/roms/demo",
            extensions=(".rom", ".ZIP"),
            backends=(
                ("libretro", "first"),
                ("libretro", "second"),
                ("standalone", ""),
            ),
            command="emulatorlauncher -system %SYSTEM% -rom %ROM%",
        ),
        SystemRecord(
            system="other",
            fullname="Another console",
            directory="/userdata/roms/other",
            extensions=(".rom",),
            backends=(("libretro", "first"),),
            command="batocera-launch -system %SYSTEM% -rom %ROM%",
        ),
        SystemRecord(
            system="imageviewer",
            fullname="Pictures",
            directory="/userdata/screenshots",
            extensions=(".png",),
            backends=(),
            command="imageviewer %ROM%",
        ),
    )
    catalog = Catalog(systems=systems, catalog_id="representative-only", revision=None)
    # The repeated libretro/first pair is unique once but mapped in two systems.
    assert catalog.counts() == (3, 2, 3, 4)
    assert catalog.system("demo").rom_relative_directory == "demo"
    assert catalog.system("imageviewer").rom_relative_directory is None
    with pytest.raises(CatalogError, match="Unknown system"):
        catalog.system("unknown")


@pytest.mark.parametrize(
    ("original", "replacement", "message"),
    [
        (b"</systemList>", b"", "malformed"),
        (b"<name>other</name>", b"<name>demo</name>", "Duplicate system"),
        (b"<name>demo</name>", b"", "nonempty"),
        (b"<fullname>Example console</fullname>", b"<fullname/>", "nonempty"),
        (b"<path>/userdata/roms/demo</path>", b"", "nonempty"),
        (b"<extension>.rom  .ZIP</extension>", b"<extension/>", "nonempty"),
        (
            b"<command>emulatorlauncher -system %SYSTEM% -rom %ROM%</command>",
            b"",
            "nonempty",
        ),
        (b'name="standalone"', b'name=""', "nonempty"),
        (b"<core>second</core>", b"<core/>", "nonempty"),
    ],
)
def test_parser_refuses_malformed_duplicate_and_missing_fields(
    original: bytes, replacement: bytes, message: str
) -> None:
    """Bad declarations refuse at decoding, before selected-stock admission."""
    with pytest.raises(CatalogError, match=message):
        parse_systems(SAMPLE_XML.replace(original, replacement))


@pytest.mark.parametrize(
    "directory",
    [
        "/userdata/screenshots",
        "/userdata/library",
        "/userdata/roms",
        "/userdata/roms/../secret",
    ],
)
def test_non_rom_or_parent_traversal_directories_are_not_media_roots(
    directory: str,
) -> None:
    """A parsed declaration alone cannot authorize another mounted directory."""
    system = parse_systems(
        SAMPLE_XML.replace(b"/userdata/roms/demo", directory.encode())
    )[0]
    assert system.rom_relative_directory is None


@pytest.mark.parametrize(
    "selection",
    [
        ImageSelection("43.1", "generic", "xwayland-openbox"),
        ImageSelection("44", "v3", "stock-labwc"),
    ],
)
def test_real_catalog_supports_selected_cases_and_complete_host_reporting(
    selection: ImageSelection,
) -> None:
    """Actual release commands, backend formats and advertised rows stay usable."""
    contract = StockContract(selection)
    path = Path("tests/assets/media") / contract.catalog_asset
    catalog = load_catalog(path, selection=selection)
    assert catalog.catalog_id == contract.catalog_id
    assert catalog.system("nes").command.startswith(Path(contract.launcher).name + " ")
    assert ("libretro", "fceumm") in catalog.system("nes").backends
    assert ("duckstation", "duckstation") in catalog.system("psx").backends
    assert ("xemu", "xemu") in catalog.system("xbox").backends
    assert catalog.system("megadrive").rom_relative_directory == "megadrive"
    assert catalog.system("imageviewer").rom_relative_directory is None
    cases = load_cases(catalog_path=path, selection=selection)
    nes = next(case for case in cases if case.identifier == "nes-fceumm")
    assert (nes.backend, nes.core) == ("libretro", "fceumm")
    assert ".nes" in nes.formats
    report = advertised_coverage(["nes-fceumm"], ["nes-fceumm"], selection=selection)
    systems = [object_record(row) for row in array(report["systems"])]
    assert [row["system"] for row in systems] == [
        system.system for system in catalog.systems
    ]
    mappings = [object_record(row) for row in array(report["mappings"])]
    nes_mapping = next(
        row
        for row in mappings
        if (row["system"], row["backend"], row["core"]) == ("nes", "libretro", "fceumm")
    )
    assert nes_mapping["status"] == "qualified-selected"
    assert any(
        row["system"] == "imageviewer" and row["disposition"] == "non-ROM-category"
        for row in systems
    )
    other = (
        ImageSelection("44", "v3", "stock-labwc")
        if contract.legacy
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    with pytest.raises(CatalogError, match="mapping totals"):
        load_catalog(path, selection=other)


@pytest.mark.parametrize(
    "selection",
    [
        ImageSelection("43.1", "generic", "xwayland-openbox"),
        ImageSelection("44", "v3", "stock-labwc"),
    ],
)
def test_representative_xml_cannot_pass_selected_stock_admission(
    tmp_path: Path, selection: ImageSelection
) -> None:
    """The parser seam is not a small-catalog bypass for stock consumers."""
    path = tmp_path / "representative.cfg"
    path.write_bytes(SAMPLE_XML)
    with pytest.raises(CatalogError, match="mapping totals"):
        load_catalog(path, selection=selection)


@pytest.mark.parametrize(
    "selection",
    [
        ImageSelection("43.1", "generic", "xwayland-openbox"),
        ImageSelection("44", "v3", "stock-labwc"),
    ],
)
def test_selected_cases_require_all_nine_stock_variants(
    selection: ImageSelection,
) -> None:
    """Neither selected regression may omit shipped MrBoom or Wine Canary."""
    declarations = {case.identifier: case for case in emulator_cases(selection)}
    assert set(declarations) == {
        "nes-fceumm",
        "snes-snes9x",
        "megadrive-genesisplusgx",
        "atari2600-stella",
        "psx-duckstation",
        "psx-duckstation-vulkan",
        "xbox-xemu",
        "mrboom-mrboom",
        "xbox360-xenia-canary",
    }
    assert "/usr/share/batocera/datainit/roms/mrboom/MrBoom.libretro" in declarations[
        "mrboom-mrboom"
    ].inventory_paths(selection)
    wine = declarations["xbox360-xenia-canary"].inventory_paths(selection)
    if selection.display_backend == "xwayland-openbox":
        assert "/usr/wine/wine-proton/bin/wine64" in wine
        assert "/usr/wine/wine-proton/bin/wine64-preloader" in wine
    else:
        assert "/usr/wine/wine-proton/bin/wine" in wine
        assert "/usr/wine/wine-proton/lib/wine/x86_64-unix/wine64-preloader" in wine


def test_mount_configuration_does_not_require_local_host_paths_or_ssh() -> None:
    """Remote mount declarations are validated without contacting their host."""
    config = ContentRoots.from_environment(
        {
            "BATOCERA_GOW_ROMS_ROOT": "/srv/remote-library",
            "BATOCERA_GOW_BIOS_ROOT": "/srv/remote-firmware",
        }
    )
    assert config.wolf_mounts() == [
        "/srv/remote-library:/home/retro/userdata/roms:ro",
        "/srv/remote-firmware:/home/retro/userdata/bios:ro",
    ]
    observed = [
        EffectiveMount(
            "/srv/remote-library", "/home/retro/userdata/roms", writable=False
        ),
        EffectiveMount(
            "/srv/remote-firmware", "/home/retro/userdata/bios", writable=False
        ),
    ]
    config.validate_mounts(observed)
    with pytest.raises(MediaError, match="mount"):
        config.validate_mounts([*observed, observed[0]])
    with pytest.raises(MediaError, match="mount"):
        config.validate_mounts(
            [
                EffectiveMount(
                    observed[0].source, observed[0].destination, writable=True
                ),
                observed[1],
            ]
        )
    with pytest.raises(MediaError, match="mount"):
        config.validate_mounts(
            [
                EffectiveMount("/wrong", observed[0].destination, writable=False),
                observed[1],
            ]
        )
    with pytest.raises(MediaError, match="mount"):
        config.validate_mounts(observed[:1])


@pytest.mark.parametrize(
    "bad",
    [
        "relative",
        "/srv/../private",
        "/srv/library:rw",
        "${ROMS}",
        "",
        "/srv/line\nbreak",
    ],
)
def test_invalid_mount_sources_fail_without_filesystem_discovery(bad: str) -> None:
    """Unsafe mount source syntax fails before any filesystem discovery."""
    with pytest.raises(MediaError):
        ContentRoots.from_environment(
            {"BATOCERA_GOW_ROMS_ROOT": bad, "BATOCERA_GOW_BIOS_ROOT": "/bios"}
        )


def test_effective_mount_inspection_rejects_unknown_writable_and_shadowing() -> None:
    """Unknown access modes, nested shadowing and non-bind mounts are refused."""
    config = ContentRoots("/srv/roms", "/srv/bios")
    inspected = [
        EffectiveMount.from_docker(
            {
                "Type": "bind",
                "Source": "/srv/roms",
                "Destination": "/home/retro/userdata/roms",
                "RW": False,
            }
        ),
        EffectiveMount.from_docker(
            {
                "Type": "bind",
                "Source": "/srv/bios",
                "Destination": "/home/retro/userdata/bios",
                "RW": False,
            }
        ),
    ]
    config.validate_mounts(inspected)
    with pytest.raises(MediaError, match="mount"):
        EffectiveMount.from_docker(
            {
                "Source": "/srv/roms",
                "Destination": "/home/retro/userdata/roms",
                "RW": "false",
            }
        )
    with pytest.raises(MediaError, match="mount"):
        config.validate_mounts(
            [
                *inspected,
                EffectiveMount(
                    "/foreign", "/home/retro/userdata/roms/nes", writable=False
                ),
            ]
        )
    with pytest.raises(MediaError, match="mount"):
        config.validate_mounts(
            [
                EffectiveMount(
                    "/srv/roms",
                    "/home/retro/userdata/roms",
                    writable=False,
                    kind="volume",
                ),
                inspected[1],
            ]
        )
