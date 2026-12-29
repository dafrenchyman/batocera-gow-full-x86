"""Match exact production emulator executables and selected stock routes."""

from collections.abc import Sequence
from pathlib import Path

from batocera_gow.runtime.emulators.xenia import process as xenia_process
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract

_SELECTION = profile_selection("batocera-v44-v3")


def selected_emulator(
    pid: int, argv: list[str], *, arguments: Sequence[str], uid: int
) -> bool:
    """Match the actual executable and selection for the accepted stock route."""
    if arguments[1:4] == ["xbox360", "xenia-canary", "xenia-canary"]:
        return xenia_process.selected_process(
            pid, arguments[-1], selection=_SELECTION, uid=uid
        )
    if arguments[1:4] == ["psx", "duckstation", "duckstation"]:
        return Path(f"/proc/{pid}/exe").samefile(
            "/usr/bin/duckstation-qt"
        ) and argv == [
            "/usr/bin/duckstation-qt",
            "-batch",
            "-nogui",
            "--",
            arguments[-1],
        ]
    if arguments[1:4] == ["xbox", "xemu", "xemu"]:
        # Stock44 selects the disc through its generated TOML, not argv.
        # Exact launch ancestry and this closed command exclude -version.
        return Path(f"/proc/{pid}/exe").samefile("/usr/bin/xemu") and argv == [
            "/usr/bin/xemu",
            "-config_path",
            "/userdata/system/configs/xemu/xemu.toml",
        ]
    positions = [index for index, value in enumerate(argv) if value == "-L"]
    return (
        Path(f"/proc/{pid}/exe").samefile("/usr/bin/retroarch")
        and len(positions) == 1
        and positions[0] + 1 < len(argv)
        and argv[positions[0] + 1] == "/usr/lib/libretro/mrboom_libretro.so"
        and arguments[-1] in argv
    )


def emulator_executable(arguments: Sequence[str]) -> Path:
    """Select only the executable of the already admitted stock hook route."""
    if arguments[1:4] == ["xbox360", "xenia-canary", "xenia-canary"]:
        return Path(StockContract(_SELECTION).wine_preloader)
    if arguments[1:4] == ["psx", "duckstation", "duckstation"]:
        return Path("/usr/bin/duckstation-qt")
    if arguments[1:4] == ["xbox", "xemu", "xemu"]:
        return Path("/usr/bin/xemu")
    return Path("/usr/bin/retroarch")
