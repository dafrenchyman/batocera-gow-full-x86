"""Exercise scoped catalog publication against disposable owned userdata."""

import os
import stat
from pathlib import Path

import pytest

from batocera_gow.runtime.system_override import install_override, validate_override

XENIA_OVERRIDE = "es_systems_gow_xenia.cfg"


@pytest.fixture
def xenia_asset(pytestconfig: pytest.Config) -> Path:
    """Select the packaged partial Xbox360 catalog."""
    return pytestconfig.rootpath / "build-assets/runtime" / XENIA_OVERRIDE


@pytest.fixture
def profile(tmp_path: Path) -> tuple[Path, Path]:
    """Provide an existing application-owned catalog directory."""
    home = tmp_path / "home"
    directory = home / "userdata/system/configs/emulationstation"
    directory.mkdir(parents=True)
    return home, directory


def install_xenia(home: Path, asset: Path) -> str:
    """Install with the real local identity and the selected Xbox360 scope."""
    return install_override(
        home,
        os.getuid(),
        os.getgid(),
        asset,
        system_name="xbox360",
        override_name=XENIA_OVERRIDE,
    )


def file_identity(path: Path) -> tuple[int, int, int, int, int, int]:
    """Record metadata that must survive repeated installation unchanged."""
    info = path.stat()
    return (
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def test_install_and_repeat_preserve_existing_catalogs_and_destination_metadata(
    profile: tuple[Path, Path], xenia_asset: Path
) -> None:
    """Publish once without changing another system or rewriting expected bytes."""
    home, directory = profile
    user_catalog = directory / "es_systems_other.cfg"
    user_catalog.write_text(
        "<systemList><system><name>nes</name><command>user-nes</command></system></systemList>",
        encoding="utf-8",
    )
    user_identity = file_identity(user_catalog)
    user_bytes = user_catalog.read_bytes()
    assert install_xenia(home, xenia_asset) == "installed"
    installed = directory / XENIA_OVERRIDE
    identity = file_identity(installed)
    assert installed.read_bytes() == xenia_asset.read_bytes()
    assert stat.S_IMODE(installed.stat().st_mode) == 0o644
    assert (installed.stat().st_uid, installed.stat().st_gid) == (
        os.getuid(),
        os.getgid(),
    )
    assert install_xenia(home, xenia_asset) == "already-installed"
    assert file_identity(installed) == identity
    assert file_identity(user_catalog) == user_identity
    assert user_catalog.read_bytes() == user_bytes
    assert validate_override(installed, xenia_asset, system_name="xbox360") == (
        xenia_asset.read_bytes()
    )


def test_install_creates_only_owned_absent_directories(
    tmp_path: Path, xenia_asset: Path
) -> None:
    """Create missing userdata beneath an already owned home."""
    home = tmp_path / "home"
    home.mkdir()
    assert install_xenia(home, xenia_asset) == "installed"
    current = home
    for name in ("userdata", "system", "configs", "emulationstation"):
        current /= name
        info = current.stat()
        assert (info.st_uid, info.st_gid) == (os.getuid(), os.getgid())
        assert stat.S_IMODE(info.st_mode) == 0o755
    assert {path.name for path in current.iterdir()} == {XENIA_OVERRIDE}


def test_modified_destination_is_preserved(
    profile: tuple[Path, Path], xenia_asset: Path
) -> None:
    """Never overwrite an operator's replacement at the project destination."""
    home, directory = profile
    destination = directory / XENIA_OVERRIDE
    destination.write_text("operator command", encoding="utf-8")
    identity = file_identity(destination)
    assert install_xenia(home, xenia_asset) == "preserved-modified-destination"
    assert destination.read_text(encoding="utf-8") == "operator command"
    assert file_identity(destination) == identity
    with pytest.raises(RuntimeError, match="modified or conflicting"):
        validate_override(destination, xenia_asset, system_name="xbox360")


@pytest.mark.parametrize(
    "catalog", ["es_systems.cfg", "es_systems_custom.cfg", "es_systems_user.cfg"]
)
@pytest.mark.parametrize(
    "command",
    [
        "<command>user-xbox360</command>",
        '<emulators><emulator name="xenia" command="custom"/></emulators>',
    ],
)
@pytest.mark.parametrize("already_installed", [False, True])
def test_conflicting_xbox360_command_is_preserved(
    profile: tuple[Path, Path],
    xenia_asset: Path,
    catalog: str,
    command: str,
    *,
    already_installed: bool,
) -> None:
    """Report overlap without relying on frontend catalog ordering."""
    home, directory = profile
    destination = directory / XENIA_OVERRIDE
    if already_installed:
        assert install_xenia(home, xenia_asset) == "installed"
    conflict = directory / catalog
    contents = (
        "<systemList><system><name>xbox360</name>" + command + "</system></systemList>"
    )
    conflict.write_text(contents, encoding="utf-8")
    identity = file_identity(conflict)
    assert install_xenia(home, xenia_asset) == "preserved-conflicting-xbox360-command"
    assert conflict.read_text(encoding="utf-8") == contents
    assert file_identity(conflict) == identity
    assert destination.exists() is already_installed
    if already_installed:
        assert destination.read_bytes() == xenia_asset.read_bytes()
        with pytest.raises(RuntimeError, match="modified or conflicting"):
            validate_override(destination, xenia_asset, system_name="xbox360")


def test_psx_and_xbox360_commands_install_independently(
    profile: tuple[Path, Path], xenia_asset: Path, pytestconfig: pytest.Config
) -> None:
    """An installed PSX command does not block Xbox360, or the reverse."""
    home, directory = profile
    psx_asset = (
        pytestconfig.rootpath / "build-assets/runtime/es_systems_gow_duckstation.cfg"
    )
    assert install_xenia(home, xenia_asset) == "installed"
    assert (
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            psx_asset,
            system_name="psx",
            override_name="es_systems_gow_duckstation.cfg",
        )
        == "installed"
    )
    assert install_xenia(home, xenia_asset) == "already-installed"
    psx_installed = directory / "es_systems_gow_duckstation.cfg"
    assert validate_override(psx_installed, psx_asset, system_name="psx") == (
        psx_asset.read_bytes()
    )
    psx_installed.write_text(
        "<systemList><system><name>psx</name><command>user-psx</command></system></systemList>",
        encoding="utf-8",
    )
    assert install_xenia(home, xenia_asset) == "already-installed"


