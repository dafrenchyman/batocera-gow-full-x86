"""Test exit processes."""

import errno
import json
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import (
    FAILURE_EXIT,
    HELPERS,
    LEASE_FAILURE_POLL,
    MIN_THREAD_GROUP_TASKS,
    SHUTDOWN_WAIT_POLLS,
)
from .standalone_fixtures import standalone_launch


@pytest.mark.parametrize("loss", ["race-zombie", "race-reaped"])
def test_pinned_exit_between_pidfd_sample_and_proc_stat_survives(
    tmp_path: Path, loss: str
) -> None:
    """Actual child death, not a mocked missing PID, must complete the transition."""
    observed = standalone_launch(tmp_path, "xbox-xemu", loss)
    stage = record(observed["stage"])
    assert stage["pidfd_live_before_stat"] is True
    assert stage["pidfd_live_after_exit"] is False
    assert stage["actual_stat_error"] == (
        "ProcessLookupError" if loss == "race-zombie" else "FileNotFoundError"
    )
    assert stage["actual_stat_errno"] == (
        None if loss == "race-zombie" else errno.ENOENT
    )
    assert observed["failure"] is None
    assert observed["process_failure"] is None
    transition = record(observed["transition"])
    assert transition["emulator"] == observed["identity"]
    assert transition["same_emulator_exited"] is True
    assert transition["launcher_code"] == 0
    assert observed["child_code"] == 0
    assert transition["forced_teardown"] is False
    assert observed["forced"] is False
    assert record(observed["chord"])["released"] is True
    termination = record(
        record(json.loads((tmp_path / "emulator-launcher-exit.json").read_bytes()))[
            "observations"
        ]
    )
    assert record(termination["termination_observation"])["emulator"] == {
        **record(observed["identity"]),
        "live": False,
    }


@pytest.mark.parametrize(
    ("loss", "failure", "error_number"),
    [
        ("stat-missing-live", "FileNotFoundError", errno.ENOENT),
        ("stat-lookup-live", "ProcessLookupError", None),
        ("stat-denied", "PermissionError", errno.EACCES),
        ("stat-denied-after-exit", "PermissionError", errno.EACCES),
        ("wrong-start", "ProbeError", None),
        ("wrong-pid", "TransitionError", None),
        ("pre-chord-death", "TransitionError", None),
        ("launcher-error", "TransitionError", None),
        ("forced-teardown", "TransitionError", None),
    ],
)
def test_proc_race_recovery_preserves_identity_errors_and_exit_gates(
    tmp_path: Path, loss: str, failure: str, error_number: int | None
) -> None:
    """A live pidfd, unrelated error or rejected lifecycle never becomes exit proof."""
    observed = standalone_launch(tmp_path, "xbox-xemu", loss)
    assert observed["transition"] is None
    assert observed["failure"] == failure
    assert observed["failure_errno"] == error_number
    if loss.startswith("stat-"):
        attribution = record(observed["process_failure"])
        assert attribution["role"] == "emulator"
        assert attribution["pid"] == record(observed["identity"])["pid"]
        assert attribution["expected_start"] == record(observed["identity"])["start"]
        assert attribution["errno"] == error_number
        assert attribution["pidfd_live"] is (loss != "stat-denied-after-exit")
        assert attribution["proc_state"] in (
            ("Z",) if loss == "stat-denied-after-exit" else ("R", "S")
        )
    if loss == "pre-chord-death":
        assert observed["chord"] is None
    if loss == "launcher-error":
        assert observed["child_code"] == FAILURE_EXIT
    if loss == "forced-teardown":
        assert observed["forced"] is True


@pytest.mark.parametrize("case", ["nes-fceumm", "mrboom-mrboom"])
@pytest.mark.parametrize("loss", ["capture-window", "thread-completes"])
def test_libretro_requires_live_output_before_chord_but_not_during_shutdown(
    tmp_path: Path, case: str, loss: str
) -> None:
    """Real owned thread-group exit must not revalidate vanished startup metadata."""
    observed = standalone_launch(tmp_path, case, loss)
    stage = record(observed["stage"])
    checks = stage.get("display_checks", [])
    assert isinstance(checks, list)
    if case == "mrboom-mrboom":
        assert checks
        assert set(checks) == {"before-chord"}
    else:
        assert checks == []
    if loss == "capture-window":
        assert observed["failure"] == "TransitionError"
        assert observed["chord"] is None
        assert observed["transition"] is None
    else:
        assert observed["failure"] is None
        assert observed["process_failure"] is None
        assert stage["waiting_polls"] == SHUTDOWN_WAIT_POLLS
        assert stage["waiting_live"] is True
        assert record(stage["zombie"])["pidfd_live"] is True
        assert record(observed["transition"])["same_emulator_exited"] is True
        assert record(observed["transition"])["launcher_code"] == 0
        assert record(observed["chord"])["released"] is True
        assert observed["forced"] is False


