"""Metadata fixtures."""

import ctypes
import subprocess
from collections.abc import (
    Iterator,
)
from typing import TYPE_CHECKING

import pytest

from batocera_gow.runtime.diagnostics.emulators.metadata import (
    identity as diagnostic_metadata_identity,
)

if TYPE_CHECKING:
    from _ctypes import CFuncPtr

    # Native callback pointers have no public generic ctypes annotation.
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]


class MetadataChild(subprocess.Popen[bytes]):
    """Use a real local child while shortening only its external wait deadline."""

    def wait(self, timeout: float | None = None) -> int:
        """Exercise metadata timeout and escalation without a five-second sleep."""
        return super().wait(timeout=0.1 if timeout in (1, 5) else timeout)


@pytest.fixture
def metadata_children() -> Iterator[list[subprocess.Popen[bytes]]]:
    """Reap children even if metadata parsing or an ownership assertion fails."""
    children: list[subprocess.Popen[bytes]] = []
    try:
        yield children
    finally:
        for child in children:
            if child.stdin is not None:
                child.stdin.close()
            if child.poll() is None:
                child.kill()
            child.wait(timeout=3)
            if child.stdout is not None:
                child.stdout.close()


class CoreLibrary:
    """Expose a local libretro information ABI without loading a stock core."""

    def __init__(self, name: bytes | None, version: bytes | None) -> None:
        """Keep the C callback and its backing byte strings alive during the query."""
        self.name: bytes | None
        self.version: bytes | None
        self.name, self.version = name, version

        def information(
            pointer: "_Pointer[diagnostic_metadata_identity.CoreInfo]",
        ) -> None:
            pointer.contents.library_name = self.name
            pointer.contents.library_version = self.version

        self.retro_get_system_info: CFuncPtr = ctypes.CFUNCTYPE(
            None, ctypes.POINTER(diagnostic_metadata_identity.CoreInfo)
        )(information)
