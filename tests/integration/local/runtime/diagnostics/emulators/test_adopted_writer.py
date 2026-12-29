"""Test adopted writer."""

import errno
import os
import select
import signal
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
    sequence,
)
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    process_stat,
)

from .source_exit_fixtures import assert_adopted_exit_evidence
from .source_supervision_fixtures import (
    sample_source,
    supervised_source,
    wait_for_adopted_exit_sample,
    wait_for_stock_status,
)


@pytest.mark.parametrize("mode", ["orphan", "rotate", "signaled", "forced"])
def test_stock_wait_status_does_not_hide_a_live_adopted_writer(
    tmp_path: Path, mode: str
) -> None:
    """EOF and actor exit precede a live orphan's later append or failure."""
    source = tmp_path / "duckstation.log"
    fixture = "orphan" if mode == "forced" else mode
    with (
        supervised_source(source, fixture) as (launcher, actor, release, output),
        source.open("rb") as pinned,
    ):
        os.write(release, b"1")
        assert select.select([output], [], [], 2)[0]
        marker, orphan_pid = os.read(output, 128).split()
        assert marker == b"orphan"
        assert wait_for_stock_status(launcher) == 0
        child = int(orphan_pid)
        parent, start = process_stat(child)
        assert parent == launcher.owner.pid
        assert select.select([output], [], [], 2)[0]
        assert os.read(output, 128) == b""
        payload, active = sample_source(
            descriptor=pinned.fileno(),
            launcher=launcher,
            actor=actor,
            directory=tmp_path,
        )
        assert payload == b"early renderer evidence\n"
        assert active["status"] == "failed"
        assert active["read_eof"] is False
        assert active["writers"] == []
        frozen = record(active["supervision"])
        assert frozen["status"] == "unsettled"
        assert frozen["kernel_empty"] is False

        wait_for_adopted_exit_sample(launcher)
        if mode == "forced":
            assert launcher.stop()
        else:
            os.write(release, b"2")
            assert launcher.owner.wait(timeout=2) == 0
        payload, complete = sample_source(
            descriptor=pinned.fileno(),
            launcher=launcher,
            actor=actor,
            directory=tmp_path,
        )
        assert launcher.poll() == 0
        proof = record(complete["supervision"])
        assert proof["kernel_empty"] is True
        assert proof["report_eof"] is True
        assert_adopted_exit_evidence(
            launcher=launcher,
            orphan=ProcessIdentity(child, start),
            cleanup=mode == "forced",
            code=-signal.SIGTERM if mode in ("signaled", "forced") else 0,
        )
        assert frozen["kernel_empty"] is False
        if mode in {"signaled", "forced"}:
            assert proof["status"] == (
                "forced" if mode == "forced" else "abnormal-descendant"
            )
            assert complete["read_eof"] is False
        elif mode == "rotate":
            assert complete["status"] == "passed"
            assert complete["writer_files_observed"] == 2
            assert payload == b"early renderer evidence\n"
            assert source.read_bytes() == b"rotated renderer evidence\n"
        else:
            assert complete["status"] == "passed"
            assert payload == b"early renderer evidence\nsettled renderer evidence\n"


def test_unsettled_exit_evidence_refuses_candidate_overflow(tmp_path: Path) -> None:
    """A bounded locator sample never promotes a partial list to settlement."""
    with supervised_source(tmp_path / "log", "crowded") as (launcher, _, release, _):
        os.write(release, b"1")
        assert wait_for_stock_status(launcher) == 0
        frozen = launcher.observation()
        assert frozen["status"] == "unsettled"
        assert launcher.stop()
        evidence = launcher.exit_evidence()
        observed = record(evidence["at_exit"])
        assert observed["coverage"] == "limited"
        assert observed["children"] == []
        assert evidence["reaped"] == []
        assert evidence["abnormal_reaps_limited"] is True
        reaps = tuple(map(record, sequence(evidence["abnormal_reaps"])))
        assert len(reaps) == 4
        assert all(
            reap["phase"] == "cleanup" and reap["code"] == -signal.SIGTERM
            for reap in reaps
        )
        assert frozen["kernel_empty"] is False
        probe = EmulatorProbe(tmp_path, case="psx-duckstation", roms_view=tmp_path)
        probe.launcher = launcher
        failures: list[str] = []
        probe.cleanup.close_process_observers(failures)
        assert failures == []
        assert probe.result["source_log_exit_evidence"] == evidence


def test_unreadable_original_writer_retains_sample_and_acquisition_failure(
    tmp_path: Path,
) -> None:
    """A real nondumpable admitted emulator is not treated as finished."""
    source = tmp_path / "duckstation.log"
    with supervised_source(source, "private") as (launcher, actor, release, _):
        with source.open("rb") as stream:
            payload, state = sample_source(
                descriptor=stream.fileno(),
                launcher=launcher,
                actor=actor,
                directory=tmp_path,
            )
        assert payload == b"early renderer evidence\n"
        assert state["status"] == "failed"
        assert state["coverage"] == "unavailable"
        failure = record(state["acquisition_error"])
        assert failure["class"] == "PermissionError"
        assert failure["errno"] == errno.EACCES
        os.write(release, b"1")