def test_zombie_leader_waits_for_real_thread_group_completion(tmp_path: Path) -> None:
    """A real exited main thread is not process death while its worker is held."""
    observed = standalone_launch(tmp_path, "xbox-xemu", "thread-completes")
    stage = record(observed["stage"])
    zombie = record(stage["zombie"])
    assert zombie["state"] == "Z"
    assert zombie["pidfd_live"] is True
    tasks = zombie["tasks"]
    assert isinstance(tasks, int)
    assert tasks >= MIN_THREAD_GROUP_TASKS
    assert zombie["start"] == record(observed["identity"])["start"]
    assert zombie["launcher_code"] is None
    assert stage["waiting_polls"] == SHUTDOWN_WAIT_POLLS
    assert stage["waiting_live"] is True
    assert stage["premature_termination"] is False
    assert (
        stage["live_group_observations"] == [{"alive": True, "launcher_code": None}] * 4
    )
    assert observed["failure"] is None
    assert observed["process_failure"] is None
    transition = record(observed["transition"])
    assert transition["emulator"] == observed["identity"]
    assert transition["same_emulator_exited"] is True
    assert transition["launcher_code"] == 0
    assert observed["child_code"] == 0
    assert transition["forced_teardown"] is False
    assert observed["forced"] is False
    assert record(observed["chord"])["pressed"] is True
    assert record(observed["chord"])["released"] is True


@pytest.mark.parametrize(
    ("loss", "failure"),
    [
        ("thread-pre-chord", "ProcessLookupError"),
        ("thread-incomplete-press", "ProcessLookupError"),
        ("thread-incomplete-release", "ProcessLookupError"),
        ("thread-wrong-identity", "ProbeError"),
        ("thread-stat-denied", "PermissionError"),
        ("thread-metadata-denied", "PermissionError"),
        ("thread-metadata-missing", "FileNotFoundError"),
        ("thread-metadata-wrong-pid", "ProbeError"),
        ("thread-metadata-wrong-start", "ProbeError"),
        ("thread-metadata-not-zombie", "ProcessLookupError"),
        ("thread-metadata-malformed", "ProbeError"),
        ("thread-metadata-oversized", "ProbeError"),
        ("thread-timeout", "TransitionError"),
        ("thread-lease-loss", "RuntimeError"),
        ("thread-launcher-error", "TransitionError"),
    ],
)
def test_zombie_leader_recovery_preserves_failure_barriers(
    tmp_path: Path, loss: str, failure: str
) -> None:
    """Actual live workers cannot waive identity, metadata, chord or exit gates."""
    observed = standalone_launch(tmp_path, "xbox-xemu", loss)
    assert observed["transition"] is None
    assert observed["failure"] == failure
    stage = record(observed["stage"])
    zombie = record(stage["zombie"])
    assert zombie["state"] == "Z"
    assert zombie["pidfd_live"] is True
    assert zombie["start"] == record(observed["identity"])["start"]
    if loss == "thread-pre-chord":
        assert observed["chord"] is None
    elif loss == "thread-incomplete-release":
        assert record(observed["chord"])["released"] is False
    else:
        assert record(observed["chord"])["released"] is True
    if loss == "thread-incomplete-press":
        assert record(observed["chord"])["pressed"] is False
    if loss == "thread-timeout":
        assert observed["child_code"] is None
        waiting_polls = stage["waiting_polls"]
        assert isinstance(waiting_polls, int)
        assert waiting_polls >= SHUTDOWN_WAIT_POLLS
        assert stage["waiting_live"] is True
        assert stage["premature_termination"] is False
    elif loss == "thread-lease-loss":
        assert stage["waiting_polls"] == LEASE_FAILURE_POLL
        assert stage["waiting_live"] is True
        assert observed["child_code"] is None
        assert stage["premature_termination"] is False
    if loss in ("thread-timeout", "thread-lease-loss"):
        rows = stage["live_group_observations"]
        assert isinstance(rows, list)
        assert len(rows) >= MIN_THREAD_GROUP_TASKS
        assert all(row == {"alive": True, "launcher_code": None} for row in rows)
    elif loss == "thread-launcher-error":
        assert observed["child_code"] == FAILURE_EXIT
    else:
        attribution = record(observed["process_failure"])
        assert attribution["role"] == "emulator"
        assert attribution["pidfd_live"] is True
        assert attribution["proc_state"] == "Z"
    assert observed["forced"] is False


@pytest.mark.parametrize("state", ["zombie", "reaped", "thread-zombie"])
def test_final_source_loss_stays_failed_when_the_emulator_is_live(
    tmp_path: Path, state: str
) -> None:
    """Final-source death or a zombie leader still fails, even after the chord."""
    completed = subprocess.run(  # noqa: S603  # Fixed process-lifetime fixture.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_final_source_loss.py"),
            str(tmp_path),
            state,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    observed = record(json.loads(completed.stdout))
    assert observed["failure"] == (
        "FileNotFoundError" if state == "reaped" else "ProcessLookupError"
    )
    assert observed["emulator_live"] is True
    assert observed["termination"] is None
    attribution = record(observed["process_failure"])
    source = record(observed["source"])
    assert attribution["role"] == "final-source"
    assert attribution["pid"] == source["pid"]
    assert attribution["expected_start"] == source["start"]
    assert attribution["pidfd_live"] is (state == "thread-zombie")
    assert attribution["proc_state"] == ("unavailable" if state == "reaped" else "Z")
    assert attribution["current_start"] == (
        None if state == "reaped" else source["start"]
    )
    if state == "thread-zombie":
        tasks = observed["source_tasks"]
        assert isinstance(tasks, int)
        assert tasks >= MIN_THREAD_GROUP_TASKS
