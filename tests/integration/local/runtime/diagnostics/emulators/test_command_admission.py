"""Test command admission."""

import json
import os
import subprocess
import sys
from collections.abc import (
    Iterator,
)
from pathlib import (
    Path,
)
from types import (
    SimpleNamespace,
)

import pytest

import batocera_gow.runtime.input.processes as input_processes
from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.emulators.media.catalog import (
    emulator_case,
    emulator_cases,
)
from batocera_gow.runtime.emulators.media.models import (
    MediaSelection,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .cleanup_fixtures import start_child
from .global_patches import patch_original_global


@pytest.mark.parametrize(
    ("stage", "unreadable"),
    [
        ("discovery", b""),
        ("revalidation", b""),
        ("discovery", b"unterminated"),
        ("revalidation", b"unterminated"),
    ],
    ids=[
        "empty-discovery",
        "empty-revalidation",
        "malformed-discovery",
        "malformed-revalidation",
    ],
)
def test_duckstation_live_argv_admission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    local_children: list[subprocess.Popen[bytes]],
    stage: str,
    unreadable: bytes,
) -> None:
    """Defer an empty argv pass; retry the same actor with exact stock argv."""
    probe = diagnostic_probe.EmulatorProbe(tmp_path, case="psx-duckstation")
    probe.selection = MediaSelection("psx", "psx/selected.chd", (), "owned")
    executable = Path(sys.executable).resolve()
    monkeypatch.setattr(type(probe.case), "executable", str(executable))
    proc = tmp_path / "proc"
    stock = (
        b"duckstation-qt\0-visual\0"
        b"0x21\0-batch\0-nogui\0--\0/userdata/roms/psx/selected.chd\0"
    )
    candidates = []
    for _ in range(2):
        child = start_child(local_children)
        candidate = proc / str(child.pid)
        candidate.mkdir(parents=True)
        (candidate / "comm").write_text(executable.name, encoding="utf-8")
        (candidate / "exe").symlink_to(executable)
        (candidate / "discovery").write_bytes(stock)
        (candidate / "cmdline").write_bytes(stock)
        candidates.append(candidate)
    first = candidates[0]
    original_iterdir = Path.iterdir

    def iterdir(path: Path) -> Iterator[Path]:
        return iter(candidates) if path == Path("/proc") else original_iterdir(path)

    def discovery_path(path: str) -> Path:
        return proc / Path(path).parent.name / "discovery"

    monkeypatch.setattr(Path, "iterdir", iterdir)
    monkeypatch.setattr(input_processes, "Path", discovery_path)
    monkeypatch.setattr(
        probe, "active_launcher", lambda: SimpleNamespace(pid=os.getpid())
    )
    monkeypatch.setattr(
        probe.processes, "retain_duckstation_actor", lambda **_kwargs: None
    )
    patch_original_global(
        monkeypatch=monkeypatch,
        name="duckstation_identity",
        value=lambda *_args, **_kwargs: {},
    )
    fault = first / ("discovery" if stage == "discovery" else "cmdline")
    fault.write_bytes(unreadable)
    try:
        if unreadable:
            with pytest.raises(
                (ValueError, ProbeError), match=r"arguments|Actual DuckStation"
            ):
                probe.processes.pin_emulator()
        else:
            probe.processes.pin_emulator()
        assert probe.emulator_fd is None
        assert probe.emulator_identity is None

        fault.write_bytes(stock)
        second_read = first / "cmdline"
        second_read.write_bytes(stock.replace(b"selected.chd", b"different.chd"))
        with pytest.raises(
            ProbeError, match="Actual DuckStation stock command differs"
        ):
            probe.processes.pin_emulator()
        assert probe.emulator_identity is None

        second_read.write_bytes(stock)
        probe.processes.pin_emulator()
        pid = int(first.name)
        assert probe.pinned_emulator() == ProcessIdentity(pid, process_stat(pid)[1])
        assert probe.result["qt_visual"] == "0x21"
    finally:
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)


