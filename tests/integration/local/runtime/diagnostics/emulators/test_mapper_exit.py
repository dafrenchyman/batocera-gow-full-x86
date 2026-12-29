"""Test mapper exit."""

import signal

import pytest

from batocera_gow.runtime.emulators import (
    source_logs as integration_logs,
)


@pytest.mark.parametrize(
    "fault", [None, "wrong-child", "extra-child", "pre-chord", "cleanup", "v44"]
)
def test_stock_mapper_exit_is_one_post_chord_wait(fault: str | None) -> None:
    """No wildcard signals, pre-chord reaps, other releases or forced cleanup."""
    proof = {
        "status": "abnormal-descendant",
        "kernel_empty": True,
        "report_eof": True,
        "observed_monotonic": 4.0,
        "supervisor": {"pid": 10, "code": 0},
        "launcher": {"pid": 11, "code": 0},
    }
    reap = {
        "pid": 13,
        "start": 20,
        "observed_ns": 3_000_000_000,
        "phase": "before-exit-report",
        "code": -signal.SIGKILL,
    }
    reaps = [reap]
    evidence = {
        "report_eof": True,
        "latest_status": "abnormal-descendant",
        "malformed": False,
        "abnormal_reaps_limited": False,
        "abnormal_reaps": reaps,
        "chord_started_ns": 2_000_000_000,
        "legacy_mapper_before_chord": {
            "status": "observed",
            "pid": 13,
            "start": 20,
            "script": [1, 2],
            "executable": [1, 3],
        },
    }
    if fault == "wrong-child":
        reap["start"] = 21
    elif fault == "extra-child":
        reaps.append({**reap, "pid": 14})
    elif fault == "pre-chord":
        reap["observed_ns"] = 1_000_000_000
    elif fault == "cleanup":
        reap["phase"] = "cleanup"
    assert integration_logs.source_log_exit_admitted(
        proof, mapper_exit=evidence if fault != "v44" else None, emulator_pid=12
    ) is (fault is None)
