"""Original parent root capability, exclusive recovery use and retirement."""

import fcntl
import json
import os
import re
import secrets
import shutil
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.host.qualification.parent.contracts import (
    PRIVATE_DIRECTORY_MODE,
    PRIVATE_FILE_MODE,
    QUERY_BYTES,
    candidate_identity,
    record,
    recovery_remaining,
)
from batocera_gow.host.qualification.process import process_start_ticks


def private_write(path: Path, payload: bytes) -> None:
    """Publish once without following a fixture-created link or replacing evidence."""
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)


def pin_parent_run_root(
    root: Path,
    *,
    owner: str,
    image: str,
    build_id: str,
    required: int,
) -> dict[str, object]:
    """Create the original private capability before installing or starting a driver."""
    observed = root.stat()
    pin: dict[str, object] = {
        "schema": 1,
        "root": str(root),
        "device": observed.st_dev,
        "inode": observed.st_ino,
        "uid": os.geteuid(),
        "token": secrets.token_hex(32),
        "owner": owner,
        "image": image,
        "build_id": build_id,
        "required_cases": required,
        "creator_pid": os.getpid(),
        "creator_start": process_start_ticks(os.getpid()),
        "boot_id": Path("/proc/sys/kernel/random/boot_id")
        .read_text(encoding="utf-8")
        .strip(),
    }
    private_write(
        root / ".parent-owner.json", json.dumps(pin, sort_keys=True).encode() + b"\n"
    )
    private_write(root / ".parent-lock", b"")
    return pin


def private_json(path: Path) -> dict[str, object]:
    """Read one bounded regular record, refusing links at every owned path component."""
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink():
            message = "Parent recovery evidence traverses a link"
            raise ValueError(message)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(descriptor, "rb") as stream:
        observed = os.fstat(stream.fileno())
        if not stat.S_ISREG(observed.st_mode) or observed.st_size > QUERY_BYTES:
            message = "Parent recovery record is not bounded regular evidence"
            raise ValueError(message)
        payload = stream.read(QUERY_BYTES + 1)
    if len(payload) > QUERY_BYTES:
        message = "Parent recovery record exceeds finite bound"
        raise ValueError(message)
    return record(json.loads(payload))


@contextmanager
def retained_root(
    request: dict[str, object],
) -> Iterator[tuple[Path, dict[str, object]]]:
    """Borrow only the original private root capability under exclusive recovery use."""
    owner, image, build_id, required = candidate_identity(request)
    pin = record(request.get("root_pin"))
    root = Path(str(request.get("retained_remote_root", "")))
    if (
        # Original-root validation, not path creation.
        re.fullmatch(r"/tmp/gp-[A-Za-z0-9_-]+", str(root)) is None  # noqa: S108
        or pin.get("root") != str(root)
        or re.fullmatch(r"[0-9a-f]{64}", str(pin.get("token", ""))) is None
        or any(
            pin.get(key) != value
            for key, value in {
                "schema": 1,
                "owner": owner,
                "image": image,
                "build_id": build_id,
                "required_cases": required,
            }.items()
        )
        or any(
            type(pin.get(key)) is not int
            for key in ("device", "inode", "uid", "creator_pid")
        )
    ):
        message = "Original parent root capability required"
        raise ValueError(message)
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    lock: int | None = None
    try:
        observed = os.fstat(descriptor)
        if (
            (observed.st_dev, observed.st_ino, observed.st_uid)
            != (pin["device"], pin["inode"], pin["uid"])
            or observed.st_uid != os.geteuid()
            or stat.S_IMODE(observed.st_mode) != PRIVATE_DIRECTORY_MODE
        ):
            message = "Original parent root identity changed"
            raise RuntimeError(message)
        marker = os.stat(".parent-owner.json", dir_fd=descriptor, follow_symlinks=False)
        if (
            not stat.S_ISREG(marker.st_mode)
            or marker.st_uid != os.geteuid()
            or stat.S_IMODE(marker.st_mode) != PRIVATE_FILE_MODE
            or marker.st_nlink != 1
            or private_json(root / ".parent-owner.json") != pin
        ):
            message = "Original parent root capability changed"
            raise RuntimeError(message)
        lock = os.open(".parent-lock", os.O_RDWR | os.O_NOFOLLOW, dir_fd=descriptor)
        lock_identity = os.fstat(lock)
        if (
            not stat.S_ISREG(lock_identity.st_mode)
            or lock_identity.st_uid != os.geteuid()
            or stat.S_IMODE(lock_identity.st_mode) != PRIVATE_FILE_MODE
            or lock_identity.st_nlink != 1
        ):
            message = "Original parent recovery lock changed"
            raise RuntimeError(message)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        boot = (
            Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
        )
        creator = pin["creator_pid"]
        if not isinstance(creator, int) or creator <= 0:
            message = "Original parent creator identity required"
            raise ValueError(message)
        if pin.get("boot_id") == boot and process_start_ticks(creator) == pin.get(
            "creator_start"
        ):
            message = "Original parent driver request is still in use"
            raise RuntimeError(message)
        yield root, pin
    finally:
        if lock is not None:
            os.close(lock)
        os.close(descriptor)


def remove_original_root(
    root: Path,
    identity: tuple[int, int],
    *,
    message: str,
    follow_symlinks: bool,
    deadline: float | None = None,
) -> None:
    """Recheck the original inode immediately before retiring its unused root."""
    observed = root.stat(follow_symlinks=follow_symlinks)
    if (observed.st_dev, observed.st_ino) != identity:
        raise RuntimeError(message)
    if deadline is not None:
        recovery_remaining(deadline)
    shutil.rmtree(root)


def create_parent_root(
    *,
    owner: str,
    image: str,
    build_id: str,
    required: int,
) -> tuple[Path, os.stat_result, dict[str, object]]:
    """Allocate the short private root and pin it before installing driver files."""
    root = Path(tempfile.mkdtemp(prefix="gp-", dir="/tmp"))
    identity = root.stat()
    root_pin = pin_parent_run_root(
        root=root,
        owner=owner,
        image=image,
        build_id=build_id,
        required=required,
    )
    return root, identity, root_pin
