"""Model external shortcut devices and processes with real owned files and peers."""

import os
import stat
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import override

import batocera_gow.runtime.input.shortcut.generation as input_shortcut_generation
from batocera_gow.runtime.input.sources import EventNode, Source, node_identity

MODULE = "tests.integration.local.runtime.input.shortcut.executable_fixtures.control"


@dataclass
class FinalFixture(Source):
    """Model only the external final device; keep its ordinary-file identity real."""

    path: Path
    identity: tuple[int, int] = field(init=False)

    def __post_init__(self) -> None:
        """Allocate an ordinary-file final boundary, never a kernel device."""
        self.path.write_bytes(b"unchanged-final")
        info = self.path.stat()
        self.identity = info.st_dev, info.st_ino
        self.reader = None
        self.node = object.__new__(EventNode)
        self.node.path = self.path

    @override
    def valid(self) -> bool:
        """Model the final kernel lifetime with an independently pinned inode."""
        info = self.path.stat()
        return self.identity == (info.st_dev, info.st_ino)

    @override
    def summary(self) -> dict[str, object]:
        """Keep this actual file identity unchanged across lifecycle operations."""
        return {"node": str(self.path), "identity": list(self.identity)}


class GenerationFixture(input_shortcut_generation.StockShortcutGeneration):
    """Replace kernel construction only, retaining observable file/FD ownership."""

    descriptor: int | None = None

    @property
    def resource(self) -> Path:
        """Name only the concrete resource owned by this generation."""
        return self.root / ("owned-generation-" + str(self.generation))

    @override
    def start(self) -> dict[str, object]:
        """Read the current configuration before allocating a real file and FD."""
        self.resource.write_bytes((self.root / "configuration").read_bytes())
        self.descriptor = os.open(self.resource, os.O_RDONLY | os.O_CLOEXEC)
        self.receipt = {"output": "usable"}
        if self.resource.read_bytes() == b"fail-after-allocation":
            message = "modeled external constructor failure"
            raise OSError(message)
        return self.state()

    @override
    def state(self) -> dict[str, object]:
        """Expose observed file contents rather than an echoed start request."""
        return {
            "schema": 1,
            "generation": self.generation,
            "phase": "running",
            "uid": self.uid,
            "gid": self.gid,
            "modeled_capabilities": self.resource.read_text(),
        }

    @override
    def close(self, *, fatal: bool = False) -> None:
        """Close the actual descriptor and remove only this generation's file."""
        del fatal  # This fixture models file ownership, not fatal kernel destruction.
        if self.closed:
            return
        self.closed = True
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None
            self.resource.unlink()


