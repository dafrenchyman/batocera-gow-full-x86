"""Root creator inspection locks with one descriptor per complete snapshot."""

import contextlib
import fcntl
import os
import stat
import time
from collections.abc import Iterator
from pathlib import Path

from .admission import require_keyboard_observation, require_shortcut_observation

_KEYBOARD_INSPECTION_LOCK = "/run/gow-full-x86-native/keyboard-inspection.lock"
_SHORTCUT_INSPECTION_LOCK = "/run/gow-full-x86-native/shortcut-inspection.lock"
_SHORTCUT_STATE = "/run/gow-full-x86-native/shortcut-state.json"
_KEYBOARD_PRIVATE_MODE = 0o600
KEYBOARD_LOCK_TIMEOUT = 3.0
_ROOT = Path("/run/gow-full-x86-native")


def prepare_keyboard_inspection(root: Path = _ROOT) -> None:
    """Create the opt-in root lock before any published creator inspection."""
    descriptor = os.open(
        root / "keyboard-inspection.lock",
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
    finally:
        os.close(descriptor)


@contextlib.contextmanager
def native_keyboard_inspection() -> Iterator[None]:
    """Serialize opt-in creator duplication and independent all-process audits.

    The session owner must create the stable root0600 lock before diagnostic
    startup. This reader never creates or replaces it. Each scope opens its own
    file description so root threads and separate inspector processes serialize.
    Only lock acquisition waits, for at most three seconds. A creator mismatch
    is never retried or exempted.

    Raises:
        DiagnosticError: If lock authority changes or acquisition times out.
        OSError: If the existing lock cannot be safely opened.
    """
    with _creator_inspection(Path(_KEYBOARD_INSPECTION_LOCK)):
        yield


@contextlib.contextmanager
def stock_shortcut_inspection(root: Path | None = None) -> Iterator[None]:
    """Serialize shortcut publication before any optional keyboard lock.

    Args:
        root: The session owner's explicit runtime directory. Independent readers
            omit it and inspect only the fixed installed runtime.
    """
    path = (
        Path(_SHORTCUT_INSPECTION_LOCK)
        if root is None
        else root / "shortcut-inspection.lock"
    )
    state = Path(_SHORTCUT_STATE) if root is None else root / "shortcut-state.json"
    if not os.path.lexists(path) and not os.path.lexists(state):
        yield
        return
    with _creator_inspection(path, shortcut=True):
        yield


@contextlib.contextmanager
def _creator_inspection(path: Path, *, shortcut: bool = False) -> Iterator[None]:
    require = require_shortcut_observation if shortcut else require_keyboard_observation
    for parent in path.parents:
        info = parent.lstat()
        require(
            condition=stat.S_ISDIR(info.st_mode)
            and info.st_uid == 0
            and not info.st_mode & 0o022
        )
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    )
    try:
        info = os.fstat(descriptor)
        require(
            condition=stat.S_ISREG(info.st_mode)
            and info.st_uid == info.st_gid == 0
            and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == _KEYBOARD_PRIVATE_MODE
        )
        identity = info.st_dev, info.st_ino
        deadline = time.monotonic() + KEYBOARD_LOCK_TIMEOUT
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                require(condition=remaining > 0)
                time.sleep(min(0.01, remaining))
        require(
            condition=(path.lstat().st_dev, path.lstat().st_ino) == identity
            and os.fstat(descriptor).st_nlink == 1
        )
        yield
        require(
            condition=(path.lstat().st_dev, path.lstat().st_ino) == identity
            and os.fstat(descriptor).st_nlink == 1
        )
    finally:
        os.close(descriptor)
