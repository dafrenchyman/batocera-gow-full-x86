"""Source exit fixtures."""

import base64
import os
import select
import sys
import time
from pathlib import (
    Path,
)
from typing import (
    TYPE_CHECKING,
    override,
)

import pytest

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
)
from batocera_gow.host.native.validation.source_logs import (
    admit_source_log_receipts,
    admit_source_log_settlement,
)
from batocera_gow.runtime.diagnostics.emulators.capture import Capture
from batocera_gow.runtime.diagnostics.emulators.chords import Chords
from batocera_gow.runtime.diagnostics.emulators.display import Display
from batocera_gow.runtime.diagnostics.emulators.input_route import InputRoute
from batocera_gow.runtime.diagnostics.emulators.observation import ProbeObservation
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.emulators.output import (
    PrivateOutput,
)
from batocera_gow.runtime.input.process_pins import (
    OwnedProcess,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .global_patches import patch_original_global

if TYPE_CHECKING:
    import subprocess


def assert_adopted_exit_evidence(
    *,
    launcher: SourceLogLauncher,
    orphan: ProcessIdentity,
    cleanup: bool,
    code: int,
) -> None:
    """Join the sampled real orphan to its original wait status and phase."""
    evidence = launcher.exit_evidence()
    observed = record(evidence["at_exit"])
    (candidate,) = map(record, sequence(observed["children"]))
    executable = Path(sys.executable).stat()
    assert candidate == {
        "pid": orphan.pid,
        "start": orphan.start,
        "executable": [executable.st_dev, executable.st_ino],
        "seen_ns": candidate["seen_ns"],
    }
    (reaped,) = map(record, sequence(evidence["reaped"]))
    assert (reaped["pid"], reaped["start"]) == (orphan.pid, orphan.start)
    assert reaped["during_cleanup"] is cleanup
    assert reaped["code"] == code
    if code == 0:
        assert evidence["abnormal_reaps"] is None
    else:
        (abnormal,) = map(record, sequence(evidence["abnormal_reaps"]))
        assert (abnormal["pid"], abnormal["start"]) == (orphan.pid, orphan.start)
        assert abnormal["code"] == code
        assert abnormal["phase"] == ("cleanup" if cleanup else "after-exit-report")
    wait_ns, seen_ns, reaped_ns = (
        observed["waitid_ns"],
        candidate["seen_ns"],
        reaped["observed_ns"],
    )
    assert isinstance(wait_ns, int)
    assert isinstance(seen_ns, int)
    assert isinstance(reaped_ns, int)
    assert wait_ns <= seen_ns <= reaped_ns
    assert evidence["report_eof"] is True
    assert evidence["malformed"] is False


class OwnedExitProbeInputRoute(InputRoute):
    """Borrow the original probe while modeling only its fixture boundary."""

    probe: "OwnedExitProbe"

    @override
    def input_status(self) -> dict[str, object]:
        """Model the input-ready observation without real device access."""
        return {}


class OwnedExitProbeProbeObservation(ProbeObservation):
    """Borrow the original probe while modeling only its fixture boundary."""

    probe: "OwnedExitProbe"

    @override
    def observe_launch_output(
        self, pinned: ProcessIdentity, active: int | None, *, ready: bool
    ) -> tuple[bool, bool, int | None]:
        """Model the already-admitted live compositor/output boundary."""
        return ready, ready, active if active is not None else pinned.pid


class OwnedExitProbeDisplay(Display):
    """Borrow the original probe while modeling only its fixture boundary."""

    probe: "OwnedExitProbe"

    @override
    def duckstation_display(self, pinned: ProcessIdentity) -> int:
        """The real synthetic child stands in for an admitted Qt window."""
        return pinned.pid


class OwnedExitProbeCapture(Capture):
    """Borrow the original probe while modeling only its fixture boundary."""

    probe: "OwnedExitProbe"

    @override
    def checkpoint(self, name: str) -> dict[str, object]:
        """Record the live capture boundary without a real compositor."""
        return {"name": name}


class OwnedExitProbeChords(Chords):
    """Borrow the original probe while modeling only its fixture boundary."""

    probe: "OwnedExitProbe"

    @override
    def guide_start(self) -> bool:
        """Release the real pinned actor only when the shared lifecycle requests it."""
        self.probe.result["chord"] = {"pressed": True, "released": True}
        os.write(self.probe.release, b"1")
        return True

    @override
    def stock_completion_receipt(self) -> dict[str, object]:
        """Read the exact original stock status before releasing a blocked orphan."""
        launcher = self.probe.active_launcher()
        assert isinstance(launcher, SourceLogLauncher)
        assert launcher.poll() == 0
        if self.probe.mode.startswith("direct-"):
            assert launcher.owner.wait(timeout=1) == 0
            return {"event": "gameStop", "launcher": launcher.pid}
        assert launcher.owner.poll() is None
        if self.probe.mode == "late":
            deadline = float(
                str(record(self.probe.result["transition"])["exit_deadline"])
            )
            select.select([], [], [], max(0, deadline - time.monotonic()))
        if self.probe.mode != "forced":
            os.write(self.probe.release, b"2")
        if self.probe.mode == "late":
            # The real reaper exits before the join begins, but after its deadline.
            assert launcher.owner.wait(timeout=1) == 0
        return {"event": "gameStop", "launcher": launcher.pid}


class OwnedExitProbe(EmulatorProbe):
    """Run the real exit lifecycle against a local launcher and pidfd-pinned actor."""

    def __init__(self, directory: Path, release: int, *, mode: str) -> None:
        """Borrow the fixture pipe for the action and the independent stock receipt."""
        super().__init__(
            directory,
            case="psx-duckstation",
            image_selection=ImageSelection("44", "v3", "stock-labwc"),
        )
        self.release = release
        self.mode = mode
        self.input_route = OwnedExitProbeInputRoute(self)
        self.observation = OwnedExitProbeProbeObservation(self)
        self.display = OwnedExitProbeDisplay(self)
        self.capture = OwnedExitProbeCapture(self)
        self.chords = OwnedExitProbeChords(self)

    @override
    def permission(self) -> None:
        """Model a lease revoked only when a terminal proof is now observable."""
        if self.mode == "cancelled" and "stock_completion" in self.result:
            launcher = self.active_launcher()
            assert isinstance(launcher, SourceLogLauncher)
            if launcher.owner.poll() is not None:
                message = "Fixture input lease revoked"
                raise InterruptedError(message)

    def borrow_stock(
        self,
        *,
        launcher: SourceLogLauncher,
        actor: OwnedProcess,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Bind real process and log descriptors with an isolated mount boundary."""
        self.launcher: subprocess.Popen[bytes] | SourceLogLauncher | None = launcher
        self.result["launcher_operation"] = {
            "supervisor": {"pid": launcher.owner.pid, "start": launcher.owner_start}
        }
        self.emulator_identity: ProcessIdentity | None = ProcessIdentity(
            actor.pid, actor.start
        )
        self.emulator_fd: int | None = os.dup(actor.fd)
        self.duckstation_log_fd: int | None = os.open(
            self.directory / "duckstation.log", os.O_RDONLY
        )
        fdinfo = Path(f"/proc/self/fdinfo/{self.duckstation_log_fd}")
        mount_id = next(
            line.split()[1]
            for line in fdinfo.read_text(encoding="ascii").splitlines()
            if line.startswith("mnt_id:")
        )
        mount = {
            "mount_id": mount_id,
            "capacity_bytes": 4096,
            "available_bytes": 2048,
            "rotated_logs": "same-filesystem",
        }
        patch_original_global(
            monkeypatch=monkeypatch,
            name="validate_duckstation_logs",
            value=lambda *_a, **_kw: mount,
        )
        patch_original_global(
            monkeypatch=monkeypatch,
            name="DUCKSTATION_SETTINGS",
            value=self.directory / "settings",
        )
        self.result["source_log_containment"] = mount
        self.launcher_output: PrivateOutput | None
        self.launcher_output, writer_fd = PrivateOutput.open_pipe()
        os.close(writer_fd)


def assert_natural_exit_receipts(
    probe: OwnedExitProbe, *, boundary: dict[str, object], private: dict[str, object]
) -> None:
    """Prove a later natural observation and refuse a spliced retained checkpoint."""
    admit_source_log_settlement(probe.result)
    admit_source_log_receipts(probe=probe.result, boundary=boundary, source=private)
    observations = record(boundary["observations"])
    first = record(observations["termination_observation"])
    settlement = record(probe.result["source_log_settlement"])
    proof = record(settlement["supervision"])
    assert record(probe.result["renderer"])["active"] == "OpenGL"
    assert proof["status"] == "natural"
    assert float(str(first["observed_monotonic"])) < float(
        str(proof["observed_monotonic"])
    )
    assert base64.b64decode(str(private["stdout_base64"])).endswith(
        b"settled renderer evidence\n"
    )
    first["observed_monotonic"] = proof["observed_monotonic"]
    observations["termination_observation"] = first
    boundary["observations"] = observations
    with pytest.raises(NativeError, match="timeline differs"):
        admit_source_log_receipts(probe=probe.result, boundary=boundary, source=private)


def assert_direct_abnormal_exit(
    *, private: dict[str, object], log: dict[str, object], marker: bytes, code: int
) -> dict[str, object]:
    """Check the real reap without claiming writer settlement."""
    _, pid, start = marker.split()
    first = record(log["initial_supervision"])
    assert first["kernel_empty"] is True
    assert log["status"] == "failed"
    assert "supervision" not in log
    assert log["writer_settled"] is False
    assert log["read_eof"] is False
    evidence = record(private["source_log_exit_evidence"])
    assert evidence["at_exit"] is None
    assert evidence["reaped"] is None
    assert evidence["latest_status"] == "abnormal-descendant"
    assert evidence["report_eof"] is True
    assert evidence["malformed"] is False
    assert evidence["abnormal_reaps_limited"] is False
    (reaped,) = map(record, sequence(evidence["abnormal_reaps"]))
    assert type(reaped.get("observed_ns")) is int
    assert reaped == {
        "pid": int(pid),
        "start": int(start),
        "executable": None,
        "code": code,
        "phase": "before-exit-report",
        "observed_ns": reaped["observed_ns"],
    }
    return evidence
