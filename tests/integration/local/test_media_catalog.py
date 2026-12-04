"""Host-only stock catalog and mount configuration behavior."""

import json
from pathlib import Path

import pytest

from batocera_gow.runtime.media_catalog import (
    DEFAULT_CATALOG,
    CatalogError,
    array,
    emulator_cases,
    load_catalog,
    object_record,
    reconcile_inventory,
)
from batocera_gow.runtime.mounted_media import ContentRoots, EffectiveMount, MediaError
from batocera_gow.runtime.selection import ImageSelection

CATALOG_FIXTURES = Path("tests/assets/media/catalog")


def test_catalog_reconciles_all_advertised_mappings_and_actual_directories() -> None:
    """Retained research and stock declarations agree on every mapping."""
    catalog = load_catalog()
    inventory = json.loads(
        (CATALOG_FIXTURES / "packaged-system-inventory.json").read_text(
            encoding="utf-8"
        )
    )
    candidates = json.loads(
        (CATALOG_FIXTURES / "fixture-candidate-catalog.json").read_text(
            encoding="utf-8"
        )
    )
    reconcile_inventory(catalog, inventory, candidates)
    assert catalog.counts() == (253, 98, 233, 477)
    assert catalog.system("megadrive").directory == "/userdata/roms/megadrive"
    assert catalog.system("imageviewer").directory == "/userdata/screenshots"
    assert not catalog.system("imageviewer").rom_relative_directory
    with pytest.raises(CatalogError, match="Unknown system"):
        catalog.system("not-a-stock-system")


def test_v44_catalog_retains_actual_mappings_and_refuses_cross_release_bytes() -> None:
    """Selected44 catalog admits stock cases, never another release's catalog."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    path = Path("tests/assets/media/stock-es_systems-v44.cfg")
    catalog = load_catalog(path, selection=selection)
    assert catalog.counts() == (256, 104, 242, 487)
    assert catalog.revision is None
    assert catalog.system("nes").command.startswith("batocera-launch ")
    assert ("libretro", "fceumm") in catalog.system("nes").backends
    assert ("duckstation", "duckstation") in catalog.system("psx").backends
    assert ("xemu", "xemu") in catalog.system("xbox").backends
    with pytest.raises(CatalogError, match="provenance"):
        load_catalog(DEFAULT_CATALOG, selection=selection)
    with pytest.raises(CatalogError, match="provenance"):
        load_catalog(path)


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


def test_lost_mapping_and_wrong_provenance_are_rejected() -> None:
    """Removed backends and altered provenance cannot pass reconciliation."""
    catalog = load_catalog()
    inventory = object_record(
        json.loads(
            (CATALOG_FIXTURES / "packaged-system-inventory.json").read_text(
                encoding="utf-8"
            ),
        ),
    )
    candidates = object_record(
        json.loads(
            (CATALOG_FIXTURES / "fixture-candidate-catalog.json").read_text(
                encoding="utf-8"
            ),
        ),
    )
    systems = array(inventory["systems"])
    damaged = object_record(systems[0])
    damaged["emulators"] = []
    systems[0] = damaged
    inventory["systems"] = systems
    with pytest.raises(CatalogError, match="mapping"):
        reconcile_inventory(catalog, inventory, candidates)
    candidates["stock_catalog_id"] = "wrong-release:generic:stock-catalog"
    with pytest.raises(CatalogError, match="provenance"):
        reconcile_inventory(catalog, inventory, candidates)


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
