"""Preserve installed PSX commands, ownership and release-specific launch paths."""

import errno
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.emulators.duckstation.install import launcher_environment
from batocera_gow.runtime.emulators.overrides import install_override
from batocera_gow.runtime.selection import profile_selection


def test_startup_installs_only_partial_command_and_repeated_install_is_noop(
    profile: tuple[Path, Path],
    installation_asset: Path,
) -> None:
    """Install once without replacing unrelated bytes or an existing inode."""
    override_asset = installation_asset
    home, directory = profile
    before = (directory / "es_systems_other.cfg").read_bytes()
    assert (
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        == "installed"
    )
    destination = directory / "es_systems_gow_duckstation.cfg"
    identity = destination.stat()
    assert destination.read_bytes() == override_asset.read_bytes()
    assert (
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        == "already-installed"
    )
    current = destination.stat()
    assert (current.st_ino, current.st_mtime_ns) == (
        identity.st_ino,
        identity.st_mtime_ns,
    )
    assert (directory / "es_systems_other.cfg").read_bytes() == before
    (directory / "es_systems_conflict.cfg").write_text(
        "<systemList><system><name>psx</name><command>user-psx</command></system></systemList>",
        encoding="utf-8",
    )
    assert (
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        == "preserved-conflicting-psx-command"
    )
    assert destination.stat().st_ino == identity.st_ino


@pytest.mark.parametrize(
    "conflict",
    [
        "destination",
        "partial",
        "full",
        "backend",
        "malformed",
        "symlink",
        "directory-symlink",
    ],
)
def test_startup_preserves_modified_or_conflicting_user_commands(
    tmp_path: Path,
    profile: tuple[Path, Path],
    installation_asset: Path,
    conflict: str,
) -> None:
    """Refuse unsafe directories and leave foreign commands and targets untouched."""
    override_asset = installation_asset
    home, directory = profile
    destination = directory / "es_systems_gow_duckstation.cfg"
    outside = tmp_path / "foreign"
    outside.mkdir()
    sentinel = outside / "sentinel"
    sentinel.write_text("never modify", encoding="utf-8")
    if conflict == "destination":
        destination.write_text("user-owned command", encoding="utf-8")
    elif conflict == "symlink":
        destination.symlink_to(sentinel)
    elif conflict == "directory-symlink":
        directory.rename(directory.with_name("displaced"))
        directory.symlink_to(outside, target_is_directory=True)
    else:
        name = "es_systems.cfg" if conflict == "full" else "es_systems_user.cfg"
        contents = "<command>custom-psx</command>"
        if conflict == "backend":
            contents = (
                '<emulators><emulator name="duckstation" command="custom"/></emulators>'
            )
        text = (
            "<systemList><system><name>psx</name>" + contents + "</system></systemList>"
        )
        (directory / name).write_text(
            "invalid XML" if conflict == "malformed" else text,
            encoding="utf-8",
        )
    if conflict == "directory-symlink":
        with pytest.raises((OSError, ValueError)):
            install_override(
                home,
                os.getuid(),
                os.getgid(),
                override_asset,
                system_name="psx",
                override_name="es_systems_gow_duckstation.cfg",
            )
    else:
        result = install_override(
            home,
            os.getuid(),
            os.getgid(),
            override_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        assert result.startswith("preserved-")
    assert sentinel.read_text(encoding="utf-8") == "never modify"
    if conflict == "destination":
        assert destination.read_text(encoding="utf-8") == "user-owned command"
    elif conflict == "symlink":
        assert destination.is_symlink()
    else:
        assert not destination.exists()


@pytest.mark.parametrize(
    "state", ["installed", "modified", "symlink", "missing", "conflicting"]
)
def test_native_launch_prefix_comes_from_the_exact_installed_es_override(
    tmp_path: Path,
    override_asset: Path,
    state: str,
) -> None:
    """Expose the wrapper only for an unchanged, unambiguous installed command."""
    installed = tmp_path / "es_systems_gow_duckstation.cfg"
    if state in ("installed", "conflicting"):
        installed.write_bytes(override_asset.read_bytes())
        if state == "conflicting":
            (tmp_path / "es_systems_custom.cfg").write_text(
                "<systemList><system><name>psx</name><command>user-psx</command></system></systemList>",
                encoding="utf-8",
            )
    elif state == "modified":
        installed.write_text(
            "<systemList><system><name>psx</name><command>custom</command></system></systemList>",
            encoding="utf-8",
        )
    elif state == "symlink":
        installed.symlink_to(override_asset)
    original = {
        "PATH": "/stock/bin:/usr/bin",
        "LD_LIBRARY_PATH": "/stock/libraries",
        "sentinel": "preserved",
    }
    environment = dict(original)
    if state != "installed":
        with pytest.raises((OSError, ValueError, RuntimeError)):
            launcher_environment(installed, override_asset, environment)
        assert environment == original
        return
    result = launcher_environment(installed, override_asset, environment)
    assert environment == original
    assert result == {
        "PATH": "/opt/gow-full-x86/emulator-wrappers:/stock/bin:/usr/bin",
        "LD_LIBRARY_PATH": "/stock/libraries",
        "sentinel": "preserved",
    }


def test_v44_native_command_matches_the_stock_launcher_and_preserves_environment(
    tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    """Direct cases validate the same installed44 PSX command as the frontend."""
    asset = (
        pytestconfig.rootpath
        / "build-assets/runtime/es_systems_gow_duckstation_v44.cfg"
    )
    installed = tmp_path / "es_systems_gow_duckstation.cfg"
    installed.write_bytes(asset.read_bytes())
    original = {"PATH": "/usr/bin", "QT_QPA_PLATFORM": "wayland"}
    result = launcher_environment(
        installed=installed,
        asset=asset,
        environment=original,
        selection=profile_selection("batocera-v44-v3"),
    )
    assert result == {
        "PATH": "/opt/gow-full-x86/emulator-wrappers:/usr/bin",
        "QT_QPA_PLATFORM": "wayland",
    }
    assert original == {"PATH": "/usr/bin", "QT_QPA_PLATFORM": "wayland"}
    with pytest.raises(RuntimeError, match="command contract"):
        launcher_environment(installed, asset, original)


def test_failed_publication_open_removes_only_owned_staging(
    profile: tuple[Path, Path],
    override_asset: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unwind staging after an OS open failure without touching user catalogs."""
    home, directory = profile
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    original_open = os.open

    def refuse_creation(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        """Fail at exclusive file creation while retaining actual directory I/O."""
        if flags & os.O_CREAT:
            raise PermissionError(errno.EACCES, "Controlled publication failure")
        return original_open(path, flags, mode, dir_fd=dir_fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", refuse_creation)
        with pytest.raises(PermissionError):
            install_override(
                home,
                os.getuid(),
                os.getgid(),
                override_asset,
                system_name="psx",
                override_name="es_systems_gow_duckstation.cfg",
            )
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before
