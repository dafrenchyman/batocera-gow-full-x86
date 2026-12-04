"""Exercise emulator command admission through real proc-style cmdline files."""

from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError
from batocera_gow.runtime.media_catalog import emulator_case, emulator_cases
from batocera_gow.runtime.selection import ImageSelection


@pytest.mark.parametrize(
    "cmdline",
    [
        b"retroarch\0private-game.nes\0-L",
        b"retroarch\0private-game.nes\0-L\0",
        b"retroarch\0private-game.nes\0",
        b"retroarch\0-L\0/foreign/core.so\0private-game.nes\0",
        b"retroarch\0-L\0/usr/lib/libretro/fceumm_libretro.so\0-L",
    ],
)
def test_truncated_libretro_core_option_is_controlled_failure(
    tmp_path: Path, cmdline: bytes
) -> None:
    """Refuse a final core option before admitting a candidate process."""
    process_view = tmp_path / "proc"
    process_view.mkdir()
    (process_view / "cmdline").write_bytes(cmdline)
    probe = EmulatorProbe(tmp_path)

    with pytest.raises(ProbeError) as refused:
        probe.validate_emulator_command(process_view)

    assert "private-game" not in str(refused.value)
    assert probe.emulator_identity is None
    assert probe.emulator_fd is None
    assert probe.result["status"] == "failed"


def test_stock_libretro_command_is_admitted_without_pinning(tmp_path: Path) -> None:
    """Keep the normal stock core and media arguments accepted."""
    process_view = tmp_path / "proc"
    process_view.mkdir()
    (process_view / "cmdline").write_bytes(
        b"/usr/bin/retroarch\0-L\0/usr/lib/libretro/fceumm_libretro.so\0"
        b"private-game.nes\0"
    )
    probe = EmulatorProbe(tmp_path)

    probe.validate_emulator_command(process_view)

    assert probe.emulator_identity is None
    assert probe.emulator_fd is None
    assert probe.result["status"] == "failed"


@pytest.mark.parametrize(
    ("selected", "generator", "wine", "preloader"),
    [
        (
            ImageSelection("43.1", "generic", "xwayland-openbox"),
            (
                "/usr/lib/python3.12/site-packages/configgen/generators/xenia/"
                "xeniaGenerator.py"
            ),
            "/usr/wine/wine-proton/bin/wine64",
            "/usr/wine/wine-proton/bin/wine64-preloader",
        ),
        (
            ImageSelection("44", "v3", "stock-labwc"),
            "/usr/lib/python3.14/site-packages/batocera_launch/emulators/xenia.py",
            "/usr/wine/wine-proton/bin/wine",
            "/usr/wine/wine-proton/lib/wine/x86_64-unix/wine64-preloader",
        ),
    ],
)
def test_selected_canary_case_preserves_release_specific_wine_route(
    selected: ImageSelection, generator: str, wine: str, preloader: str
) -> None:
    """Both required Canary cases retain their own stock generator and Wine route."""
    case = emulator_case("xbox360-xenia-canary")
    assert (case.system, case.backend, case.core) == (
        "xbox360",
        "xenia-canary",
        "xenia-canary",
    )
    assert case in emulator_cases(selected)
    assert case.executable == "/usr/xenia-canary/xenia_canary.exe"
    inventory = case.inventory_paths(selected)
    assert generator in inventory
    assert wine in inventory
    assert preloader in inventory
    other_wine = (
        "/usr/wine/wine-proton/bin/wine"
        if selected.display_backend == "xwayland-openbox"
        else "/usr/wine/wine-proton/bin/wine64"
    )
    assert other_wine not in inventory
