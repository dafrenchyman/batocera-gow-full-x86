"""Pinned native state allocation, admission and removal."""

import os
import re
import shutil
from contextlib import suppress
from pathlib import Path

from batocera_gow.common.files import identity, open_directory, read_at, write_at
from batocera_gow.common.records import NativeError
from batocera_gow.runtime.diagnostics.emulators.renderer.contract import ProviderError

MOUNTINFO_PREFIX_FIELDS = 6


def validate_shared_root(
    root: Path,
    local_root: str,
    mounts: list[dict[str, object]],
    local_identity: list[int],
    protected: list[str],
) -> list[int]:
    """Validate actual root backing and protected overlap before any write."""
    descriptor = open_directory(root)
    try:
        info = os.fstat(descriptor)
        pin = identity(info)
        if (info.st_uid != 0 and info.st_uid != os.geteuid()) or info.st_mode & 0o022:
            msg = "Shared state root has unsafe ownership/mode"
            raise NativeError(msg)
    finally:
        os.close(descriptor)
    mapping = [
        m
        for m in mounts
        if m.get("Destination") == local_root
        and m.get("Source") == str(root)
        and m.get("Type") == "bind"
        and m.get("RW") is True
    ]
    if len(mapping) != 1 or local_identity != pin[:2]:
        msg = "Host/local Wolf shared backing is not proven"
        raise NativeError(msg)
    test_parent = root / "test-runs"
    if test_parent.resolve() != test_parent:
        msg = "Owned test-runs parent is symlinked"
        raise NativeError(msg)
    for name in protected:
        path = Path(name)
        if not path.is_absolute() or ".." in path.parts:
            msg = "Protected root is not an absolute literal"
            raise NativeError(msg)
        # Existing authorized content binds may use a host symlink. Resolve only
        # on this Docker host for overlap refusal; never mutate that target.
        canonical = path.resolve()
        if canonical.is_relative_to(test_parent) or test_parent.is_relative_to(
            canonical
        ):
            msg = "Test state overlaps protected state/content"
            raise NativeError(msg)
    return pin


def retention_target_identity() -> dict[str, str]:
    """Observe the machine separately from public SSH qualification identity."""
    directory = open_directory(Path("/etc"))
    try:
        machine = read_at(directory, "machine-id", 128).decode("ascii").strip()
    finally:
        os.close(directory)
    if re.fullmatch(r"[a-f0-9]{32}", machine) is None:
        message = "Original retention target machine identity is unavailable"
        raise NativeError(message)
    return {"machine_id": machine}


