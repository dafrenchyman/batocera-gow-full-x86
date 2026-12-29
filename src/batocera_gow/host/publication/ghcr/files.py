"""Descriptor-relative admission of private GHCR input directories."""

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError

PRIVATE_FILE_MODE = 0o600
PRIVATE_DIRECTORY_MODE = 0o700
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


@contextmanager
def input_directory(path: Path) -> Iterator[int]:
    """Borrow a canonical descriptor and close it after the input operation."""
    try:
        descriptor = open_directory(path)
    except NativeError as error:
        message = "GHCR inputs require canonical absolute directories"
        raise ValueError(message) from error
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def open_input(directory: int, name: str) -> BinaryIO:
    """Open one no-follow regular input relative to the admitted directory."""
    return os.fdopen(os.open(name, _READ_FLAGS, dir_fd=directory), "rb")


@contextmanager
def scratch_directory(path: Path) -> Iterator[int]:
    """Borrow an exclusively owned private scratch directory descriptor."""
    with input_directory(path) as directory:
        info = os.fstat(directory)
        if (
            info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
        ):
            message = "GHCR scratch must be an owned mode-0700 directory"
            raise ValueError(message)
        yield directory
