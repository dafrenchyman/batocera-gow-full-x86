"""Explicit builder tool execution and retained storage floor."""

import shutil
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path


def require_space(directory: Path, needed: int) -> None:
    """Refuse insufficient storage while retaining verified inputs."""
    free = shutil.disk_usage(directory).free
    if free < needed:
        msg = (
            f"insufficient storage: need {needed} remaining bytes, have {free}; "
            f"add {needed - free} bytes; verified input retained"
        )
        raise ValueError(msg)


def run(
    command: Sequence[str | Path],
    *,
    stdin_text: str | None = None,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute argv without a shell and propagate failures to its owner."""
    # Trusted tool argv is supplied by the builder/fixture boundary, never a shell.
    return subprocess.run(  # noqa: S603
        [str(arg) for arg in command], check=True, input=stdin_text, env=env, text=True
    )
