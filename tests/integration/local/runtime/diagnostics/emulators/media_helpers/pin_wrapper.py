"""Observe the interpreter-to-stock-ELF transition and exact Qt argument gate."""

import importlib.util
import json
import os
import subprocess
import sys
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, runtime_checkable
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.emulators.media.models import MediaSelection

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


def main() -> None:
    """Own the temporary identity and launcher collaborators for this observation."""
    with ExitStack() as patches:
        observe_wrapper(patches)


def observe_wrapper(patches: ExitStack) -> None:
    """Hold the wrapper before exec, then attempt pinning with unchanged argv."""
    executable, wrapper = map(Path, sys.argv[1:3])
    renderer, mode = sys.argv[3:5]
    arguments = ["-batch", "-nogui", "--", "/userdata/roms/psx/selected.chd"]
    if renderer == "OpenGL" and mode != "missing-visual":
        arguments = ["-visual", "0x125", *arguments]
    if mode == "vulkan-visual":
        arguments = ["-visual", "0x125", *arguments]
    elif mode == "extra-arg":
        arguments = ["-unsupported", *arguments]
    elif mode == "duplicate-visual":
        arguments = ["-visual", "0x225", *arguments]
    elif mode == "bad-visual":
        arguments[1] = "not-a-visual"
    child = subprocess.Popen(  # noqa: S603  # Owned copied wrapper, with intentionally varied Qt argv.
        [str(wrapper), *arguments], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    probe = EmulatorProbe(executable.parent, case="psx-duckstation")
    probe.selection = MediaSelection("psx", "psx/selected.chd", (), "owned")
    patches.enter_context(
        patch.object(
            probe,
            "case",
            SimpleNamespace(
                backend="duckstation",
                renderer=renderer,
                executable=str(executable),
            ),
        )
    )
    patches.enter_context(
        patch.object(probe, "launcher", SimpleNamespace(pid=os.getpid()))
    )
    patches.enter_context(
        patch_fixture.patched_original_global(
            "duckstation_identity",
            lambda _selection, *, directory: {"fixture": True},  # noqa: ARG005 - Preserve the observed metadata keyword.
        )
    )
    # This fixture observes ELF pinning, not the separate provider receipt.
    patches.enter_context(
        patch.object(
            probe.processes, "retain_duckstation_actor", lambda **_kwargs: None
        )
    )
    assert child.stdout is not None
    assert child.stdin is not None
    try:
        assert child.stdout.readline() == b"interpreter\n"
        assert Path(f"/proc/{child.pid}/comm").read_text().strip() == "duckstation-qt"
        probe.processes.pin_emulator()
        assert probe.emulator_fd is None, (
            "interpreter must never be pinned as stock ELF"
        )
        child.stdin.write(b"go\n")
        child.stdin.flush()
        assert child.stdout.readline() == b"elf\n"
        try:
            probe.processes.pin_emulator()
            assert probe.emulator_identity is not None
            outcome: dict[str, object] = {
                "pinned": probe.emulator_fd is not None,
                "pid": probe.emulator_identity.pid,
            }
        except ProbeError:
            outcome = {"pinned": False}
        sys.stdout.write(json.dumps(outcome) + "\n")
    finally:
        if probe.emulator_fd is not None:
            os.close(probe.emulator_fd)
        child.kill()
        child.wait(timeout=2)


if __name__ == "__main__":
    main()
