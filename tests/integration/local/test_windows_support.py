"""Declared full Windows support exports at ordinary-build admission."""

import io
import shutil
import tarfile
from pathlib import Path

import pytest

from batocera_gow.host.runtime_inputs import (
    required_compiled_artifacts,
    required_compiled_inputs,
)
from batocera_gow.host.windows_support import (
    WINDOWS_SUPPORT_INPUTS,
    admit_first_use_export,
    admit_observer_export,
    admit_windows_support_export,
)
from batocera_gow.runtime.selection import profile_selection


def pe_fixture() -> bytes:
    """PE format fixture, never presented as a compiled or executable proof."""
    data = bytearray(128)
    data[:2] = b"MZ"
    data[60:64] = (64).to_bytes(4, "little")
    data[64:68] = b"PE\0\0"
    data[68:70] = (0x8664).to_bytes(2, "little")
    data[88:90] = (0x20B).to_bytes(2, "little")
    return bytes(data)


def source_archive_fixture(exported: Path) -> None:
    """Write a tiny source/legal archive for admission, not a build provenance proof."""
    root = "SDL-e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
    members = {
        root + "/LICENSE.txt": (exported / "SDL-LICENSE.txt").read_bytes(),
        root + "/include/SDL_version.h": (
            b"#define SDL_MAJOR_VERSION   2\n#define SDL_MINOR_VERSION   32\n"
            b"#define SDL_PATCHLEVEL      2\n"
        ),
    }
    with tarfile.open(exported / "SDL-source.tar.gz", "w:gz") as archive:
        for name, data in members.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))


@pytest.fixture
def support(tmp_path: Path) -> tuple[Path, Path]:
    """Independent declared input copies with synthetic PE-format fixtures."""
    root = tmp_path / "project"
    exported = tmp_path / "export"
    exported.mkdir(mode=0o700)
    for source, destination in WINDOWS_SUPPORT_INPUTS:
        path = root / source
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("independent declared input\n", encoding="utf-8")
        shutil.copyfile(path, exported / destination)
    for name in ("windows-sdl-probe.exe", "xenia-first-use.exe"):
        (exported / name).write_bytes(pe_fixture())
    (exported / "BUILD-INFO.txt").write_text(
        "SDL source: "
        "e11183ea6caa3ae4895f4bc54cad2bbb0e365417\n"  # pragma: allowlist secret
        "SDL linkage: static\nSDL version: 2.32.2\n"
        "x86_64-w64-mingw32-gcc fixture compiler\n",
        encoding="utf-8",
    )
    (exported / "SDL-LICENSE.txt").write_text("SDL license fixture\n", encoding="utf-8")
    source_archive_fixture(exported)
    for path in exported.iterdir():
        path.chmod(0o600)
    return root, exported


def test_sdl_only_consumer_does_not_require_canary_first_use(
    support: tuple[Path, Path],
) -> None:
    """Virtual and empty controls consume the observer, not Canary's helper."""
    root, exported = support
    (exported / "xenia-first-use.exe").unlink()
    (exported / "xenia-first-use.c").unlink()
    result = admit_observer_export(root, exported)
    assert result["artifact"] == "windows-support/windows-sdl-probe.exe"


@pytest.mark.parametrize(
    "damage", ["source", "cmake", "legal", "pe", "build", "symlink"]
)
def test_observer_admission_rejects_stale_or_missing_companions(
    support: tuple[Path, Path],
    damage: str,
) -> None:
    """A stale binary cannot gain compatibility from a newly staged source file."""
    root, exported = support
    if damage == "source":
        (root / "tests/assets/windows-sdl-probe/probe.c").write_text(
            "changed", encoding="utf-8"
        )
    elif damage == "cmake":
        (exported / "CMakeLists.txt").write_text("stale", encoding="utf-8")
    elif damage == "legal":
        (exported / "SDL-LICENSE.txt").unlink()
    elif damage == "pe":
        (exported / "windows-sdl-probe.exe").write_bytes(b"not a Windows executable")
    elif damage == "build":
        (exported / "BUILD-INFO.txt").write_text("unmatched compiler", encoding="utf-8")
    else:
        (exported / "probe.c").unlink()
        (exported / "probe.c").symlink_to(
            root / "tests/assets/windows-sdl-probe/probe.c"
        )
    with pytest.raises((ValueError, OSError)):
        admit_observer_export(root, exported)


