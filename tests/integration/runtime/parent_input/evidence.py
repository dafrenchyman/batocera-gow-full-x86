"""Retain private case evidence only after both owned actors retire."""

import os
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.host.qualification.parent_combined import validate_parent_combined


@contextmanager
def capture_parent_case(
    root: Path, destination: Path, *, stock: bool
) -> Iterator[None]:
    """Retain the original case files after either normal or failed teardown."""
    try:
        yield
    except BaseException as original:
        if not all(
            (root / name).is_file()
            for name in ("producer-cleanup.json", "consumer-cleanup.json")
        ):
            raise
        try:
            _publish_parent_case(root, destination, stock=False)
        except (OSError, ValueError, RuntimeError, AssertionError) as error:
            original.add_note(
                f"Parent failure evidence unavailable: {type(error).__name__}"
            )
        raise
    else:
        _publish_parent_case(root, destination, stock=stock)


def _publish_parent_case(root: Path, destination: Path, *, stock: bool) -> None:
    retain_private_case(root, stock=stock)
    for path in root.rglob("*"):
        if (
            path.is_file()
            and not path.is_symlink()
            and path.suffix in (".json", ".png", ".log", ".stdout", ".stderr")
        ):
            target = destination / path.relative_to(root)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            target.chmod(0o600)


def retain_private_case(root: Path, *, stock: bool) -> None:
    """Privatize observed JSON only after every owned consumer has retired."""
    assert not root.is_symlink()
    root.chmod(0o700)
    directories = {root}
    for path in root.rglob("*.json"):
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(descriptor)
            assert stat.S_ISREG(info.st_mode)
            assert info.st_nlink == 1
            assert info.st_uid in (os.getuid(), 1000)
            os.fchown(descriptor, os.getuid(), os.getgid())
            os.fchmod(descriptor, 0o600)
        finally:
            os.close(descriptor)
        directories.add(path.parent)
    for directory in directories:
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fchown(descriptor, os.getuid(), os.getgid())
            os.fchmod(descriptor, 0o700)
        finally:
            os.close(descriptor)
    if stock:
        validate_parent_combined(root)
