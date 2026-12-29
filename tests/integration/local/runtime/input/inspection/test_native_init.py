"""Test native init."""

import os

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.input.admission import DiagnosticError
from tests.integration.local.runtime.input.inspection.native_fixtures import (
    prepare_native_runtime,
)
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)


@pytest.mark.parametrize(
    ("fault", "message"),
    [
        ("none", ""),
        ("uid", "App real/effective/saved identity differs"),
        ("caps", "Capability-free non-root app ancestry not observed"),
        ("groups", "Native app retains supplementary root group"),
        ("creator", "Non-service native process retained UInput"),
    ],
)
def test_native_inspection_admits_confined_adopted_session_child(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    message: str,
) -> None:
    """Owned init ancestry admits a reparented app, not init credentials/authority."""
    prepare_native_runtime(runtime_files, monkeypatch)
    runtime_files.process(71, 1, [1000], "/usr/bin/Xwayland")
    (runtime_files.root / "proc/71/fd").mkdir()
    if fault in {"uid", "caps", "groups"}:
        fields = (
            {"Uid": "1000\t0\t1000\t1000"}
            if fault == "uid"
            else {"CapEff": "1"}
            if fault == "caps"
            else {}
        )
        runtime_files.process(
            71,
            1,
            [0, 1000] if fault == "groups" else [1000],
            "/usr/bin/Xwayland",
            fields=fields,
        )
    elif fault == "creator":
        descriptor = runtime_files.root / "proc/71/fd/9"
        descriptor.touch()
        runtime_files.devices[descriptor] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    if fault != "none":
        with pytest.raises(DiagnosticError, match=message):
            runtime_files.inspect()
        return
    observed = runtime_files.inspect()
    assert {record(item)["pid"] for item in sequence(observed["credentials"])} == {
        22,
        23,
        24,
        71,
    }
    assert [record(item)["pid"] for item in sequence(observed["uinput_actors"])] == [22]


@pytest.mark.parametrize(
    "fault",
    [
        "missing",
        "start",
        "namespace",
        "executable",
        "command",
        "root-identity",
        "boolean",
        "extra",
        "oversize-command",
    ],
)
def test_native_inspection_refuses_unauthenticated_session_init(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """No PID number, UID or executable name substitutes for the bound init."""
    prepare_native_runtime(runtime_files, monkeypatch)
    assert runtime_files.init_identity is not None
    if fault == "missing":
        runtime_files.init_identity = None
    elif fault == "start":
        runtime_files.init_identity["start_time_ticks"] = 101
    elif fault == "namespace":
        runtime_files.init_identity["pid_namespace_inode"] = 1
    elif fault == "executable":
        runtime_files.init_identity["executable_inode"] = 1
    elif fault == "command":
        (runtime_files.root / "proc/1/cmdline").write_bytes(
            b"python3\0/opt/gow-full-x86/runtime.py\0session\0"
        )
    elif fault == "root-identity":
        runtime_files.process(
            1, 0, [1000], "/opt/gow-full-x86/runtime.py", action="entrypoint"
        )
    elif fault == "boolean":
        runtime_files.init_identity["start_time_ticks"] = True
    elif fault == "extra":
        runtime_files.init_identity["unrecognized"] = 1
    elif fault == "oversize-command":
        (runtime_files.root / "proc/1/cmdline").write_bytes(b"x" * 4097)
    with pytest.raises(DiagnosticError, match="Native owned init"):
        runtime_files.inspect()


def test_native_inspection_does_not_bind_init_to_project_source_bytes(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The live init binding survives edits to descriptive project files."""
    prepare_native_runtime(runtime_files, monkeypatch)
    (runtime_files.root / "opt/gow-full-x86/runtime.py").write_bytes(b"edited source")
    observed = record(runtime_files.inspect()["inventory"])
    assert record(observed["/opt/gow-full-x86/runtime.py"])["size"] == len(
        b"edited source"
    )


def test_native_inspection_refuses_init_exit_after_application_snapshot(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The init pin remains mandatory through final app/input validation."""
    prepare_native_runtime(runtime_files, monkeypatch)

    def expire_init(pid: int) -> None:
        if pid == 24:
            os.write(runtime_files.writers[0], b"exited")

    runtime_files.before_pin = expire_init
    with pytest.raises(DiagnosticError, match="Native owned init"):
        runtime_files.inspect()
