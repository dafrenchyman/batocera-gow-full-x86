"""Capture fixtures."""

import errno
import os
from pathlib import Path
from typing import override

from batocera_gow.common.records import record, text
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from batocera_gow.runtime import resources
from batocera_gow.runtime.diagnostics.emulators.entrypoint import execute_probe
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.frontend import capture as frontend_capture
from tests.integration.local.native.validation.emulator_fixtures import EmulatorWorld
from tests.integration.local.native.validation.evidence_fixtures import fixture_png
from tests.integration.local.native.validation.session_inputs import FakeClock


class InterruptedEmulatorTeardown(EmulatorProbe):
    """Inject distinct startup and teardown failures around real publication."""

    @override
    def run(self) -> None:
        """Fail before an emulator is pinned, with an original private operand."""
        self.boundary = "emulator-startup"
        message = "Original startup test failure"
        raise OSError(errno.EIO, message, "private-startup-operand")

    @override
    def close(self) -> list[str]:
        """Interrupt teardown and make the final report's exclusive write fail."""
        (self.directory / "emulator-probe.json.partial").touch(mode=0o600)
        message = "Secondary teardown test failure"
        raise OSError(errno.EBUSY, message)


class FilesystemEmulatorWorld(EmulatorWorld):
    """Collect real atomic publications through the helper before real removal."""

    def __init__(self, root: Path, report_failure: str) -> None:
        """Stage atomic filesystem evidence for a controlled final-report failure."""
        super().__init__(FakeClock())
        self.root: Path
        self.report_failure: str
        self.root, self.report_failure = root, report_failure
        self.state: OwnedState | None = None
        self.published: bool = False

    def _publish_damaged_evidence(self, directory: Path) -> None:
        """Publish the selected bad report or replace the failure capture."""
        if self.report_failure == "malformed":
            resources.publish_bytes(directory / "emulator-probe.json", b"{broken")
        elif self.report_failure == "unsafe-report":
            (directory / "emulator-probe.json").symlink_to("absent-target")
        elif self.report_failure in ("symlink", "hardlink", "public", "fifo"):
            capture = directory / "emulator-failure.png"
            capture.unlink()
            foreign = self.root / "foreign.png"
            foreign.write_bytes(fixture_png())
            foreign.chmod(0o600)
            if self.report_failure == "symlink":
                capture.symlink_to(foreign)
            elif self.report_failure == "hardlink":
                os.link(foreign, capture)
            elif self.report_failure == "fifo":
                os.mkfifo(capture, 0o600)
            else:
                capture.write_bytes(fixture_png())
                capture.chmod(0o644)

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Use actual helper collection and owned removal around modeled input."""
        action = value["action"]
        if action == "collect":
            # Docker attribution has its separate delivered-helper seam above.
            # This fixture owns filesystem collection, not a native Docker host.
            return Operations(
                dict(value, host_root=str(self.root), observe_incomplete=False)
            ).dispatch()
        result = super().request(value, timeout)
        if action == "allocate":
            self.state = OwnedState(
                self.root,
                text(value["case_id"]),
                text(value["token"]),
                os.getuid(),
                os.getgid(),
            )
            pin = self.state.allocate()
            directory = self.state.path / ".native-evidence"
            if self.report_failure == "missing":
                assert execute_probe(InterruptedEmulatorTeardown(directory)) == 1
                assert not (directory / "emulator-probe.json").exists()
            else:
                resources.publish_json(
                    directory / "startup.json", {"uid": 1000, "gid": 1000}
                )
            return {"pin": pin}
        if action == "lease" and not self.published:
            assert self.state is not None
            directory = self.state.path / ".native-evidence"
            resources.publish_bytes(
                directory / "emulator-before-exit.png", fixture_png()
            )
            resources.publish_bytes(directory / "emulator-failure.png", fixture_png())
            if self.report_failure != "missing":
                frontend_capture.publish_selected_log(
                    directory, ["owned failure observation"]
                )
            resources.publish_json(
                directory / "emulator-chord-released.json",
                {
                    "status": "incomplete",
                    "boundary": "chord-released",
                    "observations": {"chord": {"pressed": True, "released": True}},
                },
            )
            resources.publish_json(
                directory / "selection.json",
                {"schema": 1, "system": "nes", "entry": "nes/private-title.nes"},
            )
            # A killed encoder leaves only the nonpublished name. Arbitrary
            # owned files are not selected evidence, even if they are valid PNGs.
            (directory / "emulator-failure.png.partial").write_bytes(fixture_png()[:30])
            (directory / "render-sample.png").write_bytes(fixture_png())
            self._publish_damaged_evidence(directory)
            self.published = True
        elif action == "remove_state":
            assert self.state is not None
            self.state.remove(record(value["pin"]))
        return result