@pytest.mark.parametrize(
    "unsafe",
    [
        "destination-symlink",
        "catalog-symlink",
        "oversized-destination",
        "oversized-catalog",
        "hardlink",
        "fifo",
        "malformed",
    ],
)
def test_unsafe_catalogs_are_preserved_without_touching_external_targets(
    tmp_path: Path,
    profile: tuple[Path, Path],
    xenia_asset: Path,
    unsafe: str,
) -> None:
    """Bound reads and refuse indirect or special files without opening their data."""
    home, directory = profile
    sentinel = tmp_path / "outside"
    sentinel.write_text("never modify", encoding="utf-8")
    identity = file_identity(sentinel)
    destination = directory / XENIA_OVERRIDE
    catalog = directory / "es_systems_user.cfg"
    if unsafe == "destination-symlink":
        destination.symlink_to(sentinel)
    elif unsafe == "catalog-symlink":
        catalog.symlink_to(sentinel)
    elif unsafe in ("oversized-destination", "oversized-catalog"):
        target = destination if unsafe == "oversized-destination" else catalog
        with target.open("wb") as stream:
            stream.truncate(1024 * 1024 + 1)
    elif unsafe == "hardlink":
        catalog.hardlink_to(sentinel)
        identity = file_identity(sentinel)
    elif unsafe == "fifo":
        os.mkfifo(catalog)
    else:
        catalog.write_text("not XML", encoding="utf-8")
    expected = (
        "preserved-modified-destination"
        if unsafe in ("destination-symlink", "oversized-destination")
        else "preserved-unreadable-user-catalog"
    )
    assert install_xenia(home, xenia_asset) == expected
    assert sentinel.read_text(encoding="utf-8") == "never modify"
    assert file_identity(sentinel) == identity
    if unsafe == "destination-symlink":
        assert destination.is_symlink()
    elif unsafe != "oversized-destination":
        assert not destination.exists()
    if unsafe == "fifo":
        assert stat.S_ISFIFO(catalog.stat().st_mode)


@pytest.mark.parametrize("component", ["home", "userdata", "emulationstation"])
def test_symlinked_directories_are_refused(
    tmp_path: Path,
    profile: tuple[Path, Path],
    xenia_asset: Path,
    component: str,
) -> None:
    """Never traverse a substituted profile or catalog-directory symlink."""
    home, directory = profile
    selected = {
        "home": home,
        "userdata": home / "userdata",
        "emulationstation": directory,
    }[component]
    displaced = tmp_path / "displaced"
    selected.rename(displaced)
    selected.symlink_to(displaced, target_is_directory=True)
    with pytest.raises(NotADirectoryError):
        install_xenia(home, xenia_asset)
    assert selected.is_symlink()
    assert not (directory / XENIA_OVERRIDE).exists()


@pytest.mark.parametrize("identity", ["uid", "gid"])
def test_unrelated_directory_ownership_is_refused_without_mutation(
    profile: tuple[Path, Path], xenia_asset: Path, identity: str
) -> None:
    """Reject an unrelated app identity without chowning existing userdata."""
    home, directory = profile
    before = file_identity(home)
    uid = os.getuid() + (identity == "uid")
    gid = os.getgid() + (identity == "gid")
    with pytest.raises(RuntimeError, match="ownership"):
        install_override(
            home,
            uid,
            gid,
            xenia_asset,
            system_name="xbox360",
            override_name=XENIA_OVERRIDE,
        )
    assert file_identity(home) == before
    assert not (directory / XENIA_OVERRIDE).exists()


@pytest.mark.parametrize(
    "override_name",
    ["../outside.cfg", "/outside.cfg", "nested/es_systems_user.cfg"],
)
def test_override_filename_cannot_escape_the_catalog_directory(
    profile: tuple[Path, Path], xenia_asset: Path, override_name: str
) -> None:
    """Keep even a misconfigured integration caller within the catalog directory."""
    home, directory = profile
    with pytest.raises(ValueError, match="filename"):
        install_override(
            home,
            os.getuid(),
            os.getgid(),
            xenia_asset,
            system_name="xbox360",
            override_name=override_name,
        )
    assert not tuple(directory.iterdir())