@pytest.mark.parametrize(
    ("case", "arguments", "visual"),
    [
        (
            "nes-fceumm",
            ["retroarch", "-L", "/usr/lib/libretro/fceumm_libretro.so"],
            None,
        ),
        (
            "xbox-xemu",
            ["xemu", "-config_path", "/userdata/system/configs/xemu/xemu.toml"],
            None,
        ),
        (
            "psx-duckstation",
            [
                "duckstation-qt",
                "-visual",
                "0x21",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
            "0x21",
        ),
        (
            "psx-duckstation-vulkan",
            [
                "duckstation-qt",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
            None,
        ),
    ],
)
def test_backend_command_admission_preserves_variant_and_hides_private_content(
    tmp_path: Path, case: str, arguments: list[str], visual: str | None
) -> None:
    """Inspect actual NUL-separated argv without claiming a native launch occurred."""
    process_view = tmp_path / "proc"
    process_view.mkdir()
    (process_view / "cmdline").write_bytes(
        b"\0".join(os.fsencode(arg) for arg in arguments) + b"\0"
    )
    probe = diagnostic_probe.EmulatorProbe(tmp_path, case=case)
    probe.selection = MediaSelection("psx", "psx/private-disc.chd", (), "owned")
    probe.launcher_runtime.validate_emulator_command(process_view)
    if probe.case.backend == "duckstation":
        assert probe.result["qt_visual"] == visual
    assert probe.result["status"] == "failed"
    assert "private-disc" not in json.dumps(probe.result)


@pytest.mark.parametrize(
    ("case", "arguments"),
    [
        ("nes-fceumm", ["retroarch", "-L", "/foreign/core.so"]),
        (
            "nes-fceumm",
            [
                "retroarch",
                "-L",
                "/usr/lib/libretro/fceumm_libretro.so",
                "-L",
                "/foreign/core.so",
            ],
        ),
        ("xbox-xemu", ["xemu", "-config_path", "/foreign/state.toml"]),
        (
            "xbox-xemu",
            [
                "xemu",
                "-config_path",
                "/userdata/system/configs/xemu/xemu.toml",
                "-dvd_path",
                "private-disc.iso",
            ],
        ),
        (
            "psx-duckstation",
            [
                "duckstation-qt",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
        ),
        (
            "psx-duckstation",
            [
                "duckstation-qt",
                "-visual",
                "0x0",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
        ),
        (
            "psx-duckstation",
            [
                "duckstation-qt",
                "-visual",
                "0x100000000",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
        ),
        (
            "psx-duckstation-vulkan",
            [
                "duckstation-qt",
                "-visual",
                "0x21",
                "-batch",
                "-nogui",
                "--",
                "/userdata/roms/psx/private-disc.chd",
            ],
        ),
        (
            "psx-duckstation-vulkan",
            [
                "duckstation-qt",
                "-batch",
                "-nogui",
                "/userdata/roms/psx/private-disc.chd",
            ],
        ),
    ],
)
def test_backend_command_admission_refuses_changed_core_state_and_visual_routes(
    tmp_path: Path, case: str, arguments: list[str]
) -> None:
    """Do not pin a plausible backend with unapproved arguments or renderer route."""
    process_view = tmp_path / "proc"
    process_view.mkdir()
    (process_view / "cmdline").write_bytes(
        b"\0".join(os.fsencode(arg) for arg in arguments) + b"\0"
    )
    probe = diagnostic_probe.EmulatorProbe(tmp_path, case=case)
    probe.selection = MediaSelection("psx", "psx/private-disc.chd", (), "owned")
    with pytest.raises(ProbeError, match="Actual") as refused:
        probe.launcher_runtime.validate_emulator_command(process_view)
    assert "private-disc" not in str(refused.value)
    assert probe.emulator_identity is None
    assert probe.emulator_fd is None


def test_settings_preserve_case_and_percent_values_but_refuse_symlinked_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Read only disposable generated settings without interpolation or adoption."""
    settings = tmp_path / "settings.ini"
    original = b"[GPU]\nRenderer=Vulkan\n[Logging]\nLogFilter=50% private fixture\n"
    settings.write_bytes(original)
    patch_original_global(
        monkeypatch=monkeypatch, name="DUCKSTATION_SETTINGS", value=settings
    )
    probe = diagnostic_probe.EmulatorProbe(tmp_path, case="psx-duckstation-vulkan")
    parsed = probe.duckstation.duckstation_settings()
    assert dict(parsed["GPU"]) == {"Renderer": "Vulkan"}
    assert parsed["Logging"]["LogFilter"] == "50% private fixture"
    assert settings.read_bytes() == original
    target = tmp_path / "foreign.ini"
    settings.rename(target)
    settings.symlink_to(target)
    with pytest.raises(ProbeError, match="symlink"):
        probe.duckstation.duckstation_settings()
    assert target.read_bytes() == original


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
        probe.launcher_runtime.validate_emulator_command(process_view)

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

    probe.launcher_runtime.validate_emulator_command(process_view)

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
