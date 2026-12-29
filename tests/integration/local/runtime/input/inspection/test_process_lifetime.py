"""Test process lifetime."""

import os
import select
import signal

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.diagnostics.input.inspection import native as diagnostics
from batocera_gow.runtime.input.admission import DiagnosticError
from tests.integration.local.runtime.input.inspection.native_fixtures import (
    prepare_native_runtime,
)
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)
from tests.integration.local.runtime.input.inspection.shortcut_fixtures import (
    prepare_shortcut_runtime,
)


@pytest.mark.parametrize(
    "lifetime",
    [
        "late-live",
        "exited",
        "reaped",
        "frontend-exited",
        "daemon-exited",
        "compositor-exited",
    ],
)
def test_native_inspection_pins_discovered_live_actors_before_publication(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    lifetime: str,
) -> None:
    """Real child pidfds distinguish transient app exit from required-root loss."""
    prepare_native_runtime(runtime_files, monkeypatch)
    lost_root = {"daemon-exited": 22, "compositor-exited": 23}.get(lifetime)
    if lifetime == "late-live":

        def discover_after_first_pin(_pid: int) -> None:
            runtime_files.before_pin = None
            runtime_files.child(71)
            runtime_files.late_processes.append(71)

        runtime_files.before_pin = discover_after_first_pin
    else:
        pid = (
            lost_root
            if lost_root is not None
            else 24
            if lifetime == "frontend-exited"
            else 71
        )
        child = runtime_files.child(pid)

        def exit_before_pin(observed_pid: int) -> None:
            if observed_pid == pid:
                runtime_files.before_pin = None
                child.terminate()
                os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
                if lifetime == "reaped":
                    child.wait(timeout=5)

        runtime_files.before_pin = exit_before_pin
    if lost_root is not None:
        with pytest.raises(DiagnosticError, match="roots are no longer live"):
            runtime_files.inspect()
        return
    observed = runtime_files.inspect()
    credentials = sequence(observed["credentials"])
    pids = {record(credential)["pid"] for credential in credentials}
    expected = {22, 23, 24}
    if lifetime == "late-live":
        expected.add(71)
    elif lifetime == "frontend-exited":
        expected.remove(24)
    assert pids == expected
    assert sequence(observed["uinput_actors"]) == [
        {
            "pid": 22,
            "parent_pid": 1,
            "start_time_ticks": 2200,
            "retained_creator": True,
            "raw_node_authority": False,
        }
    ]


@pytest.mark.parametrize("fault", ["permission", "parse"])
def test_native_snapshot_does_not_omit_live_unpinnable_or_malformed_candidates(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Only known exit/disappearance permits omission, not observation failure."""
    prepare_native_runtime(runtime_files, monkeypatch)
    runtime_files.child(71)

    def corrupt_live_pin(pid: int) -> None:
        if pid != 71:
            return
        if fault == "permission":
            raise PermissionError(13, "owned fixture refuses a live pin")
        (runtime_files.root / "proc/71/stat").write_text("malformed owned metadata")

    runtime_files.before_pin = corrupt_live_pin
    if fault == "permission":
        with pytest.raises(PermissionError):
            runtime_files.inspect()
    else:
        with pytest.raises(DiagnosticError, match="ancestry not observed"):
            runtime_files.inspect()


def test_native_snapshot_omits_an_exited_nonrequired_actor_after_audit(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real audited child's exit is not authority and cannot kill the snapshot."""
    prepare_native_runtime(runtime_files, monkeypatch)
    child = runtime_files.child(71)
    descriptor = os.pidfd_open(71)
    try:
        assert select.select([descriptor], [], [], 0)[0] == []

        def exit_after_credential_audit() -> list[tuple[int, int]]:
            child.terminate()
            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
            return [(1, 11), (22, 9)]

        credentials, actors = diagnostics.native_application_credentials(
            status=runtime_files.status,
            uid=1000,
            gid=1000,
            uinput=runtime_files.devices[runtime_files.root / "dev/uinput"],
            expected_init=runtime_files.init_identity,
            shortcut={},
            observe_creators=exit_after_credential_audit,
        )
        assert select.select([descriptor], [], [], 0)[0] == [descriptor]
        assert {credential["pid"] for credential in credentials} == {22, 23, 24}
        assert [actor["pid"] for actor in actors] == [22]
        assert child.wait(timeout=5) == -signal.SIGTERM
    finally:
        os.close(descriptor)


@pytest.mark.parametrize("changed", ["parent", "start"])
def test_native_snapshot_refuses_live_identity_drift_after_audit(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    """A still-live pidfd cannot excuse a changed observed ancestry or lifetime."""
    prepare_native_runtime(runtime_files, monkeypatch)
    child = runtime_files.child(71)
    descriptor = os.pidfd_open(71)
    try:

        def change_after_credential_audit() -> list[tuple[int, int]]:
            if changed == "parent":
                runtime_files.process(71, 24, [1000], "/usr/bin/owned-native-child")
            else:
                (runtime_files.root / "proc/71/stat").write_text(
                    "71 (fixture actor) S 23 " + "0 " * 17 + "7101\n",
                    encoding="utf-8",
                )
            return [(1, 11), (22, 9)]

        with pytest.raises(DiagnosticError, match="identity changed"):
            diagnostics.native_application_credentials(
                status=runtime_files.status,
                uid=1000,
                gid=1000,
                uinput=runtime_files.devices[runtime_files.root / "dev/uinput"],
                expected_init=runtime_files.init_identity,
                shortcut={},
                observe_creators=change_after_credential_audit,
            )
        assert select.select([descriptor], [], [], 0)[0] == []
        assert child.poll() is None
    finally:
        os.close(descriptor)


def test_native_snapshot_refuses_active_shortcut_child_exit_after_audit(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The already-published semantic generation never becomes optional."""
    prepare_native_runtime(runtime_files, monkeypatch)
    shortcut = prepare_shortcut_runtime(runtime_files, monkeypatch, "empty-action-only")
    child = runtime_files.children[42]

    def exit_after_credential_audit() -> list[tuple[int, int]]:
        child.terminate()
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        return [(1, 11), (22, 9)]

    with pytest.raises(DiagnosticError):
        diagnostics.native_application_credentials(
            status=runtime_files.status,
            uid=1000,
            gid=1000,
            uinput=runtime_files.devices[runtime_files.root / "dev/uinput"],
            expected_init=runtime_files.init_identity,
            shortcut=shortcut,
            observe_creators=exit_after_credential_audit,
        )
    assert child.wait(timeout=5) == -signal.SIGTERM


@pytest.mark.parametrize("pid", [22, 23])
def test_native_snapshot_rejects_published_actor_exit_after_pin(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    pid: int,
) -> None:
    """A required display/input root exit never returns live authority."""
    prepare_native_runtime(runtime_files, monkeypatch)
    child = runtime_files.child(pid)
    runtime_files.process(72, 23, [1000], "/usr/bin/later-owned-child")
    (runtime_files.root / "proc/72/fd").mkdir()

    def exit_after_pin(observed_pid: int) -> None:
        if observed_pid == 72:
            child.terminate()
            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)

    runtime_files.before_pin = exit_after_pin
    with pytest.raises(DiagnosticError, match="identity changed during inspection"):
        runtime_files.inspect()
