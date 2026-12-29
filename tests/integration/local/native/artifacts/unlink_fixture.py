"""Kernel unlink refusal at owned temporary artifact cleanup."""

import os
from pathlib import Path

import pytest


def deny_temporary_unlink(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    """Return a genuine kernel unlink failure only at temporary-file cleanup."""
    blocker = root / "unlink-is-directory"
    blocker.mkdir(mode=0o700)
    unlink = os.unlink

    def denied(path: str | os.PathLike[str], *, dir_fd: int | None = None) -> None:
        if dir_fd is not None and str(path).startswith("."):
            unlink(blocker)
        unlink(path, dir_fd=dir_fd)

    monkeypatch.setattr(os, "unlink", denied)
