"""Test source supervisor."""

import ctypes
import errno
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    NativeError,
    record,
)
from batocera_gow.host.native.validation.source_logs import (
    admit_source_log_settlement,
)
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.input.process_pins import (
    LIBC,
    OwnedProcess,
)

from .resources import HELPERS
from .source_supervision_fixtures import (
    sample_source,
    supervised_source,
    wait_for_adopted_exit_sample,
    wait_for_stock_status,
)


@pytest.mark.parametrize("code", [0, 37, -signal.SIGTERM])
def test_supervisor_preserves_stock_argv_environment_identity_and_wait_status(
    tmp_path: Path, code: int
) -> None:
    """Kernel env, credentials, cwd and argv are unaffected by the extra parent."""
    command = [
        sys.executable,
        str(HELPERS / "runtime_evidence_child.py"),
        "stock-identity",
        str(code),
        "--opaque",
        "spaces stay",
    ]
    environment = {"LC_ALL": "C", "TEST_OPAQUE": "space stays", "PYTHONUTF8": "0"}
    with (
        (tmp_path / "stock").open("w+b") as direct,
        (tmp_path / "supervised").open("w+b") as nested,
    ):
        stock = subprocess.run(  # noqa: S603 - maintained fixture argv.
            command, env=environment, stdout=direct, check=False
        )
        launcher = SourceLogLauncher.start(
            command=command, stdout=nested, env=environment
        )
        try:
            assert launcher.owner.wait(timeout=2) == 0
            direct.seek(0)
            nested.seek(0)
            original = direct.read()
            assert nested.read() == original
            # The interpreter may open its own files. Neither private
            # supervisor descriptor should be among the identical FD lists.
            assert b"memfd:stock-launch-environment" not in original
            assert b"socket:[" not in original
            assert launcher.poll() == stock.returncode == code
            proof = launcher.observation()
            assert (
                record(proof["launcher"])["pid"] != record(proof["supervisor"])["pid"]
            )
        finally:
            launcher.stop()
            launcher.close()


def test_failed_exec_and_lost_supervisor_are_not_natural_settlement(
    tmp_path: Path,
) -> None:
    """Exec failure keeps its errno, and supervisor death is not the stock status."""
    launcher = SourceLogLauncher.start(
        command=[str(tmp_path / "absent")], stdout=subprocess.DEVNULL, env=None
    )
    try:
        assert launcher.owner.wait(timeout=2) != 0
        proof = launcher.observation()
        assert proof["status"] == "failed"
        assert proof["errno"] == errno.ENOENT
        assert launcher.poll() is None
    finally:
        launcher.close()

    previous = ctypes.c_int()
    assert LIBC.prctl(37, ctypes.byref(previous), 0, 0, 0) == 0
    assert LIBC.prctl(36, 1, 0, 0, 0) == 0
    try:
        with supervised_source(tmp_path / "duckstation.log", "ordinary") as (
            launcher,
            actor,
            release,
            _,
        ):
            launcher.owner.kill()
            assert launcher.owner.wait(timeout=2) == -signal.SIGKILL
            try:
                proof = launcher.observation()
                assert proof["status"] == "lost"
                assert launcher.poll() is None
            finally:
                os.write(release, b"1")
                assert launcher.pidfd is not None
                assert select.select([actor.fd, launcher.pidfd], [], [], 2)[0]
                assert select.select([launcher.pidfd], [], [], 2)[0]
                os.waitpid(launcher.pid, 0)
    finally:
        assert LIBC.prctl(36, previous.value, 0, 0, 0) == 0


def test_lost_completion_keeps_original_unsettled_exit(tmp_path: Path) -> None:
    """Losing the original reaper after stock exit is not a transient helper exit."""
    previous = ctypes.c_int()
    assert LIBC.prctl(37, ctypes.byref(previous), 0, 0, 0) == 0
    assert LIBC.prctl(36, 1, 0, 0, 0) == 0
    try:
        with supervised_source(tmp_path / "log", "orphan") as (
            launcher,
            _,
            release,
            output,
        ):
            os.write(release, b"1")
            assert select.select([output], [], [], 2)[0]
            marker, pid = os.read(output, 128).split()
            assert marker == b"orphan"
            orphan = OwnedProcess(int(pid))
            try:
                assert wait_for_stock_status(launcher) == 0
                wait_for_adopted_exit_sample(launcher)
                launcher.owner.kill()
                assert launcher.owner.wait(timeout=2) == -signal.SIGKILL
                evidence = launcher.exit_evidence()
                assert evidence["latest_status"] == "lost"
                assert evidence["report_eof"] is True
                assert evidence["reaped"] is None
                assert evidence["at_exit"] is not None
                assert launcher.poll() == 0
                assert launcher.observation()["kernel_empty"] is False
            finally:
                os.write(release, b"2")
                assert select.select([orphan.fd], [], [], 2)[0]
                os.waitpid(orphan.pid, 0)
                orphan.close()
    finally:
        assert LIBC.prctl(36, previous.value, 0, 0, 0) == 0


@pytest.mark.parametrize(
    "damage", ["none", "replaced", "malformed", "partial", "late", "time-splice"]
)
def test_host_refuses_invalid_settlement_from_a_real_stock_launch(
    tmp_path: Path, damage: str
) -> None:
    """Retention rechecks actors, receipt completeness, types and deadline."""
    source = tmp_path / "duckstation.log"
    with supervised_source(source, "ordinary") as (launcher, actor, release, _):
        with source.open("rb") as stream:
            os.write(release, b"1")
            assert launcher.owner.wait(timeout=2) == 0
            _, log = sample_source(
                descriptor=stream.fileno(),
                launcher=launcher,
                actor=actor,
                directory=tmp_path,
            )
        assert log["status"] == "passed"
        proof = record(log["supervision"])
        log["supervision"] = proof
        first = dict(proof)
        assert launcher.identity is not None
        now = time.monotonic()
        mount = {"mount_id": "1", "capacity_bytes": 4096, "available_bytes": 2048}
        log.update(mount)
        log.update(
            rotated_logs="same-filesystem",
            completed_monotonic=now,
            initial_supervision=first,
            exit_deadline=now + 1,
        )
        report: dict[str, object] = {
            "source_log_settlement": log,
            "source_log_containment": mount,
            "source_log_supervision": first,
            "termination_observation": {
                "observed_monotonic": now,
                "source_log_supervision": first,
                "emulator": {"pid": actor.pid, "start": actor.start, "live": False},
                "launcher": {
                    "pid": launcher.pid,
                    "start": launcher.identity.start,
                    "code": 0,
                },
            },
            "launcher_operation": {
                "status": "returned",
                "process_coverage": "observed",
                "pid": launcher.pid,
                "start": launcher.identity.start,
                "supervisor": {
                    "pid": launcher.owner.pid,
                    "start": launcher.owner_start,
                },
            },
            "transition": {
                "emulator": {"pid": actor.pid, "start": actor.start},
                "exit_deadline": now + 1,
            },
        }
        if damage == "none":
            admit_source_log_settlement(report)
            return
        if damage == "replaced":
            proof["launcher"] = {**record(proof["launcher"]), "pid": launcher.owner.pid}
        elif damage == "malformed":
            proof["kernel_empty"] = 1
        elif damage == "partial":
            del proof["report_eof"]
        elif damage == "time-splice":
            first.update(status="unsettled", kernel_empty=False, report_eof=False)
        else:
            log["exit_deadline"] = now
        with pytest.raises(NativeError, match="lacks timely proof"):
            admit_source_log_settlement(report)
