"""Bounded private driver installation and original evidence collection."""

import base64
import os
import stat
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, cast

from batocera_gow.host.qualification.parent.contracts import (
    MAX_BYTES,
    MAX_FILES,
)

if TYPE_CHECKING:
    from collections.abc import Generator


def relative_path(name: str) -> Path:
    """Reject traversal and noncanonical paths before extracting trusted files."""
    path = Path(name)
    if path.is_absolute() or ".." in path.parts or not path.parts or str(path) != name:
        message = "Invalid relative file"
        raise ValueError(message)
    return path


def install_files(root: Path, files: dict[str, object]) -> None:
    """Install bounded regular driver/dependency files into the exclusive root."""
    if not files or len(files) > MAX_FILES:
        message = "Invalid driver file count"
        raise ValueError(message)
    total = 0
    for name, encoded in files.items():
        relative = relative_path(name)
        if relative.parts[0] not in ("src", "deps", "tests") or not isinstance(
            encoded, str
        ):
            message = "Invalid driver file"
            raise ValueError(message)
        data = base64.b64decode(encoded, validate=True)
        total += len(data)
        if total > MAX_BYTES:
            message = "Driver bundle exceeds bound"
            raise ValueError(message)
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        parent = target.parent
        while parent != root:
            parent.chmod(0o755)
            parent = parent.parent
        with target.open("xb") as stream:
            stream.write(data)
        # The enclosing root remains private; the explicitly mounted diagnostic
        # source files must also be readable after the receiver drops to UID 1000.
        target.chmod(0o644)


def collect_files(root: Path) -> dict[str, str]:
    """Return bounded regular observations, never sockets, binaries or dependencies."""
    result: dict[str, str] = {}
    total = 0
    descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def traversal_error(error: OSError) -> None:
        raise error

    try:
        # CPython fwalk is a generator that closes its owned directory FDs.
        # The stdlib annotation exposes only Iterator, omitting close().
        tree = cast(
            "Generator[tuple[str, list[str], list[str], int], None, None]",
            os.fwalk(
                ".", dir_fd=descriptor, follow_symlinks=False, onerror=traversal_error
            ),
        )
        with closing(tree):
            for directory, directories, filenames, directory_fd in tree:
                directories.sort()
                for name in sorted(filenames):
                    if Path(name).suffix not in (
                        ".json",
                        ".xml",
                        ".png",
                        ".log",
                        ".stdout",
                        ".stderr",
                    ):
                        continue
                    observed = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
                    if not stat.S_ISREG(observed.st_mode):
                        continue
                    if len(result) >= MAX_FILES:
                        message = "Parent-input evidence exceeds bound"
                        raise ValueError(message)
                    file_descriptor = os.open(
                        name,
                        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                        dir_fd=directory_fd,
                    )
                    with os.fdopen(file_descriptor, "rb") as stream:
                        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                            message = "Parent-input evidence is not regular"
                            raise ValueError(message)
                        data = stream.read(MAX_BYTES - total + 1)
                    total += len(data)
                    if total > MAX_BYTES:
                        message = "Parent-input evidence exceeds bound"
                        raise ValueError(message)
                    result[(Path(directory) / name).as_posix()] = base64.b64encode(
                        data
                    ).decode()
    finally:
        os.close(descriptor)
    return result