def test_ordinary_full_export_requires_source_archive_and_observer(
    support: tuple[Path, Path],
) -> None:
    """A first-use-only export cannot stand in for full ordinary-image support."""
    root, exported = support
    (exported / "SDL-source.tar.gz").unlink()
    with pytest.raises((ValueError, OSError)):
        admit_windows_support_export(root, exported)
    admit_first_use_export(root, exported)


def test_canary_helper_admission_is_independent_of_observer_source(
    support: tuple[Path, Path],
) -> None:
    """An unrelated observer source edit does not change first-use C compatibility."""
    root, exported = support
    (root / "tests/assets/windows-sdl-probe/probe.c").write_text(
        "new observer", encoding="utf-8"
    )
    assert (
        admit_first_use_export(root, exported)["artifact"]
        == "windows-support/xenia-first-use.exe"
    )


def test_unrelated_system_cases_do_not_consume_new_windows_binaries(
    tmp_path: Path,
) -> None:
    """An older compatible image remains useful for source-only non-SDL checks."""
    selection = profile_selection("batocera-v43.1-generic")
    cases = ("system/userdata-lifecycle", "system/timing/ownership")
    assert (
        required_compiled_inputs(root=tmp_path, selection=selection, cases=cases) == ()
    )
    assert required_compiled_artifacts(selection, cases) == ()


@pytest.mark.parametrize(
    "leaf", ["system/windows-sdl/virtual", "system/windows-sdl/empty"]
)
def test_sdl_cases_require_observer_without_first_use(
    tmp_path: Path, leaf: str
) -> None:
    """A new observer input invalidates its actual consumers, not Canary-only C."""
    selection = profile_selection("batocera-v43.1-generic")
    inputs = required_compiled_inputs(root=tmp_path, selection=selection, cases=(leaf,))
    names = {entry.destination.as_posix() for entry in inputs}
    assert "windows-support/probe.c" in names
    assert "windows-support/xenia-first-use.c" not in names
    artifacts = required_compiled_artifacts(selection, (leaf,))
    assert "windows-support/windows-sdl-probe.exe" in artifacts
    assert "windows-support/SDL-LICENSE.txt" in artifacts
    assert "windows-support/xenia-first-use.exe" not in artifacts


def test_complete_private_full_export_admits_matching_sources_and_legal_archive(
    support: tuple[Path, Path],
) -> None:
    """Ordinary packaging consumes both actual artifact families and their notices."""
    root, exported = support
    admitted = admit_windows_support_export(root, exported)
    assert admitted["sdl_source"] == "SDL-source.tar.gz"
    assert isinstance(admitted["observer"], dict)
    assert isinstance(admitted["first_use"], dict)


@pytest.mark.parametrize(
    "damage", ["license", "public-member", "public-directory", "archive"]
)
def test_full_export_rejects_mismatched_legal_source_and_unsafe_ownership_policy(
    support: tuple[Path, Path],
    damage: str,
) -> None:
    """Unsafe exports or mismatched source notices cannot enter ordinary images."""
    root, exported = support
    if damage == "license":
        (exported / "SDL-LICENSE.txt").write_bytes(b"not the archived license\n")
    elif damage == "public-member":
        (exported / "windows-sdl-probe.exe").chmod(0o644)
    elif damage == "public-directory":
        exported.chmod(0o755)
    else:
        (exported / "SDL-source.tar.gz").write_bytes(b"not a source archive")
    with pytest.raises((ValueError, OSError)):
        admit_windows_support_export(root, exported)
