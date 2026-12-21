"""Bind generated DuckStation renderer settings to the pinned process's open log."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics import emulator_probe as module
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError
from batocera_gow.runtime.emulator_lifecycle import PrivateOutput, ProcessIdentity
from batocera_gow.runtime.input_transport import process_stat
from batocera_gow.runtime.source_log_supervisor import SourceLogLauncher


def main() -> None:
    """Observe the buffered renderer log before and after the real writer exits."""
    directory, mode, renderer = (Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    module.DUCKSTATION_SETTINGS = directory / "settings.ini"
    probe = module.EmulatorProbe(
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
            passed = probe.duckstation_renderer()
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
                probe.observe_termination(launcher.poll(), supervision=proof)
                with patch.object(
                    module, "validate_duckstation_logs", return_value=mount
                ):
                    probe.finalize_duckstation_renderer(deadline=time.monotonic() + 1)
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
        probe.close_process_observers([])
        if not owner.stdout.closed:
            owner.stdout.close()
        owner.stdin.close()


if __name__ == "__main__":
    main()
