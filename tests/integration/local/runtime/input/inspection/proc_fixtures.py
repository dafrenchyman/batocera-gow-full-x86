"""Proc fixtures."""

import contextlib
import json
import os
import stat
import subprocess
import sys
from collections.abc import Callable, Generator, Iterator
from pathlib import Path, PosixPath
from typing import Self

import pytest

import batocera_gow.runtime.input.ordinary as input_ordinary
from batocera_gow.common.records import record
from batocera_gow.runtime.diagnostics.input.inspection import (
    credentials,
    keyboard,
    legacy,
    native,
    package,
    publication,
    shortcut,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    devices as device_inspection,
)
from batocera_gow.runtime.diagnostics.input.inspection import (
    processes as diagnostic_processes,
)
from batocera_gow.runtime.input import inspection, processes
from tests.integration.local.native.observations.process_fixtures import close_child


class RuntimeFiles:
    """Real proc/package files with controlled kernel metadata and live handles."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Create proc-style files with controlled device and pidfd observations."""
        self.root: Path = root
        self.monkeypatch = monkeypatch
        self.status: dict[str, object] = {
            "pid": 1,
            "app_uid": 1000,
            "approved_process_ids": [22, 23],
        }
        self.init_identity: dict[str, object] | None = None
        self.dead: set[int] = set()
        self.writers: list[int] = []
        self.children: dict[int, subprocess.Popen[bytes]] = {}
        self.before_pin: Callable[[int], None] | None = None
        self.late_processes: list[int] = []
        self.final_relative: list[int] = [0, 1, 8]
        devices: dict[Path, os.stat_result] = {
            root / "dev/uinput": os.stat_result(
                (stat.S_IFCHR | 0o660, 5, 1, 1, 0, 0, 0, 0, 0, 0),
                {"st_rdev": os.makedev(10, 223)},
            )
        }
        self.devices = devices
        kernel_pidfd_open = os.pidfd_open
        (root / "opt/gow-full-x86").mkdir(parents=True)
        (root / "home/retro/userdata").mkdir(parents=True)
        (root / "userdata").symlink_to("/home/retro/userdata")
        (root / "run").mkdir()
        (root / "proc/self").mkdir(parents=True)
        (root / "proc/self/status").write_text("Seccomp:\t2\n", encoding="utf-8")
        source = b"packaged runtime fixture\n"
        (root / "opt/gow-full-x86/runtime.py").write_bytes(source)
        runtime_info = (root / "opt/gow-full-x86/runtime.py").stat()
        self.inventory: dict[str, object] = {
            "/opt/gow-full-x86/runtime.py": {
                "type": stat.S_IFREG,
                "mode": stat.S_IMODE(runtime_info.st_mode),
                # Match the container-root ownership modeled by ObservedPath.stat.
                "uid": 0,
                "gid": runtime_info.st_gid,
                "size": runtime_info.st_size,
                "link": "",
            }
        }
        self.process(7, 1, [1000], "/opt/gow-full-x86/input_worker.py")
        self.process(
            22,
            1,
            [0, 1000],
            "/opt/gow-full-x86/runtime.py",
            action="session",
        )
        self.process(
            23,
            22,
            [0, 1000],
            "batocera_gow.runtime.diagnostics.input.receiver.entrypoint",
        )
        self.publish()

        def pidfd_open(pid: int, flags: int = 0) -> int:
            if self.before_pin is not None:
                self.before_pin(pid)
            if pid in self.children:
                return kernel_pidfd_open(self.children[pid].pid, flags)
            if not (root / "proc" / str(pid)).is_dir():
                raise ProcessLookupError(pid)
            reader, writer = os.pipe()
            self.writers.append(writer)
            if pid in self.dead:
                os.write(writer, b"exited")
            return reader

        self._install_paths(monkeypatch)
        monkeypatch.setattr(os, "pidfd_open", pidfd_open)

    def _install_paths(self, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: C901 - filesystem discovery must preserve independent kernel and late-process observations.
        """Select the existing proc filesystem seam with typed live enumeration."""
        root, devices, late_processes = self.root, self.devices, self.late_processes

        class ObservedPath(PosixPath):
            """Supply device/owner observations unavailable to unprivileged hosts."""

            def stat(self, *, follow_symlinks: bool = True) -> os.stat_result:
                """Observe entry metadata with modeled device boundaries."""
                if self in devices:
                    return devices[self]
                info = super().stat(follow_symlinks=follow_symlinks)
                return os.stat_result(
                    (
                        info.st_mode & ~0o022 if self in root.parents else info.st_mode,
                        info.st_ino,
                        info.st_dev,
                        info.st_nlink,
                        0,
                        info.st_gid,
                        info.st_size,
                        info.st_atime,
                        info.st_mtime,
                        info.st_ctime,
                    )
                )

            def lstat(self) -> os.stat_result:
                """Keep root ownership modeling at the non-following syscall seam."""
                return self.stat(follow_symlinks=False)

            def iterdir(self) -> Generator[Self, None, None]:
                """Include a child born while this proc enumeration is underway."""
                seen: set[str] = set()
                for path in super().iterdir():
                    seen.add(path.name)
                    yield path
                if self == root / "proc":
                    for pid in late_processes:
                        if str(pid) not in seen:
                            yield self / str(pid)

        def observed_path(name: str) -> Path:
            path = Path(name)
            return ObservedPath(
                path if path.is_relative_to(root) else root / name.lstrip("/")
            )

        self.path = observed_path
        for module in (
            credentials,
            device_inspection,
            keyboard,
            legacy,
            native,
            package,
            diagnostic_processes,
            publication,
            shortcut,
        ):
            monkeypatch.setattr(module, "Path", observed_path)
        monkeypatch.setattr(inspection, "Path", observed_path)
        monkeypatch.setattr(processes, "Path", observed_path)
        monkeypatch.setattr(input_ordinary, "Path", observed_path)
        monkeypatch.setattr(
            shortcut, "ORDINARY_ROOT", observed_path("/run/gow-full-x86-native")
        )

        def load_route(node: str | None) -> dict[str, object] | None:
            return input_ordinary.load_route(
                node, root=observed_path("/run/gow-full-x86-native")
            )

        monkeypatch.setattr(shortcut, "load_route", load_route)
        original_open = os.open

        def observed_open(
            path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
            flags: int,
            mode: int = 0o777,
            *,
            dir_fd: int | None = None,
        ) -> int:
            if isinstance(path, str) and path.startswith("/dev/input/"):
                path = observed_path(path)
            return original_open(path=path, flags=flags, mode=mode, dir_fd=dir_fd)

        monkeypatch.setattr(os, "open", observed_open)

    def close(self) -> None:
        """Reap every owned child and close all streams even after a failed test."""
        with contextlib.ExitStack() as cleanup:
            for child in self.children.values():
                cleanup.callback(close_child, child)
            self.children.clear()
            for descriptor in self.writers:
                cleanup.callback(os.close, descriptor)
            self.writers.clear()

    def child(self, pid: int) -> subprocess.Popen[bytes]:
        """Back a proc candidate's pin with a real owned child kernel lifetime."""
        if pid in self.children:
            close_child(self.children.pop(pid))
        child = subprocess.Popen(  # noqa: S603 - fixed owned idle fixture.
            [
                sys.executable,
                str(Path(__file__).parents[3] / "processes/sleep_child.py"),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.children[pid] = child
        self.process(pid, 23, [1000], "/usr/bin/owned-native-child")
        (self.root / f"proc/{pid}/fd").mkdir(exist_ok=True)
        return child

    def publish(self) -> None:
        """Publish actual root-controlled status bytes for the inspector to parse."""
        path = self.root / "run/gow-full-x86-input-transport.json"
        path.write_text(json.dumps(self.status), encoding="utf-8")

    def process(  # noqa: PLR0913 - independent proc credentials, ancestry, argv and status mutations are explicit fixture inputs.
        self,
        pid: int,
        parent: int,
        groups: list[int],
        command: str,
        *,
        action: str = "",
        fields: dict[str, str] | None = None,
    ) -> None:
        """Write proc observations without replacing inspection decisions."""
        directory = self.root / "proc" / str(pid)
        directory.mkdir(exist_ok=True)
        credentials = {
            "Uid": "1000\t1000\t1000\t1000",
            "Gid": "1000\t1000\t1000\t1000",
            "Groups": " ".join(str(group) for group in groups),
            "CapInh": "0000000000000000",
            "CapPrm": "0000000000000000",
            "CapEff": "0000000000000000",
            "CapAmb": "0000000000000000",
            "CapBnd": "0000000000000000",
            "NoNewPrivs": "1",
            **(fields or {}),
        }
        (directory / "status").write_text(
            "".join(f"{key}:\t{value}\n" for key, value in credentials.items()),
            encoding="utf-8",
        )
        argv = ["python3"]
        if command.startswith("batocera_gow.runtime.diagnostics."):
            argv.extend(("-m", command))
        else:
            argv.append(command)
        if action:
            argv.append(action)
        (directory / "cmdline").write_bytes(
            b"\0".join(argument.encode() for argument in argv) + b"\0"
        )
        (directory / "stat").write_text(
            f"{pid} (fixture actor) S {parent} " + "0 " * 17 + f"{pid * 100}\n",
            encoding="utf-8",
        )

    def keyboard_lock(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Use real flock and model only the owned lock's root filesystem metadata."""
        lock = self.root / "run/gow-full-x86-native/keyboard-inspection.lock"
        lock.parent.mkdir()
        lock.touch(mode=0o600)
        identity = lock.stat().st_dev, lock.stat().st_ino
        original_fstat = os.fstat

        def root_fstat(descriptor: int) -> os.stat_result:
            info = original_fstat(descriptor)
            if (info.st_dev, info.st_ino) == identity:
                fields = list(info)
                fields[4] = fields[5] = 0
                return os.stat_result(fields)
            return info

        monkeypatch.setattr(os, "fstat", root_fstat)

    def inspect(self, extra: dict[str, object] | None = None) -> dict[str, object]:
        """Run the actual packaged inspector against the filesystem observations."""
        try:
            with self.monkeypatch.context() as guest:
                guest.setattr(os, "getpid", lambda: 99)
                return record(
                    package.inspect_runtime(
                        {
                            "uid": 1000,
                            "gid": 1000,
                            "inventory": self.inventory,
                            **(
                                {"native_init": self.init_identity}
                                if self.init_identity
                                else {}
                            ),
                            **(extra or {}),
                        }
                    )
                )
        finally:
            # The inspector owns pipe readers; this model owns their idle peers.
            # Release those peers before exact caller FD-baseline assertions.
            while self.writers:
                os.close(self.writers.pop())


@pytest.fixture
def runtime_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[RuntimeFiles]:
    """Keep all observed files and kernel-handle substitutes test-owned."""
    files = RuntimeFiles(tmp_path / "inspection", monkeypatch)
    try:
        yield files
    finally:
        files.close()
