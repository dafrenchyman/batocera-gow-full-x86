"""Test actor authority."""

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
        ("uid", "App real/effective/saved identity differs"),
        ("caps", "Capability-free non-root app ancestry not observed"),
        ("ancestry", "Native process is outside owned app ancestry"),
        ("creator", "Stock service lacks its sole retained creator"),
        ("inherited-creator", "Non-service native process retained UInput"),
        ("final", "Native compositor has no final input descriptor"),
        ("final-relative", "Native final relative capabilities differ"),
    ],
)
def test_native_snapshot_never_turns_live_authority_failures_into_transient_exit(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    message: str,
) -> None:
    """The same public native inspection retains each required negative gate."""
    prepare_native_runtime(runtime_files, monkeypatch)
    if fault in {"uid", "caps"}:
        fields = {"Uid": "0\t0\t0\t0"} if fault == "uid" else {"CapEff": "1"}
        runtime_files.process(
            22, 1, [1000], "/opt/gow-full-x86/startup.py", fields=fields
        )
    elif fault == "ancestry":
        runtime_files.process(71, 99, [1000], "/usr/bin/unowned-native-child")
        (runtime_files.root / "proc/71/fd").mkdir()
    elif fault == "creator":
        (runtime_files.root / "proc/22/fd/9").unlink()
    elif fault == "inherited-creator":
        path = runtime_files.root / "proc/23/fd/9"
        path.touch()
        runtime_files.devices[path] = runtime_files.devices[
            runtime_files.root / "dev/uinput"
        ]
    elif fault == "final-relative":
        runtime_files.final_relative = [0, 1]
    else:
        (runtime_files.root / "proc/23/fd/64").unlink()
    with pytest.raises(DiagnosticError, match=message):
        runtime_files.inspect()


@pytest.mark.parametrize(
    "cap_bnd",
    [None, "", "1", "0000000000000001", "0" * 15, "0" * 17, "not-hex"],
)
def test_native_producer_refuses_unobserved_or_retained_bounding_capabilities(
    runtime_files: RuntimeFiles,
    monkeypatch: pytest.MonkeyPatch,
    cap_bnd: str | None,
) -> None:
    """Missing or nonzero actual proc fields never become a fabricated zero."""
    prepare_native_runtime(runtime_files, monkeypatch)
    runtime_files.child(71)
    status = runtime_files.root / "proc/71/status"
    content = status.read_text(encoding="utf-8")
    assert "CapBnd:\t0000000000000000\n" in content
    status.write_text(
        content.replace(
            "CapBnd:\t0000000000000000\n",
            "" if cap_bnd is None else f"CapBnd:\t{cap_bnd}\n",
        ),
        encoding="utf-8",
    )
    with pytest.raises(
        DiagnosticError, match="Capability-free non-root app ancestry not observed"
    ):
        runtime_files.inspect()


@pytest.mark.parametrize(
    "approved",
    [
        None,
        [],
        "22",
        [True],
        [0],
        [-1],
        ["22"],
        [22, 22],
        [99999],
        [23],
        [7, 22, 23],
    ],
)
def test_invalid_approval_cannot_borrow_capable_app_uid_process(
    runtime_files: RuntimeFiles, approved: object
) -> None:
    """Capability-free processes with device groups do not establish ancestry."""
    runtime_files.status["approved_process_ids"] = approved
    runtime_files.publish()
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_absent_approval_cannot_borrow_capable_app_uid_process(
    runtime_files: RuntimeFiles,
) -> None:
    """A missing ProcessTree approval field supplies no application authority."""
    del runtime_files.status["approved_process_ids"]
    runtime_files.publish()
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_restricted_unapproved_process_is_not_exempted_by_name(
    runtime_files: RuntimeFiles,
) -> None:
    """Only application approval changes device requirements, never worker spelling."""
    runtime_files.process(7, 1, [1000], "/usr/bin/unrelated-support")
    result = runtime_files.inspect()
    assert {record(v)["pid"] for v in sequence(result["credentials"])} == {7, 22, 23}
    assert {record(v)["pid"] for v in sequence(result["uinput_actors"])} == {22, 23}


@pytest.mark.parametrize("parent", [1, 7, 23, 99999])
def test_approved_probe_outside_live_application_branch_is_rejected(
    runtime_files: RuntimeFiles, parent: int
) -> None:
    """Approval numbers alone cannot authorize a sibling, cycle or foreign actor."""
    runtime_files.process(
        23,
        parent,
        [0, 1000],
        "batocera_gow.runtime.diagnostics.input.receiver.entrypoint",
    )
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_denied_approved_probe_cannot_borrow_root_or_unapproved_access(
    runtime_files: RuntimeFiles,
) -> None:
    """Even a capable approved runtime and extra capable sibling cannot mask denial."""
    runtime_files.process(
        23, 22, [1000], "batocera_gow.runtime.diagnostics.input.receiver.entrypoint"
    )
    runtime_files.process(
        24, 1, [0, 1000], "batocera_gow.runtime.diagnostics.input.receiver.entrypoint"
    )
    with pytest.raises(DiagnosticError, match="Native app cannot read/write uinput"):
        runtime_files.inspect()


@pytest.mark.parametrize("pid", [7, 23])
@pytest.mark.parametrize(
    "fields",
    [
        {"Uid": "1000 0 1000 1000"},
        {"Gid": "1000 0 1000 1000"},
        {"Uid": "2000 2000 2000 2000"},
        {"Gid": "2000 2000 2000 2000"},
        {"CapInh": "0000000000000001"},
        {"CapPrm": "0000000000000001"},
        {"CapEff": "0000000000000001"},
        {"CapAmb": "0000000000000001"},
        {"NoNewPrivs": "0"},
    ],
)
def test_worker_and_actor_privilege_checks_remain_mandatory(
    runtime_files: RuntimeFiles, pid: int, fields: dict[str, str]
) -> None:
    """Neither restricted support nor approved application roles waive credentials."""
    runtime_files.process(
        pid,
        1 if pid == 7 else 22,
        [1000] if pid == 7 else [0, 1000],
        "/opt/gow-full-x86/input_worker.py"
        if pid == 7
        else "batocera_gow.runtime.diagnostics.input.receiver.entrypoint",
        fields=fields,
    )
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()


def test_dead_approved_application_root_cannot_qualify_live_probe(
    runtime_files: RuntimeFiles,
) -> None:
    """A readable pidfd closes ancestry even when proc files and approval remain."""
    runtime_files.dead.add(22)
    with pytest.raises(DiagnosticError):
        runtime_files.inspect()
