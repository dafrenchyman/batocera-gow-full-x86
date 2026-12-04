"""Exercise executable admission and preservation at the stock script boundary."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from batocera_gow.runtime.stock_game_hook import (
    admit_hook,
    install_hook,
    validate_launch_arguments,
)

ASSET = Path("build-assets/runtime/stock_game_hook.py")


def test_hook_install_preserves_user_scripts_and_modified_project_file(
    tmp_path: Path,
) -> None:
    """Repeated setup neither changes existing script metadata nor adopts conflicts."""
    home = tmp_path / "home"
    scripts = home / "userdata/system/scripts"
    scripts.mkdir(parents=True)
    user = scripts / "user-hook"
    user.write_bytes(b"#!/bin/sh\nexit 0\n")
    user.chmod(0o750)
    before = user.stat()
    result = install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)
    assert result["disposition"] == "installed"
    hook = scripts / "gow-stock-game"
    assert hook.read_bytes() == ASSET.read_bytes()
    assert hook.stat().st_mode & 0o777 == 0o755
    installed = hook.stat()
    assert (
        install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)[
            "disposition"
        ]
        == "already-installed"
    )
    assert hook.stat().st_ino == installed.st_ino
    hook.write_bytes(b"#!/bin/sh\n# user changed this\n")
    changed = hook.stat()
    assert (
        install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)[
            "disposition"
        ]
        == "preserved-modified-destination"
    )
    assert hook.stat().st_mtime_ns == changed.st_mtime_ns
    assert user.read_bytes() == b"#!/bin/sh\nexit 0\n"
    assert user.stat().st_ino == before.st_ino
    assert user.stat().st_mode == before.st_mode


def test_hook_install_checks_prerequisites_without_running_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ordinary install prepares a usable hook without executing a self-test."""
    home = tmp_path / "home"
    home.mkdir()

    def unexpected_execution(*_args: object, **_kwargs: object) -> None:
        message = "Hook installation executed a diagnostic scenario"
        raise AssertionError(message)

    monkeypatch.setattr(
        "batocera_gow.runtime.stock_game_hook.subprocess.run", unexpected_execution
    )
    installed = install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)
    assert installed["effective_executable"] is True
    assert Path(str(installed["path"])).read_bytes() == ASSET.read_bytes()


def test_nonexecutable_expected_hook_is_preserved_not_repaired(tmp_path: Path) -> None:
    """Mode changes are operator modifications, not authorization to chmod."""
    home = tmp_path / "home"
    hook = home / "userdata/system/scripts/gow-stock-game"
    hook.parent.mkdir(parents=True)
    hook.write_bytes(ASSET.read_bytes())
    hook.chmod(0o644)
    result = install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)
    assert result["disposition"] == "preserved-nonexecutable-destination"
    assert hook.stat().st_mode & 0o777 == 0o644


def test_hook_install_refuses_symlinked_script_directory(tmp_path: Path) -> None:
    """Root publication cannot follow a user substitution outside userdata."""
    home = tmp_path / "home"
    system = home / "userdata/system"
    system.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (system / "scripts").symlink_to(outside)
    with pytest.raises(OSError, match="Not a directory"):
        install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)
    assert list(outside.iterdir()) == []


def test_stock_arguments_bind_system_rom_and_explicit_emulator_core() -> None:
    """Stock-inferred backend is permitted, but explicit launch disagreement refuses."""
    event = [
        "gameStart",
        "mrboom",
        "libretro",
        "mrboom",
        "/userdata/roms/mrboom/MrBoom.libretro",
    ]
    argv = [
        "/usr/bin/python",
        "/usr/bin/batocera-launch",
        "-system",
        "mrboom",
        "-rom",
        event[-1],
    ]
    validate_launch_arguments(event, argv)
    for invalid in (
        [*event[:4], "/other.libretro"],
        ["gameStop", "nes", *event[2:]],
        ["invalid", *event[1:]],
        event[:-1],
    ):
        with pytest.raises(ValueError, match="lifecycle arguments"):
            validate_launch_arguments(invalid, argv)
    with pytest.raises(ValueError, match="Stock lifecycle arguments disagree"):
        validate_launch_arguments(event, [*argv, "-core", "other"])
    with pytest.raises(ValueError, match="Stock lifecycle arguments disagree"):
        validate_launch_arguments(event, [*argv, "-system", "mrboom"])


def test_direct_hook_admission_executes_installed_shebang(tmp_path: Path) -> None:
    """Host interpreter absence refuses; installed-image proof must execute stock."""
    home = tmp_path / "home"
    home.mkdir()
    installed = install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)
    if not Path("/usr/bin/python3").is_file():
        with pytest.raises(FileNotFoundError):
            admit_hook(installed=installed, command=[], env=os.environ)
        assert Path(str(installed["path"])).read_bytes() == ASSET.read_bytes()
        return
    admitted = admit_hook(
        installed=installed,
        command=[],
        env={**os.environ, "PYTHONPATH": str(Path("src").resolve())},
    )
    assert admitted["effective_executable"] is True
    assert admitted["direct_execution"] is True
    assert admitted["mount_noexec"] is False
    assert admitted["shebang"] == "/usr/bin/python3"


def test_hook_admission_rejects_real_child_stderr_without_identity_change(
    tmp_path: Path,
) -> None:
    """An exit0 child with exact stdout still cannot smuggle admission stderr."""
    asset = tmp_path / "stderr-hook.py"
    asset.write_bytes(
        b"#!/usr/bin/python3\n"
        b"import sys\n"
        b"sys.stdout.write('gow-stock-game-hook-admitted\\n')\n"
        b"sys.stderr.write('unexpected admission warning\\n')\n"
    )
    home = tmp_path / "home"
    home.mkdir()
    installed = install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=asset)
    path = Path(str(installed["path"]))
    before = path.stat(follow_symlinks=False)
    with pytest.raises(RuntimeError, match="changed or returned invalid evidence"):
        # This host-interpreter prefix tests the strict output guard, not the
        # separately exercised installed stock shebang or real privilege drop.
        admit_hook(installed=installed, command=[sys.executable], env={})
    after = path.stat(follow_symlinks=False)
    assert (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_mode) == (
        after.st_dev,
        after.st_ino,
        after.st_mtime_ns,
        after.st_mode,
    )
    assert path.read_bytes() == asset.read_bytes()


def test_noexec_mount_refuses_hook_without_executing_or_changing_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stock skips an effectively nonexecutable hook even with mode0755."""
    home = tmp_path / "home"
    home.mkdir()
    installed = install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)
    path = Path(str(installed["path"]))
    before = path.stat()
    monkeypatch.setattr(
        os, "statvfs", lambda _path: SimpleNamespace(f_flag=os.ST_NOEXEC)
    )
    with pytest.raises(PermissionError, match="noexec"):
        admit_hook(installed=installed, command=[], env={})
    assert path.read_bytes() == ASSET.read_bytes()
    assert path.stat().st_ino == before.st_ino
    assert path.stat().st_mode == before.st_mode


def test_hook_changed_between_install_and_admission_is_not_executed(
    tmp_path: Path,
) -> None:
    """An expected pathname and0755 cannot attest modified interpreter content."""
    home = tmp_path / "home"
    home.mkdir()
    installed = install_hook(home=home, uid=os.getuid(), gid=os.getgid(), asset=ASSET)
    path = Path(str(installed["path"]))
    path.write_bytes(b"#!/unavailable/interpreter\\n")
    with pytest.raises(PermissionError, match="changed before"):
        admit_hook(installed=installed, command=[], env={})
