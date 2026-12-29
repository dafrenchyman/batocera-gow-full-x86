"""Test proc reads."""

import errno
import os
import shutil
import signal

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.diagnostics.input.inspection import credentials, native
from batocera_gow.runtime.diagnostics.input.inspection import (
    processes as diagnostic_processes,
)
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.processes import process_identity
from tests.integration.local.runtime.input.inspection.native_fixtures import (
    prepare_native_runtime,
)
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)
from tests.integration.local.runtime.input.inspection.proc_read_fixtures import (
    damage_optional_proc_read,
    schedule_native_proc_read,
)
from tests.integration.local.runtime.input.inspection.shortcut_fixtures import (
    prepare_shortcut_runtime,
)


@pytest.mark.parametrize("stage", ["creator", "identity"])
@pytest.mark.parametrize(
    "fault", ["no-loss", "exit", "live-missing", "permission", "exited-permission"]
)
def test_native_inspection_omits_only_confirmed_optional_exit_at_proc_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    fault: str,
) -> None:
    """Missing proc files need the inspected child's own pinned exit evidence."""
    prepare_native_runtime(runtime_files, monkeypatch)
    child = runtime_files.child(71)
    original_open = os.pidfd_open
    pinned: list[int] = []

    def pin(pid: int, flags: int = 0) -> int:
        descriptor = original_open(pid, flags)
        if pid == 71:
            pinned.append(descriptor)
        return descriptor

    def at_read() -> None:
        damage_optional_proc_read(
            runtime_files=runtime_files,
            child=child,
            pinned=pinned,
            stage=stage,
            fault=fault,
        )

    monkeypatch.setattr(os, "pidfd_open", pin)
    schedule_native_proc_read(
        runtime_files=runtime_files,
        monkeypatch=monkeypatch,
        pid=71,
        stage=stage,
        action=at_read,
    )
    if fault in {"permission", "exited-permission", "live-missing"}:
        error = FileNotFoundError if fault == "live-missing" else PermissionError
        with pytest.raises(error):
            runtime_files.inspect()
    else:
        observed = runtime_files.inspect()
        expected = {22, 23, 24} if fault == "exit" else {22, 23, 24, 71}
        assert {
            record(item)["pid"] for item in sequence(observed["credentials"])
        } == expected
        assert [
            record(item)["pid"] for item in sequence(observed["uinput_actors"])
        ] == [22]
    assert (child.poll() is None) == (fault not in {"exit", "exited-permission"})
    for descriptor in pinned:
        with pytest.raises(OSError, check=lambda failure: failure.errno == errno.EBADF):
            os.fstat(descriptor)


@pytest.mark.parametrize("stage", ["creator", "identity"])
@pytest.mark.parametrize("pid", [22, 23, 42])
def test_native_inspection_refuses_required_exit_at_proc_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
    pid: int,
) -> None:
    """Neither required root nor active shortcut loss becomes optional absence."""
    prepare_native_runtime(runtime_files, monkeypatch)
    if pid == 42:
        prepare_shortcut_runtime(runtime_files, monkeypatch, "empty-action-only")
        child = runtime_files.children[42]
    else:
        child = runtime_files.child(pid)

    def expire() -> None:
        child.terminate()
        assert child.wait(timeout=5) == -signal.SIGTERM
        path = runtime_files.root / f"proc/{pid}"
        if stage == "creator":
            shutil.rmtree(path / "fd")
        else:
            (path / "stat").unlink()

    schedule_native_proc_read(
        runtime_files=runtime_files,
        monkeypatch=monkeypatch,
        pid=pid,
        stage=stage,
        action=expire,
    )

    with pytest.raises((DiagnosticError, FileNotFoundError)):
        runtime_files.inspect()
    assert child.poll() == -signal.SIGTERM


@pytest.mark.parametrize("fault", ["malformed", "parent", "start"])
@pytest.mark.parametrize("exited", [False, True])
def test_native_inspection_refuses_invalid_identity_even_if_child_ends_during_read(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    exited: bool,  # noqa: FBT001 - explicit lifetime control.
) -> None:
    """Only missing metadata, never a parsed mismatch or malformed row, is excused."""
    prepare_native_runtime(runtime_files, monkeypatch)
    child = runtime_files.child(71)
    original_identity = process_identity
    calls = 0

    def identity(pid: int) -> tuple[int, int]:
        nonlocal calls
        if pid == 71:
            calls += 1
            if calls == 2:
                if exited:
                    child.terminate()
                    assert child.wait(timeout=5) == -signal.SIGTERM
                value = (
                    "malformed"
                    if fault == "malformed"
                    else f"71 (fixture actor) S {24 if fault == 'parent' else 23} "
                    + "0 " * 17
                    + f"{7101 if fault == 'start' else 7100}\n"
                )
                (runtime_files.root / "proc/71/stat").write_text(
                    value, encoding="utf-8"
                )
        return original_identity(pid)

    for module in (credentials, diagnostic_processes, native):
        monkeypatch.setattr(module, "process_identity", identity)
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()
    assert (child.poll() is None) == (not exited)
