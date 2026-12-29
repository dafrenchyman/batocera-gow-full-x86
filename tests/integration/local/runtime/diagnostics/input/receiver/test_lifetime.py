"""Exercise probe decisions with owned files, sockets and display transcripts.

Injected event transcripts do not qualify stock evmapy, X11 or native devices.
"""

import errno
import json
import os
import signal
import subprocess
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    entrypoint,
    evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    probe as probe_owner,
)
from batocera_gow.runtime.selection import LEGACY_SELECTION
from tests.integration.local.runtime.diagnostics.input.receiver.fixtures import (
    SourceOwnedPad,
    TranscriptPad,
    TranscriptReceiver,
)


def test_cleanup_preserves_replaced_entries_and_attempts_other_resources(
    scratch_probe: probe_owner.Probe,
) -> None:
    """A foreign inode cannot be deleted even when another owned cleanup succeeds."""
    work = scratch_probe.work_directory()
    replaced = work / "replaced"
    replaced.write_bytes(b"owned")
    scratch_probe.remember(replaced)
    displaced = work.parent / "original"
    replaced.rename(displaced)
    replaced.write_bytes(b"foreign replacement")
    other = work / "other"
    other.write_bytes(b"owned")
    scratch_probe.remember(other)
    scratch_probe.result["status"] = "passed"
    scratch_probe.close()
    assert replaced.read_bytes() == b"foreign replacement"
    assert displaced.read_bytes() == b"owned"
    assert not other.exists()
    assert work.is_dir()
    assert scratch_probe.result["status"] == "failed"
    cleanup = evidence.object_record(scratch_probe.result["cleanup"])
    assert cleanup["status"] == "failed"
    assert "cleanup identity changed" in str(cleanup["errors"])


def test_integrity_failure_still_closes_pad_receiver_and_private_directory(
    scratch_probe: probe_owner.Probe,
) -> None:
    """Changed stock-input bytes veto success without preventing later cleanup."""
    fixture = scratch_probe.work_directory().parent / "stock-input"
    fixture.write_bytes(b"before")
    scratch_probe.stock_paths = [fixture]
    scratch_probe.stock_baseline = {str(fixture): b"before"}
    scratch_probe.stock_evidence = {"unchanged": False}
    fixture.write_bytes(b"after")
    receiver = TranscriptReceiver()
    receiver.query_failure = True
    pad = TranscriptPad(receiver)
    pad.fail_close = True
    scratch_probe.receiver, scratch_probe.pad = receiver, pad
    scratch_probe.result["status"] = "passed"
    work = scratch_probe.work_directory()
    scratch_probe.close()
    assert receiver.closed
    assert pad.closed
    assert not work.exists()
    assert scratch_probe.result["status"] == "failed"
    cleanup = evidence.object_record(scratch_probe.result["cleanup"])
    assert cleanup["status"] == "failed"
    assert "packaged stock input files changed" in str(cleanup["errors"])
    assert "display keymap unavailable" in str(cleanup["errors"])
    assert "owned pad close failed" in str(cleanup["errors"])


def test_report_publication_is_private_exclusive_and_contains_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Never replace an earlier report or symlink target during publication."""
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    probe = probe_owner.Probe()
    probe.output = tmp_path / "report.json"
    probe.close()
    assert probe.publish()
    original = probe.output.read_bytes()
    assert evidence.object_record(json.loads(original))["cleanup"] == {
        "status": "passed",
        "errors": [],
    }
    assert probe.output.stat().st_mode & 0o777 == 0o600
    assert not probe.publish()
    assert probe.output.read_bytes() == original
    probe.output.unlink()
    target = tmp_path / "foreign"
    target.write_bytes(b"do not replace")
    probe.output.symlink_to(target)
    assert not probe.publish()
    assert target.read_bytes() == b"do not replace"
    assert "cannot publish transport diagnostic" in capsys.readouterr().err


def test_legacy_entrypoint_reaps_source_before_destroying_app_pad(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    owned_child: subprocess.Popen[bytes],
) -> None:
    """Actual Popen wait must precede closing the application's creator on failure."""
    selection = tmp_path / "image-selection.json"
    selection.write_text(
        json.dumps(LEGACY_SELECTION.record()),
        encoding="utf-8",
    )
    original_lstat = Path.lstat

    def root_owned(path: Path) -> os.stat_result:
        info = original_lstat(path)
        if path == selection:
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(Path, "lstat", root_owned)
    monkeypatch.setattr(entrypoint, "RUNTIME_ROOT", tmp_path)
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    pads: list[SourceOwnedPad] = []

    class FailedProbe(probe_owner.Probe):
        def run(self) -> None:
            """Fail with a live source and creator owned by entrypoint cleanup."""
            self.output = tmp_path / "transport-probe.json"
            self.evmapy = owned_child
            pad = SourceOwnedPad(tmp_path / "pad.creator", owned_child)
            pads.append(pad)
            self.pad = pad
            message = "owned failure before diagnostic completion"
            raise evidence.ProbeError(message)

    monkeypatch.setattr(entrypoint, "Probe", FailedProbe)
    handlers = {
        signum: signal.getsignal(signum)
        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM)
    }
    try:
        assert entrypoint.main() == 1
        report = json.loads(
            (tmp_path / "transport-probe.json").read_text(encoding="utf-8")
        )
        assert report["errors"] == ["owned failure before diagnostic completion"]
        assert report["cleanup"] == {"status": "passed", "errors": []}
        assert len(pads) == 1
        assert owned_child.returncode is not None
        assert pads[0].closed is True
        with pytest.raises(ChildProcessError):
            os.waitpid(owned_child.pid, os.WNOHANG)
        with pytest.raises(OSError, match="Bad file descriptor") as closed_fd:
            os.fstat(pads[0].fd)
        assert closed_fd.value.errno == errno.EBADF
    finally:
        for signum, handler in handlers.items():
            signal.signal(signum, handler)
