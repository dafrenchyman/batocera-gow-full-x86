"""Generated controller database ownership, reentry and substitution refusals."""

import os
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path
from unittest.mock import patch

import pytest

from .fixture_state import FIXTURES, MountedState, ReplacementState, command, snapshot

pytestmark = pytest.mark.runtime


class TestState:
    """Exercise the production state initializer with one owned mount fixture."""

    fixture: MountedState  # pyright: ignore[reportUninitializedInstanceVariable]

    @pytest.fixture(autouse=True)
    def state(self, mounted_state: MountedState) -> None:
        """Borrow the concrete state without copying its mutable fields."""
        self.fixture = mounted_state

    def test_uid1000_stock_writer_keeps_generated_database_in_userdata(self) -> None:
        """Uid1000 stock writer keeps generated database in userdata."""
        self.fixture.uid = self.fixture.gid = 1000
        self.fixture.base.chmod(0o755)
        package = self.fixture.base / "configgen"
        package.mkdir()
        (package / "__init__.py").touch()
        with tarfile.open("/stock-root.tar") as archive:
            for name in (
                "controller.py",
                "input.py",
                "exceptions.py",
                "batoceraPaths.py",
            ):
                member = archive.getmember(
                    "./usr/lib/python3.12/site-packages/configgen/" + name
                )
                assert member.isfile()
                assert member.size < 65536
                stream = archive.extractfile(member)
                assert stream is not None
                with stream:
                    (package / name).write_bytes(stream.read(65536))
        writer = self.fixture.base / "write-controller-db.py"
        shutil.copyfile(FIXTURES / "write_controller_db.py", writer)
        arguments = [
            "setpriv",
            "--reuid=1000",
            "--regid=1000",
            "--clear-groups",
            sys.executable,
            str(writer),
        ]
        # The real stock writer cannot create its output in root:root0755.
        # Fixed argv runs the unchanged stock writer with disposable app identity.
        refused = subprocess.run(  # noqa: S603
            arguments,
            capture_output=True,
            check=False,
        )
        assert refused.returncode != 0
        assert b"PermissionError" in refused.stderr
        self.fixture.initializer().run()
        parent_before = self.fixture.resources.stat()
        command(*arguments)
        expected = b"fixture-guid,Fixture Pad,platform:Linux,start:b7,"
        assert self.fixture.database.read_bytes() == expected
        generated = self.fixture.database.resolve(strict=True)
        assert generated.is_relative_to(self.fixture.final)
        assert (generated.stat().st_uid, generated.stat().st_gid) == (1000, 1000)
        original = (generated.stat().st_ino, generated.stat().st_mtime_ns)
        self.fixture.initializer().run()
        assert self.fixture.database.read_bytes() == expected
        assert (generated.stat().st_ino, generated.stat().st_mtime_ns) == original
        assert (parent_before.st_uid, parent_before.st_gid) == (0, 0)
        assert stat.S_IMODE(parent_before.st_mode) == 0o755
        parent_after = self.fixture.resources.stat()
        assert (parent_after.st_uid, parent_after.st_gid, parent_after.st_mode) == (
            parent_before.st_uid,
            parent_before.st_gid,
            parent_before.st_mode,
        )
        assert {
            key: value
            for key, value in snapshot(self.fixture.resources).items()
            if key != "gamecontrollerdb.txt"
        } == self.fixture.resource_before
        self.fixture.unchanged_external()

    def test_existing_stock_destination_collisions_are_preserved(self) -> None:
        """Existing stock destination collisions are preserved."""
        self.fixture.initializer().run()
        target = self.fixture.database.resolve(strict=True)
        self.fixture.database.unlink()
        for kind in ("file", "directory", "symlink", "foreign-link"):
            if kind == "file":
                self.fixture.database.write_bytes(b"preserve existing stock file")
            elif kind == "directory":
                self.fixture.database.mkdir()
                (self.fixture.database / "keep").write_bytes(b"preserve directory")
            elif kind == "symlink":
                self.fixture.database.symlink_to(
                    self.fixture.resources / "stock-resource"
                )
            else:
                self.fixture.database.symlink_to(target)
                os.lchown(self.fixture.database, self.fixture.uid, self.fixture.gid)
            info = self.fixture.database.lstat()
            with pytest.raises(RuntimeError):
                self.fixture.initializer().run()
            assert self.fixture.database.lstat().st_ino == info.st_ino
            if kind == "file":
                assert (
                    self.fixture.database.read_bytes()
                    == b"preserve existing stock file"
                )
                self.fixture.database.unlink()
            elif kind == "directory":
                assert (
                    self.fixture.database / "keep"
                ).read_bytes() == b"preserve directory"
                (self.fixture.database / "keep").unlink()
                self.fixture.database.rmdir()
            else:
                expected = (
                    self.fixture.resources / "stock-resource"
                    if kind == "symlink"
                    else target
                )
                assert str(self.fixture.database.readlink()) == str(expected)
                assert self.fixture.database.lstat().st_uid == info.st_uid
                self.fixture.database.unlink()
            assert target.read_bytes() == b""
        self.fixture.unchanged_external()

    def test_generated_database_symlink_and_hardlink_escapes_are_preserved(
        self,
    ) -> None:
        """Generated database symlink and hardlink escapes are preserved."""
        self.fixture.initializer().run()
        target = self.fixture.database.resolve(strict=True)
        target.unlink()
        outside = self.fixture.home / "keep"
        outside.write_bytes(b"unrelated user data")
        os.chown(outside, self.fixture.uid, self.fixture.gid)
        for kind in ("symlink", "hardlink", "directory", "fifo", "foreign-owner"):
            if kind == "symlink":
                target.symlink_to(outside)
            elif kind == "hardlink":
                os.link(outside, target)
            elif kind == "directory":
                target.mkdir()
            elif kind == "fifo":
                os.mkfifo(target)
            else:
                target.write_bytes(b"foreign file")
            info = target.lstat()
            with pytest.raises(RuntimeError):
                self.fixture.initializer().run()
            assert target.lstat().st_ino == info.st_ino
            assert outside.read_bytes() == b"unrelated user data"
            if kind == "directory":
                target.rmdir()
            else:
                target.unlink()
        self.fixture.unchanged_external()

    def test_generated_database_directory_escape_is_preserved(self) -> None:
        """Generated database directory escape is preserved."""
        self.fixture.initializer().run()
        target = self.fixture.database.resolve(strict=True)
        outside = self.fixture.home / "keep"
        outside.mkdir()
        sentinel = outside / "gamecontrollerdb.txt"
        sentinel.write_bytes(b"unrelated user data")
        for directory in (target.parent, target.parent.parent):
            original = self.fixture.home / "original"
            directory.rename(original)
            directory.symlink_to(outside)
            with pytest.raises(RuntimeError):
                self.fixture.initializer().run()
            assert directory.is_symlink()
            assert sentinel.read_bytes() == b"unrelated user data"
            directory.unlink()
            original.rename(directory)
        self.fixture.unchanged_external()

    def test_created_directory_substitution_does_not_chown_foreign_targets(
        self,
    ) -> None:
        """Created directory substitution does not chown foreign targets."""
        self.fixture.initializer().run()
        target = self.fixture.database.resolve(strict=True)
        generated = target.parent.parent
        real_mkdir = os.mkdir
        for name in (generated.name, target.parent.name):
            shutil.rmtree(generated)
            outside = self.fixture.base / ("foreign-" + name)
            outside.mkdir()
            (outside / "gamecontrollerdb.txt").write_bytes(b"foreign database")
            before = snapshot(outside)
            directory = generated if name == generated.name else target.parent
            state = ReplacementState()

            def replace_after_creation(
                path: str | os.PathLike[str],
                mode: int = 0o777,
                *,
                dir_fd: int | None = None,
                context: tuple[str, Path, Path, ReplacementState] = (
                    name,
                    directory,
                    outside,
                    state,
                ),
            ) -> None:
                name, directory, outside, state = context
                real_mkdir(path, mode, dir_fd=dir_fd)
                if Path(path).name == name:
                    state.displaced = self.fixture.replace_directory_as_app(
                        directory, outside
                    )

            descriptors = set(Path("/proc/self/fd").iterdir())
            try:
                with (
                    patch.object(os, "mkdir", replace_after_creation),
                    pytest.raises(RuntimeError),
                ):
                    self.fixture.initializer().prepare_generated_controller_db()
                assert state.displaced is not None
                assert directory.is_symlink()
                assert snapshot(outside) == before
                assert set(Path("/proc/self/fd").iterdir()) == descriptors
            finally:
                if state.displaced is not None:
                    directory.unlink()
                    state.displaced.rename(directory)
        self.fixture.unchanged_external()

    def test_opened_ancestor_substitution_cannot_redirect_root_file_creation(
        self,
    ) -> None:
        """Opened ancestor substitution cannot redirect root file creation."""
        self.fixture.initializer().run()
        target = self.fixture.database.resolve(strict=True)
        real_open = os.open
        for directory in (
            self.fixture.final / "system",
            target.parent.parent,
            target.parent,
        ):
            target.unlink()
            outside = self.fixture.base / ("foreign-" + directory.name)
            outside_target = outside / target.relative_to(directory)
            outside_target.parent.mkdir(parents=True, exist_ok=True)
            before = snapshot(outside)
            state = ReplacementState()

            def replace_before_creation(
                path: str | os.PathLike[str],
                flags: int,
                mode: int = 0o777,
                *,
                dir_fd: int | None = None,
                context: tuple[Path, Path, ReplacementState] = (
                    directory,
                    outside,
                    state,
                ),
            ) -> int:
                directory, outside, state = context
                if Path(path).name == target.name and flags & os.O_CREAT:
                    state.displaced = self.fixture.replace_directory_as_app(
                        directory, outside
                    )
                return real_open(path, flags, mode, dir_fd=dir_fd)

            descriptors = set(Path("/proc/self/fd").iterdir())
            try:
                with (
                    patch.object(os, "open", replace_before_creation),
                    pytest.raises(RuntimeError),
                ):
                    self.fixture.initializer().prepare_generated_controller_db()
                assert state.displaced is not None
                assert directory.is_symlink()
                assert snapshot(outside) == before
                assert set(Path("/proc/self/fd").iterdir()) == descriptors
            finally:
                if state.displaced is not None:
                    directory.unlink()
                    state.displaced.rename(directory)
        self.fixture.unchanged_external()

    def test_generated_database_preparation_closes_descriptors_on_success(self) -> None:
        """Generated database preparation closes descriptors on success."""
        self.fixture.initializer().run()
        descriptors = set(Path("/proc/self/fd").iterdir())
        self.fixture.initializer().prepare_generated_controller_db()
        assert set(Path("/proc/self/fd").iterdir()) == descriptors
        target = self.fixture.database.resolve(strict=True)
        target.unlink()
        self.fixture.initializer().prepare_generated_controller_db()
        assert set(Path("/proc/self/fd").iterdir()) == descriptors
        assert target.read_bytes() == b""
        self.fixture.unchanged_external()

    def test_unsafe_stock_directory_is_refused_without_permission_changes(self) -> None:
        """Unsafe stock directory is refused without permission changes."""
        self.fixture.initializer().run()
        for uid, gid, mode in (
            (self.fixture.uid, self.fixture.gid, 0o755),
            (0, 0, 0o777),
        ):
            os.chown(self.fixture.resources, uid, gid)
            self.fixture.resources.chmod(mode)
            with pytest.raises(RuntimeError):
                self.fixture.initializer().run()
            info = self.fixture.resources.stat()
            assert (info.st_uid, info.st_gid) == (uid, gid)
            assert stat.S_IMODE(info.st_mode) == mode
        self.fixture.unchanged_external()
