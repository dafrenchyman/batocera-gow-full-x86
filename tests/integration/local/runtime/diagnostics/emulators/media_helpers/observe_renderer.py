"""Bind generated DuckStation renderer settings to the pinned process's open log."""

import importlib.util
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.process_pins import process_stat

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
    """Observe the buffered renderer log before and after the real writer exits."""
    directory, mode, renderer = (Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    patch_fixture.set_original_global(
        "DUCKSTATION_SETTINGS", directory / "settings.ini"
    )
    probe = diagnostic_probe.EmulatorProbe(
        directory,
        case="psx-duckstation-vulkan" if renderer == "Vulkan" else "psx-duckstation",
    )
    probe.result["qt_visual"] = None if renderer == "Vulkan" else "0x125"
    path = directory / ("other.log" if mode == "unopened" else "duckstation.log")
    launcher = SourceLogLauncher.start(
        command=[
            sys.executable,
            str(Path(__file__).with_name("consumer_renderer_log.py")),
            str(path),
            str(directory / "other.log"),
        ],
        env=None,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    probe.launcher = launcher
    owner = launcher.owner
    assert owner.stdin is not None
    assert owner.stdout is not None
    try:
        marker, pid = owner.stdout.readline().split()
        assert marker == b"opened"
        probe.launcher_output = PrivateOutput(owner.stdout)
        probe.emulator_identity = ProcessIdentity(int(pid), process_stat(int(pid))[1])
        probe.emulator_fd = os.pidfd_open(int(pid))
        empty_alive = (directory / "duckstation.log").read_bytes() == b""
        try:
            passed = probe.duckstation_logs.duckstation_renderer()
            assert probe.result.get("renderer") is None
            owner.stdin.write(b"exit\n")
            owner.stdin.flush()
            assert owner.wait(timeout=2) == 0
            if passed:
                assert probe.duckstation_log_fd is not None
                mount = {
                    "mount_id": next(
                        line.split()[1]
                        for line in Path(
                            f"/proc/self/fdinfo/{probe.duckstation_log_fd}"
                        )
                        .read_text(encoding="ascii")
                        .splitlines()
                        if line.startswith("mnt_id:")
                    )
                }
                probe.result["source_log_containment"] = mount
                proof = launcher.observation()
                assert launcher.identity is not None
                probe.launcher_start = launcher.identity.start
                probe.observation.observe_termination(
                    launcher.poll(), supervision=proof
                )
                with patch_fixture.patched_original_global(
                    "validate_duckstation_logs", return_value=mount
                ):
                    probe.duckstation_logs.finalize_duckstation_renderer(
                        deadline=time.monotonic() + 1
                    )
        except (ProbeError, OSError):
            passed = False
        sys.stdout.write(
            json.dumps(
                {
                    "passed": passed,
                    "empty_alive": empty_alive,
                    "renderer": probe.result.get("renderer"),
                }
            )
            + "\n"
        )
    finally:
        launcher.stop()
        probe.cleanup.close_process_observers([])
        if not owner.stdout.closed:
            owner.stdout.close()
        owner.stdin.close()


if __name__ == "__main__":
    main()
