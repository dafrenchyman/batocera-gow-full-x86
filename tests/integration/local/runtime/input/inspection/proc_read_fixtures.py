"""Proc read fixtures."""

import select
import signal
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path, PosixPath

import pytest

from tests.integration.local.runtime.input.inspection.proc_fixtures import RuntimeFiles


def schedule_native_proc_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    *,
    pid: int,
    stage: str,
    action: Callable[[], None],
) -> None:
    """Schedule an owned race at filesystem reads, leaving inspector rules real."""
    original_iterdir = PosixPath.iterdir
    original_read_text = PosixPath.read_text
    directory = runtime_files.root / f"proc/{pid}"
    creator_seen = False
    fired = False

    def fire_once() -> None:
        nonlocal fired
        if not fired:
            fired = True
            action()

    def iterdir(path: PosixPath) -> Iterator[Path]:
        nonlocal creator_seen
        if path == directory / "fd":
            creator_seen = True
            if stage == "creator":
                fire_once()
        return original_iterdir(path)

    def read_text(
        path: PosixPath,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        if path == directory / "stat" and stage == "identity" and creator_seen:
            fire_once()
        return original_read_text(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(PosixPath, "iterdir", iterdir)
    monkeypatch.setattr(PosixPath, "read_text", read_text)


def damage_optional_proc_read(
    *,
    runtime_files: RuntimeFiles,
    child: subprocess.Popen[bytes],
    pinned: list[int],
    stage: str,
    fault: str,
) -> None:
    """Apply one metadata fault after proving the original child pin is live."""
    assert len(pinned) == 1
    assert select.select(pinned, [], [], 0)[0] == []
    if fault in {"exit", "exited-permission"}:
        child.terminate()
        assert child.wait(timeout=5) == -signal.SIGTERM
        assert select.select(pinned, [], [], 0)[0] == pinned
    if fault in {"permission", "exited-permission"}:
        raise PermissionError(13, "owned proc observation denied")
    if fault in {"exit", "live-missing"}:
        path = runtime_files.root / "proc/71"
        if stage == "creator":
            (path / "fd").rmdir()
        else:
            (path / "stat").unlink()