class OwnedState:
    """One exclusively allocated home below a verified shared Wolf root."""

    def __init__(self, root: Path, run_id: str, token: str, uid: int, gid: int) -> None:
        """Bind owned identity and non-root credentials without effects."""
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{15,95}", run_id):
            msg = "Invalid native run identity"
            raise NativeError(msg)
        self.root: Path
        self.run_id: str
        self.token: str
        self.uid: int
        self.gid: int
        self.root, self.run_id, self.token = root, run_id, token
        self.uid, self.gid = uid, gid
        self.path: Path = root / "test-runs" / run_id

    def allocate(self) -> dict[str, object]:
        """Allocate exclusively and remove pinned partial state if setup fails."""
        root = open_directory(self.root)
        try:
            with suppress(FileExistsError):
                os.mkdir("test-runs", 0o711, dir_fd=root)
            parent = os.open(
                "test-runs",
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=root,
            )
            try:
                parent_info = os.fstat(parent)
                if parent_info.st_uid != os.geteuid() or parent_info.st_mode & 0o022:
                    msg = "Unsafe test-runs parent"
                    raise NativeError(msg)
                home = -1
                allocated = False
                completed = False
                try:
                    os.mkdir(self.run_id, 0o750, dir_fd=parent)
                    allocated = True
                    home = os.open(
                        self.run_id,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=parent,
                    )
                    os.fchown(home, self.uid, self.gid)
                    write_at(home, ".native-owner", self.token.encode())
                    os.mkdir(".native-control", 0o755, dir_fd=home)
                    os.mkdir(".native-evidence", 0o700, dir_fd=home)
                    os.chown(
                        ".native-evidence",
                        self.uid,
                        self.gid,
                        dir_fd=home,
                        follow_symlinks=False,
                    )
                    result: dict[str, object] = {
                        "root": identity(os.fstat(root)),
                        "parent": identity(parent_info),
                        "home": identity(os.fstat(home)),
                        "control": identity(
                            os.stat(
                                ".native-control", dir_fd=home, follow_symlinks=False
                            )
                        ),
                        "evidence": identity(
                            os.stat(
                                ".native-evidence", dir_fd=home, follow_symlinks=False
                            )
                        ),
                        "marker": identity(
                            os.stat(".native-owner", dir_fd=home, follow_symlinks=False)
                        ),
                    }
                    completed = True
                    return result
                finally:
                    try:
                        if allocated and not completed:
                            if home < 0:
                                os.rmdir(self.run_id, dir_fd=parent)
                            elif identity(
                                os.stat(
                                    self.run_id, dir_fd=parent, follow_symlinks=False
                                )
                            ) == identity(os.fstat(home)):
                                shutil.rmtree(self.run_id, dir_fd=parent)
                            else:
                                msg = (
                                    "Partial native state identity changed "
                                    "before cleanup"
                                )
                                raise NativeError(msg)
                    finally:
                        if home >= 0:
                            os.close(home)
            finally:
                os.close(parent)
        finally:
            os.close(root)

    def _check_marker(self, home: int, pin: dict[str, object]) -> None:
        """Check the pinned home and private owner marker through one live fd."""
        if identity(os.fstat(home)) != pin.get("home"):
            msg = "Home changed while validating marker"
            raise NativeError(msg)
        if (
            identity(os.stat(".native-owner", dir_fd=home, follow_symlinks=False))
            != pin.get("marker")
            or read_at(home, ".native-owner", 4096) != self.token.encode()
        ):
            msg = "Native state marker changed"
            raise NativeError(msg)

    def checked(self, pin: dict[str, object]) -> int:
        """Revalidate the complete pinned path and ownership marker."""
        paths = (
            (self.root, "root"),
            (self.path.parent, "parent"),
            (self.path, "home"),
            (self.path / ".native-control", "control"),
            (self.path / ".native-evidence", "evidence"),
        )
        for path, key in paths:
            descriptor = open_directory(path)
            try:
                if identity(os.fstat(descriptor)) != pin.get(key):
                    message = "Native state identity changed: " + key
                    raise NativeError(message)
            finally:
                os.close(descriptor)
        home = open_directory(self.path)
        try:
            self._check_marker(home, pin)
        except BaseException:
            os.close(home)
            raise
        return home

    def checked_evidence(self, home: int, pin: dict[str, object]) -> int:
        """Open the exact allocated evidence directory beneath the checked home."""
        evidence = os.open(
            ".native-evidence",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=home,
        )
        admitted = False
        try:
            admitted = identity(os.fstat(evidence)) == pin.get("evidence")
        finally:
            if not admitted:
                os.close(evidence)
        if not admitted:
            message = "Provider evidence allocation changed"
            raise ProviderError(message)
        return evidence

    def remove(self, pin: dict[str, object]) -> None:
        """Remove pinned state only after the caller has proved native absence."""
        for line in (
            Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        ):
            fields = line.split()
            if len(fields) < MOUNTINFO_PREFIX_FIELDS:
                msg = "Cannot qualify cleanup mount boundaries"
                raise NativeError(msg)
            name = re.sub(
                r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), fields[4]
            )
            if Path(name).is_relative_to(self.path):
                msg = "Nested mount forbids recursive state removal"
                raise NativeError(msg)
        descriptor = self.checked(pin)
        os.close(descriptor)
        parent = open_directory(self.path.parent)
        try:
            if identity(os.fstat(parent)) != pin.get("parent"):
                msg = "Parent changed before removal"
                raise NativeError(msg)
            if identity(
                os.stat(self.run_id, dir_fd=parent, follow_symlinks=False)
            ) != pin.get("home"):
                msg = "Home replaced before removal"
                raise NativeError(msg)
            if not shutil.rmtree.avoids_symlink_attacks:
                msg = "Platform lacks descriptor-safe recursive removal"
                raise NativeError(msg)
            shutil.rmtree(self.run_id, dir_fd=parent)
        finally:
            os.close(parent)
