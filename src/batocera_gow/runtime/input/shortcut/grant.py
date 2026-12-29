"""Own pinned private stock working state and one constructor grant."""

import os
import secrets
import stat
from pathlib import Path

from batocera_gow.runtime.input.sources import node_identity


def prepare_shortcut_directory(*, uid: int, gid: int, run: Path = Path("/run")) -> None:
    """Create absent stock working state without adopting or clearing foreign files."""
    descriptor = os.open(
        run, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        info = os.fstat(descriptor)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = (
                "Shortcut working state requires the root-controlled run directory"
            )
            raise RuntimeError(message)
        created = False
        try:
            os.mkdir(path="evmapy", mode=0o700, dir_fd=descriptor)
            created = True
        except FileExistsError:
            pass
        child = os.open(
            path="evmapy",
            flags=os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=descriptor,
        )
        try:
            if created:
                os.fchown(child, uid, gid)
            owned = os.fstat(child)
            if (owned.st_uid, owned.st_gid) != (uid, gid) or owned.st_mode & 0o022:
                message = "Refusing foreign stock shortcut working state"
                raise RuntimeError(message)
        finally:
            os.close(child)
    finally:
        os.close(descriptor)


class PrivateGrant:
    """Own a root-private outer directory and one app-owned temporary alias."""

    def __init__(self, root: Path, uid: int, gid: int) -> None:
        """Allocate only fresh nodes beneath the pinned root runtime directory."""
        self.outer = root / ("shortcut-grant-" + secrets.token_hex(12))
        self.inner = self.outer / "inner"
        self.directory: int | None = None
        self.identity: tuple[int, int, int] | None = None
        self.inner_identity: tuple[int, int] | None = None
        self.closed = False
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            message = "Shortcut grant requires a root-controlled runtime"
            raise RuntimeError(message)
        self.outer.mkdir(mode=0o700)
        self.outer_identity = node_identity(self.outer.lstat())
        try:
            self.inner.mkdir(mode=0o700)
            self.directory = os.open(
                self.inner, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            inner = os.fstat(self.directory)
            self.inner_identity = inner.st_dev, inner.st_ino
            self.mount_id = self._mount_id()
            os.mknod(
                path="uinput",
                mode=stat.S_IFCHR | 0o600,
                device=os.makedev(10, 223),
                dir_fd=self.directory,
            )
            self.identity = node_identity(os.stat("uinput", dir_fd=self.directory))
            os.chown(path="uinput", uid=uid, gid=gid, dir_fd=self.directory)
            os.fchown(self.directory, uid, gid)
            self.validate()
        except BaseException:
            self.close()
            raise

    def _mount_id(self) -> str:
        fields = dict(
            line.split(":", 1)
            for line in Path(f"/proc/self/fdinfo/{self.directory}")
            .read_text()
            .splitlines()
            if ":" in line
        )
        return fields["mnt_id"].strip()

    def validate(self) -> None:
        """Refuse substituted grant directories or node identity."""
        if self.directory is None:
            message = "Shortcut grant directory is closed"
            raise RuntimeError(message)
        info = os.fstat(self.directory)
        if (
            node_identity(self.outer.lstat()) != self.outer_identity
            or (info.st_dev, info.st_ino) != self.inner_identity
            or self._mount_id() != self.mount_id
            or node_identity(os.stat("uinput", dir_fd=self.directory)) != self.identity
        ):
            message = "Shortcut grant identity changed"
            raise RuntimeError(message)

    def revoke(self) -> None:
        """Require the child's unlink, then close the parent's last directory FD."""
        if self.directory is None:
            return
        if os.path.lexists(self.inner / "uinput"):
            message = "Shortcut child did not unlink its temporary grant"
            raise RuntimeError(message)
        os.close(self.directory)
        self.directory = None

    def close(self) -> None:
        """Remove only the exact owned alias and empty pinned directories."""
        if self.closed:
            return
        try:
            if self.inner_identity is not None:
                info = self.inner.lstat()
                if (info.st_dev, info.st_ino) != self.inner_identity:
                    message = "Shortcut grant inner directory was replaced"
                    raise RuntimeError(message)
                os.chown(self.inner, 0, 0, follow_symlinks=False)
                node = self.inner / "uinput"
                if os.path.lexists(node):
                    if (
                        self.identity is None
                        or node_identity(node.lstat()) != self.identity
                    ):
                        message = "Shortcut grant alias was replaced"
                        raise RuntimeError(message)
                    node.unlink()
                self.inner.rmdir()
                self.inner_identity = None
            if node_identity(self.outer.lstat()) != self.outer_identity:
                message = "Shortcut grant outer directory was replaced"
                raise RuntimeError(message)
            self.outer.rmdir()
            self.closed = True
        finally:
            if self.directory is not None:
                os.close(self.directory)
                self.directory = None
