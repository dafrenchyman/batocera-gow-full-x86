"""Confine userdata transactions and model only external population prerequisites."""

import os
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest

from batocera_gow.runtime.session import state as runtime


class ApplianceFiles:
    """Keep appliance names and descriptor-relative writes in disposable storage."""

    def __init__(self, root: Path) -> None:
        """Select a directory owned by this test, never a production root."""
        self.root: Path = root
        self.home: Path = root / "home/retro"

    def __call__(self, value: str | Path) -> Path:
        """Redirect absolute appliance names without remapping owned paths."""
        path = Path(value)
        if path.is_absolute() and not path.is_relative_to(self.root):
            return self.root / path.relative_to("/")
        return path

    def file(self, name: str, contents: str) -> Path:
        """Create an ordinary file below the owned appliance root."""
        path = self(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        return path


class SyntheticOwnership:
    """Confine descriptor writes while modeling only the root prerequisite."""

    def __init__(self, paths: ApplianceFiles, monkeypatch: pytest.MonkeyPatch) -> None:
        """Capture real filesystem operations before injecting ownership."""
        self.paths: ApplianceFiles = paths
        self.original_open: Callable[..., int] = os.open
        self.original_fstat: Callable[[int], os.stat_result] = os.fstat
        self.original_fchown: Callable[[int, int, int], None] = os.fchown
        self.original_chown: Callable[..., None] = os.chown
        self.original_stat: Callable[..., os.stat_result] = os.stat
        self.transferred: set[Path] = set()
        monkeypatch.setattr(os, "open", self.open_owned)
        monkeypatch.setattr(os, "fstat", self.synthetic_root_stat)
        monkeypatch.setattr(os, "fchown", self.transfer_descriptor)
        monkeypatch.setattr(os, "chown", self.transfer_path)
        monkeypatch.setattr(os, "stat", self.stat_owned)

    @staticmethod
    def descriptor_path(descriptor: int) -> Path:
        """Read the kernel's target for an actual open descriptor."""
        return Path(f"/proc/self/fd/{descriptor}").readlink()

    def open_owned(
        self,
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        """Rebase root-relative traversal and reject writes outside the fixture."""
        selected = Path(path)
        if str(path) == "/":
            selected = self.paths.root
        elif dir_fd is not None:
            parent = self.descriptor_path(dir_fd)
            # StateInitializer walks the real absolute home through its pinned
            # root FD. Rejoin that owned subtree without requiring a chroot.
            if parent == self.paths.root and str(path) == self.paths.home.parts[1]:
                selected = Path("/") / self.paths.home.parts[1]
            else:
                selected = parent / selected
        if flags & (os.O_CREAT | os.O_WRONLY | os.O_RDWR):
            assert selected.is_relative_to(self.paths.root)
        return self.original_open(selected, flags, mode)

    def synthetic_root_stat(self, descriptor: int) -> os.stat_result:
        """Model trusted root ancestors and untransferred generated files."""
        info = self.original_fstat(descriptor)
        path = self.descriptor_path(descriptor)
        generated = self.paths.home / "userdata/system/.gow-full-x86-generated"
        root_directory = (
            path == self.paths.root
            or (self.paths.home.is_relative_to(path) and path != self.paths.home)
            or path.is_relative_to(self.paths("/usr"))
        )
        new_generated = path.is_relative_to(generated) and path not in self.transferred
        if root_directory or new_generated:
            values = list(info)
            values[4] = 0
            values[5] = os.getegid() if new_generated else 0
            if root_directory:
                values[0] = info.st_mode & ~0o022
            return os.stat_result(values)
        return info

    def transfer_descriptor(self, descriptor: int, uid: int, gid: int) -> None:
        """Perform real ownership transfer only within disposable storage."""
        path = self.descriptor_path(descriptor)
        assert path.is_relative_to(self.paths.root)
        assert (uid, gid) == (os.getuid(), os.getgid())
        self.original_fchown(descriptor, uid, gid)
        self.transferred.add(path)

    def transfer_path(
        self,
        path: str | os.PathLike[str],
        uid: int,
        gid: int,
        *,
        follow_symlinks: bool = True,
    ) -> None:
        """Reject ownership changes to anything outside the fixture."""
        assert Path(path).is_relative_to(self.paths.root)
        assert (uid, gid) == (os.getuid(), os.getgid())
        self.original_chown(path, uid, gid, follow_symlinks=follow_symlinks)

    def stat_owned(
        self,
        path: str | os.PathLike[str] | int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        """Model the two root-owned paths inspected without descriptors."""
        selected_path = path
        selected_fd = dir_fd
        if not isinstance(path, int) and dir_fd is not None:
            parent = self.descriptor_path(dir_fd)
            if parent == self.paths.root and str(path) == self.paths.home.parts[1]:
                # Match open_owned's read-only escape into the real ancestor
                # walk, so final no-follow inode rechecks inspect the same path.
                selected_path = Path("/") / self.paths.home.parts[1]
                selected_fd = None
        info = self.original_stat(
            selected_path, dir_fd=selected_fd, follow_symlinks=follow_symlinks
        )
        if isinstance(path, int):
            return info
        selected = Path(path)
        if dir_fd is not None:
            selected = self.descriptor_path(dir_fd) / selected
        if selected in (
            self.paths("/usr/share/duckstation/resources/gamecontrollerdb.txt"),
            self.paths.root / "tmp/.X11-unix",
        ):
            values = list(info)
            values[4:6] = [0, 0]
            return os.stat_result(values)
        return info


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ApplianceFiles:
    """Inject confined paths and synthetic root ownership, not native privileges."""
    paths = ApplianceFiles(tmp_path)
    monkeypatch.setattr(runtime, "Path", paths)
    SyntheticOwnership(paths, monkeypatch)
    return paths


class PopulationBoundary:
    """Model only external extraction and stock-script filesystem effects."""

    def __init__(self, files: ApplianceFiles, damage: str = "") -> None:
        """Select an explicit external failure or corrupt population output."""
        self.files: ApplianceFiles = files
        self.damage: str = damage
        self.extractions: int = 0
        self.populations: int = 0
        self.archive: Path = files.root / "archive"
        self.archive.mkdir()
        (self.archive / "roms/preexisting").mkdir(parents=True)
        (self.archive / "roms/preexisting/keep.txt").write_bytes(b"archive defaults")
        (self.archive / "bios").mkdir()
        (self.archive / "saves").mkdir()
        (self.archive / "saves/default.cfg").write_bytes(b"seed save configuration")
        files.file("/usr/share/batocera/batocera.version", "43.1\n")
        files.file(
            "/usr/share/batocera/datainit/roms/new-system/subdir/demo.rom",
            "legal fixture\n",
        )
        files.file(
            "/usr/share/batocera/datainit/roms/preexisting/unused.rom", "not reseeded\n"
        )
        source = files("/usr/share/batocera/datainit/roms/new-system")
        (source / "alias.rom").symlink_to("subdir/demo.rom")
        files("/usr/share/batocera/datainit/roms/linked-system").symlink_to(
            "new-system"
        )
        files.file("/usr/share/duckstation/resources/stock.txt", "untouched\n")
        files.file("/etc/machine-id", "old disposable identity\n")
        files.file("/var/lib/dbus/machine-id", "old disposable identity\n")
        files.file("/boot/placeholder", "disposable\n")
        files.file(
            "/assets/es_systems_gow_duckstation.cfg",
            "<systemList><system><name>psx</name>"
            "<command>fixture launcher</command></system></systemList>\n",
        )
        files.file(
            "/assets/es_systems_gow_xenia.cfg",
            "<systemList><system><name>xbox360</name>"
            "<command>fixture launcher</command></system></systemList>\n",
        )
        for name in ("roms", "bios"):
            (files.home / "userdata" / name).mkdir(parents=True)

    def __call__(
        self,
        command: Sequence[str],
        *,
        check: bool,
        env: Mapping[str, str] | None = None,
        timeout: int | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        """Supply external effects, never replace the state transition rules."""
        del env, timeout
        assert check
        if Path(command[0]).name == "tar":
            self.extractions += 1
            stage = Path(command[-1])
            shutil.copytree(self.archive, stage, dirs_exist_ok=True, symlinks=True)
            if self.damage == "extract":
                raise subprocess.CalledProcessError(2, command)
        elif command[1:] == ["/etc/init.d/S12populateshare", "start"]:
            self.populations += 1
            stage = self.files("/userdata").resolve(strict=True)
            system = stage / "system"
            (system / "data.version").write_text("43.1\n", encoding="utf-8")
            (system / "machine-id").write_text(
                "stable-fixture-identity\n", encoding="utf-8"
            )
            (system / "batocera.conf").write_text(
                "system.language=en_US\n", encoding="utf-8"
            )
            source = self.files("/usr/share/batocera/datainit/roms/new-system")
            shutil.copytree(source, stage / "roms/new-system", symlinks=True)
            if self.damage == "population":
                raise subprocess.CalledProcessError(7, command)
            if self.damage == "seed-bytes":
                (stage / "roms/new-system/subdir/demo.rom").write_bytes(b"damaged")
            elif self.damage == "seed-link":
                (stage / "roms/new-system/alias.rom").unlink()
                (stage / "roms/new-system/alias.rom").symlink_to("wrong.rom")
            elif self.damage == "identity":
                (system / "machine-id").write_bytes(b"")
            elif self.damage == "collision":
                (self.files.home / "userdata/saves").mkdir()
                (self.files.home / "userdata/saves/foreign").write_bytes(
                    b"concurrent content"
                )
        else:
            pytest.fail(f"Unexpected external command: {command!r}")
        return subprocess.CompletedProcess(command, 0, b"", b"")


@pytest.fixture
def population(
    files: ApplianceFiles, monkeypatch: pytest.MonkeyPatch
) -> PopulationBoundary:
    """Supply deterministic stock inputs while keeping all filesystem rules real."""
    boundary = PopulationBoundary(files)
    monkeypatch.setattr(runtime, "HERE", files("/assets"))
    monkeypatch.setattr(subprocess, "run", boundary)
    # Resolution only: these paths are consumed by the external command boundary.
    monkeypatch.setattr(shutil, "which", lambda name: "/fixture/bin/" + name)
    return boundary
