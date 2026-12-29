"""Confine privileged startup effects and observe failed exec ownership."""

import errno
import json
import os
import pwd
import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Never

import pytest

from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session import entrypoint as runtime
from batocera_gow.runtime.session import identity as identity_owner

from .state_fixtures import ApplianceFiles


class StartupBoundary:
    """Supply disposable startup effects and observe the real exec boundary."""

    def __init__(
        self, files: ApplianceFiles, failure: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Prepare a synthetic appliance without starting external programs."""
        self.files: ApplianceFiles = files
        self.failure: str = failure
        self.shared: Path = files("/wolf-runtime")
        self.shared.mkdir()
        self.shared.chmod(0o750)
        self.metadata: Path = files("/run/gow-full-x86-session.json")
        self.metadata.parent.mkdir()
        (files.root / "tmp").mkdir()
        self.created_directories: list[Path] = []
        self.connections: list[int] = []
        self.captured_environments: list[dict[str, str]] = []
        self.original_mkdtemp: Callable[..., str] = tempfile.mkdtemp
        self.environment: dict[str, str] = {
            "PUID": str(os.getuid()),
            "PGID": str(os.getgid()),
            "XDG_RUNTIME_DIR": str(self.shared),
            "WAYLAND_DISPLAY": "wayland-fixture",
            "GOW_SETPRIV": "/fixture/setpriv",
            "GAMESCOPE_WIDTH": "1280",
            "GAMESCOPE_HEIGHT": "720",
            "GOW_FIXTURE_LABEL": "preserved-fixture-label",
        }
        monkeypatch.setattr(runtime, "HERE", files("/assets"))
        monkeypatch.setattr(runtime, "Path", files)
        monkeypatch.setattr(identity_owner, "Path", files)
        monkeypatch.setattr("batocera_gow.runtime.session.environment.Path", files)
        monkeypatch.setattr(tempfile, "mkdtemp", self.private_directory)
        monkeypatch.setattr(pwd, "getpwuid", self.existing_user)
        monkeypatch.setattr(shutil, "which", lambda name: "/fixture/" + name)
        monkeypatch.setattr(subprocess, "run", self.startup_command)
        monkeypatch.setattr(os, "execve", self.reject_exec)
        monkeypatch.setattr(os, "environ", self.environment)
        self.protected: Path | None = self.prepare_conflict()

    def private_directory(self, *, prefix: str, **options: str) -> str:
        """Redirect the API's temporary-directory operand into owned storage."""
        assert options == {"dir": str(Path("/") / "tmp")}
        directory = self.original_mkdtemp(prefix=prefix, dir=self.files.root)
        self.created_directories.append(Path(directory))
        return directory

    @staticmethod
    def existing_user(uid: int) -> pwd.struct_passwd:
        """Model an existing account with the current test identity."""
        return pwd.struct_passwd(
            ("session-user", "x", uid, os.getgid(), "", "/borrowed-home", "/bin/false")
        )

    def startup_command(
        self,
        command: Sequence[str],
        *,
        check: bool,
        env: Mapping[str, str] | None = None,
        timeout: int | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        """Model loader refresh, settings writes and external state population."""
        del timeout
        assert check
        if command[0] == "/sbin/ldconfig":
            assert "-X" in command
        elif Path(command[0]).name == "batocera-settings-set":
            assert command[1:4] == ["-f", "/boot/batocera-boot.conf", "es.resolution"]
            self.files.file(
                "/boot/batocera-boot.conf", "es.resolution=" + command[4] + "\n"
            )
        elif Path(command[0]).name == "init-state.sh":
            assert env is not None
            self.files.file("/initialized", "state initializer completed\n")
        else:
            pytest.fail(f"Unexpected startup command: {command!r}")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    def reject_exec(
        self,
        executable: str,
        arguments: Sequence[str],
        environment: Mapping[str, str],
    ) -> Never:
        """Observe privilege-drop inputs, then refuse the actual process handoff."""
        snapshot = dict(environment)
        self.captured_environments.append(snapshot)
        descriptor = int(snapshot["WAYLAND_SOCKET"])
        self.connections.append(descriptor)
        assert os.get_inheritable(descriptor)
        assert executable == "/fixture/setpriv"
        assert list(arguments) == [
            "/fixture/setpriv",
            "--reuid",
            str(os.getuid()),
            "--regid",
            str(os.getgid()),
            "--groups",
            str(os.getgid()),
            "--",
            str(self.files("/assets/session.sh")),
            "frontend",
            "--windowed",
        ]
        private = Path(snapshot["GOW_CHILD_RUNTIME"])
        assert json.loads(self.metadata.read_text(encoding="utf-8")) == {
            "runtime": str(private),
            "display": ":0",
            "xauthority": str(private / "Xauthority"),
            "puid": os.getuid(),
            "pgid": os.getgid(),
        }
        assert stat.S_IMODE(private.stat().st_mode) == 0o700
        assert stat.S_IMODE(self.metadata.stat().st_mode) == 0o644
        if self.failure == "replacement":
            self.metadata.rename(self.files.root / "displaced-metadata")
            self.metadata.write_bytes(b"foreign replacement metadata")
            private.rename(self.files.root / "displaced-runtime")
            private.mkdir()
            (private / "foreign").write_bytes(b"foreign replacement directory")
        raise OSError(errno.ENOEXEC, "fixture exec refused")

    def prepare_conflict(self) -> Path | None:
        """Install only the foreign object named by the failure scenario."""
        if self.failure == "metadata":
            self.metadata.write_bytes(b"foreign existing metadata")
        elif self.failure == "transient":
            protected = self.files.file("/foreign-transient", "operator-owned\n")
            link = self.files("/var/run/evmapy/merged.keys")
            link.parent.mkdir(parents=True)
            link.symlink_to(protected)
            return protected
        return None

    def invoke_failure(self) -> None:
        """Require the selected failure rather than swallowing an earlier error."""
        if self.failure == "transient":
            with pytest.raises(
                RuntimeError,
                match=r"unexpected transient symlink: .*/evmapy/merged\.keys",
            ):
                runtime.entrypoint(
                    ["frontend", "--windowed"],
                    ImageSelection("43.1", "generic", "xwayland-openbox"),
                )
            return
        expected: dict[str, tuple[type[OSError], int, str]] = {
            "metadata": (FileExistsError, errno.EEXIST, r"\[Errno 17\] File exists"),
            "wayland": (
                FileNotFoundError,
                errno.ENOENT,
                r"\[Errno 2\] No such file or directory",
            ),
            "exec": (OSError, errno.ENOEXEC, r"\[Errno 8\] fixture exec refused"),
            "replacement": (
                OSError,
                errno.ENOEXEC,
                r"\[Errno 8\] fixture exec refused",
            ),
        }
        exception, error_number, message = expected[self.failure]
        with pytest.raises(exception, match=message) as error:
            runtime.entrypoint(
                ["frontend", "--windowed"],
                ImageSelection("43.1", "generic", "xwayland-openbox"),
            )
        assert error.value.errno == error_number
        if self.failure in {"exec", "replacement"}:
            assert len(self.captured_environments) == 1

    def assert_transient_cleanup(self) -> None:
        """Check original allocations disappear while foreign replacements remain."""
        assert len(self.created_directories) == 1
        private = self.created_directories[0]
        if self.failure == "replacement":
            assert self.metadata.read_bytes() == b"foreign replacement metadata"
            assert (
                private / "foreign"
            ).read_bytes() == b"foreign replacement directory"
            assert (self.files.root / "displaced-metadata").is_file()
            assert (self.files.root / "displaced-runtime").is_dir()
        else:
            assert not private.exists()
            if self.failure == "metadata":
                assert self.metadata.read_bytes() == b"foreign existing metadata"
            else:
                assert not self.metadata.exists()
        if self.protected is not None:
            assert self.protected.read_text(encoding="utf-8") == "operator-owned\n"
            assert self.files("/var/run/evmapy/merged.keys").is_symlink()

    def assert_exec_cleanup(self) -> None:
        """Check child-only environment changes and closure of connected handles."""
        if self.captured_environments:
            child = self.captured_environments[0]
            assert child["HOME"] == "/userdata/system"
            assert child["USER"] == child["LOGNAME"] == "session-user"
            assert child["GOW_FIXTURE_LABEL"] == "preserved-fixture-label"
            assert child["GOW_DEBUG"] == self.environment["GOW_DEBUG"]
            assert child["XDG_RUNTIME_DIR"] == str(self.shared)
            assert "GOW_CHILD_RUNTIME" not in self.environment
            assert "WAYLAND_SOCKET" not in self.environment
        for descriptor in self.connections:
            with pytest.raises(
                OSError, match=r"\[Errno 9\] Bad file descriptor"
            ) as error:
                os.fstat(descriptor)
            assert error.value.errno == errno.EBADF
