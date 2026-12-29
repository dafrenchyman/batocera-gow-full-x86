"""Owned process and procfs transitions for standalone-launch fixtures."""

import importlib.util
import io
import os
import select
import subprocess
import time
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import IO, TYPE_CHECKING, Protocol, Required, TypedDict, runtime_checkable
from unittest.mock import patch

from batocera_gow.runtime.input.process_pins import live, process_stat

if TYPE_CHECKING:
    from tests.integration.local.runtime.diagnostics.emulators.global_patches import (
        PatchOperation,
    )


@runtime_checkable
class PatchFixture(Protocol):
    """Type the adjacent fixture module used by isolated executable consumers."""

    patched_original_global: "PatchOperation"
    set_original_global: Callable[[str, object], None]


patch_spec = importlib.util.spec_from_file_location(
    "emulator_global_patches", Path(__file__).parents[1] / "global_patches.py"
)
if patch_spec is None or patch_spec.loader is None:
    message = "Owned emulator global-patch fixture is unavailable"
    raise ImportError(message)


def _checked_patch_fixture(module: object) -> PatchFixture:
    """Admit the executed module through its actual structural namespace."""
    if not isinstance(module, PatchFixture):
        message = "Owned executable fixture contract is unavailable"
        raise TypeError(message)
    return module


patch_fixture_module = importlib.util.module_from_spec(patch_spec)
patch_spec.loader.exec_module(patch_fixture_module)
patch_fixture = _checked_patch_fixture(patch_fixture_module)


class Stage(TypedDict, total=False):
    """Private observations across the owned process shutdown boundaries."""

    lost: bool
    pressed: bool
    released: Required[bool]
    shutdown_live: bool
    zombie: dict[str, object]
    stat_boundary: bool
    pidfd_live_before_stat: bool
    pidfd_live_after_exit: bool
    actual_stat_error: str
    actual_stat_errno: int | None
    chord_at: float
    live_group_observations: list[dict[str, object]]
    waiting_polls: int
    waiting_live: bool
    premature_termination: bool
    display_checks: list[str]


def install_process_observers(  # noqa: C901, PLR0913, PLR0915 - Borrow one original child, pins and transition state; cleanup stays with its caller.
    *,
    patches: ExitStack,
    child: subprocess.Popen[bytes],
    child_input: IO[bytes],
    emulator_fd: int,
    stage: Stage,
    loss: str,
    command: Callable[[bytes, bytes], None],
) -> tuple[Callable[..., None], Callable[[], None]]:
    """Borrow the original child, pidfd and stage without owning their cleanup."""

    def exit_child(*, reap: bool) -> None:
        child_input.write(b"exit\n")
        child_input.flush()
        if not select.select([emulator_fd], [], [], 2)[0]:
            message = "Owned child exit timed out"
            raise RuntimeError(message)
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        if reap:
            child.wait(timeout=2)

    def zombie_leader() -> None:
        command(b"zombie\n", b"leader-exiting\n")
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            fields = (
                Path(f"/proc/{child.pid}/stat")
                .read_bytes()
                .rpartition(b") ")[2]
                .split()
            )
            if fields[0] == b"Z":
                tasks = len(tuple(Path(f"/proc/{child.pid}/task").iterdir()))
                if tasks < 2 or not live(emulator_fd):
                    message = "Owned zombie leader did not retain a live worker"
                    raise RuntimeError(message)
                try:
                    process_stat(child.pid)
                except ProcessLookupError:
                    pass
                else:
                    message = "Actual zombie leader was accepted as a live leader"
                    raise RuntimeError(message)
                stage["zombie"] = {
                    "state": "Z",
                    "tasks": tasks,
                    "start": int(fields[19]),
                    "pidfd_live": live(emulator_fd),
                    "launcher_code": child.poll(),
                }
                return
            select.select([emulator_fd], [], [], 0.001)
        message = "Owned main thread did not reach zombie state"
        raise RuntimeError(message)

    actual_open = Path.open

    def metadata_open(  # noqa: PLR0913, PLR0917  # Preserve the exact borrowed Path.open argument contract.
        path: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> IO[bytes] | IO[str]:
        if (
            str(path) == f"/proc/{child.pid}/stat"
            and mode == "rb"
            and stage.get("zombie")
        ):
            if loss == "thread-metadata-denied":
                raise PermissionError(13, "Synthetic denied shutdown metadata")
            if loss == "thread-metadata-missing":
                raise FileNotFoundError(2, "Synthetic missing shutdown metadata")
            with actual_open(path, "rb", buffering) as stream:
                raw = stream.read()
            prefix, separator, tail = raw.rpartition(b") ")
            fields = tail.split()
            if loss == "thread-metadata-wrong-pid":
                raw = (
                    str(child.pid + 1).encode()
                    + b" ("
                    + prefix.partition(b" (")[2]
                    + separator
                    + tail
                )
            elif loss == "thread-metadata-wrong-start":
                fields[19] = str(int(fields[19]) + 1).encode()
                raw = prefix + separator + b" ".join(fields)
            elif loss == "thread-metadata-not-zombie":
                fields[0] = b"S"
                raw = prefix + separator + b" ".join(fields)
            elif loss == "thread-metadata-malformed":
                raw = prefix + separator + b"Z invalid"
            elif loss == "thread-metadata-oversized":
                raw += b"0" * 4097
            return io.BytesIO(raw)
        return actual_open(path, mode, buffering, encoding, errors, newline)

    if loss.startswith("thread-metadata-"):
        patches.enter_context(patch.object(Path, "open", metadata_open))

    def observe_stat(pid: int) -> tuple[int, int]:
        if pid == child.pid and stage.get("zombie") and (loss == "thread-stat-denied"):
            raise PermissionError(13, "Synthetic denied original stat")
        if pid == child.pid and stage["released"] and (not stage.get("stat_boundary")):
            stage["stat_boundary"] = True
            stage["pidfd_live_before_stat"] = live(emulator_fd)
            if loss in ("race-zombie", "race-reaped", "stat-denied-after-exit"):
                exit_child(reap=loss == "race-reaped")
                stage["pidfd_live_after_exit"] = live(emulator_fd)
                try:
                    process_stat(pid)
                except (FileNotFoundError, ProcessLookupError) as error:
                    stage["actual_stat_error"] = type(error).__name__
                    stage["actual_stat_errno"] = error.errno
                else:
                    message = "Owned exit did not remove live proc metadata"
                    raise RuntimeError(message)
            if loss in ("stat-denied", "stat-denied-after-exit"):
                raise PermissionError(13, "Synthetic denied proc metadata")
            if loss == "stat-missing-live":
                raise FileNotFoundError(2, "Synthetic missing proc metadata")
            if loss == "stat-lookup-live":
                raise ProcessLookupError(pid)
            if loss == "wrong-start":
                parent, start = process_stat(pid)
                return (parent, start + 1)
        return process_stat(pid)

    if not loss.startswith("thread-") or loss == "thread-stat-denied":
        patches.enter_context(
            patch_fixture.patched_original_global("process_stat", observe_stat)
        )

    return exit_child, zombie_leader