def run_client(path: Path, payload: bytes, mode: str) -> subprocess.Popen[bytes]:
    """Own one fixed fixture process without stdin or extra descriptors."""
    return subprocess.Popen(  # noqa: S603 - fixed local fixture executable and literal role.
        [sys.executable, "-m", MODULE, "client", str(path), payload.hex(), mode],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def reap(child: subprocess.Popen[bytes], *, check: bool = True) -> None:
    """Never leak a failed peer or its inherited pipe endpoints."""
    try:
        stdout, stderr = child.communicate(timeout=5)
        if check and child.returncode:
            raise RuntimeError((child.returncode, stdout, stderr))
    finally:
        if child.poll() is None:
            child.kill()
            child.communicate(timeout=5)
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()


class ProtocolKernel:
    """Model only input syscalls/publication around the real parent and helper."""

    def __init__(self, directory: Path) -> None:
        """Keep ordinary backing inodes separate from modeled input metadata."""
        self.directory = directory
        self.grant: tuple[int, int] | None = None
        self.notifications: list[str] = []
        self.real_stat = os.stat

    def mknod(self, *, path: str, mode: int, device: int, dir_fd: int) -> None:
        """Allocate an ordinary grant file, never a character device."""
        if (path, mode, device) != (
            "uinput",
            stat.S_IFCHR | 0o600,
            os.makedev(10, 223),
        ):
            raise AssertionError((path, mode, device))
        descriptor = os.open(
            path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600, dir_fd=dir_fd
        )
        try:
            info = os.fstat(descriptor)
            self.grant = info.st_dev, info.st_ino
        finally:
            os.close(descriptor)

    def stat(
        self,
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes] | int,
        *,
        dir_fd: int | None = None,
        follow_symlinks: bool = True,
    ) -> os.stat_result:
        """Corroborate the exact ordinary inode, changing only kernel fields."""
        reader = str(path) in (
            "/dev/input/event91",
            "/sys/class/input/input91/event91",
        )
        info = self.real_stat(
            self.directory / "reader" if reader else path,
            dir_fd=dir_fd,
            follow_symlinks=follow_symlinks,
        )
        creator = (info.st_dev, info.st_ino) == self.grant
        if not reader and not creator:
            return info
        values = list(info)
        values[0] = stat.S_IFCHR | 0o640
        return os.stat_result(
            values, {"st_rdev": os.makedev(10, 223) if creator else os.makedev(13, 91)}
        )

    def node_type(self) -> type[object]:
        """Bind ordinary backing files to the production EventNode dependency."""
        kernel = self

        class Node:
            def __init__(self, path: Path, devt: int, gid: int) -> None:
                del gid
                if str(path) != "/dev/input/event91" or devt != os.makedev(13, 91):
                    raise AssertionError((path, devt))
                self.path = path
                self.identity = node_identity(path.stat())
                os.chown(kernel.directory / "reader", 0, 1000)
                self.created = True

            def open(self) -> int:
                return os.open(kernel.directory / "reader", os.O_RDONLY | os.O_CLOEXEC)

            def close(self) -> None:
                if self.created:
                    (kernel.directory / "reader").unlink()
                    self.created = False

        return Node

    def publisher_type(self) -> type[object]:
        """Record modeled ADD/REMOVE only if the parent actually advertises."""
        kernel = self

        class Publisher:
            def __init__(
                self,
                *,
                syspath: Path,
                node: Path,
                devt: int,
                valid: object,
                required_class: str,
                _ignored_seat: str,
            ) -> None:
                del syspath, node, devt, valid, _ignored_seat
                if required_class != "ID_INPUT_KEY":
                    raise AssertionError(required_class)
                kernel.notifications.append("add")

            def close(self) -> None:
                kernel.notifications.append("remove")

        return Publisher


class ProtocolProcesses:
    """Launch the real helper protocol with explicit external stock models."""

    DEVNULL = subprocess.DEVNULL
    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(self, directory: Path, mode: str) -> None:
        """Retain one independently owned working directory and closed mode."""
        self.directory, self.mode = directory, mode
        self.children: list[subprocess.Popen[bytes]] = []

    def Popen(  # noqa: N802, PLR0913 - exact external subprocess boundary.
        self,
        args: list[str],
        *,
        env: Mapping[str, str],
        pass_fds: tuple[int, ...],
        stdin: int,
        stdout: int,
        start_new_session: bool = False,
    ) -> subprocess.Popen[bytes]:
        """Keep actual process/channel/credential ownership, not echoed receipts."""
        helper = [
            sys.executable,
            "-m",
            "tests.integration.local.runtime.input.worker.executable_fixtures.stock_service",
        ]
        if args[5] == "clear":
            helper.extend([*args[5:], str(self.directory)])
        else:
            reader = self.directory / "reader"
            if not reader.exists():
                reader.write_bytes(b"modeled kernel reader")
                os.chown(reader, 1000, 1000)
            helper.extend(
                [
                    args[5],
                    args[6],
                    str(self.directory),
                    str(self.directory / "outcome"),
                    self.mode,
                ]
            )
        with (self.directory / "helper.stderr").open("ab") as errors:
            process = subprocess.Popen(  # noqa: S603 - fixed maintained model helper with numeric descriptors.
                helper,
                env=env,
                pass_fds=pass_fds,
                stdin=stdin,
                stdout=stdout,
                stderr=errors,
                start_new_session=start_new_session,
            )
        self.children.append(process)
        return process
