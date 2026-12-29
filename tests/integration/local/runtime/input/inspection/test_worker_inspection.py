"""Test worker inspection."""

import pytest

from batocera_gow.runtime.input.admission import DiagnosticError
from tests.integration.local.runtime.input.inspection.proc_fixtures import (
    RuntimeFiles,
)
from tests.integration.local.runtime.input.inspection.worker_fixtures import (
    assert_legacy_worker_inspection_failure,
    assert_legacy_worker_inspection_success,
    observe_legacy_worker_session,
    prepare_legacy_worker_files,
    prepare_legacy_worker_session,
)


def test_legacy_transport_inspection_refuses_unpinned_worker(
    runtime_files: RuntimeFiles,
) -> None:
    """Root status without a Worker lifetime cannot supply diagnostic expectations."""
    runtime_files.status["display_backend"] = "xwayland-openbox"
    runtime_files.publish()
    with pytest.raises(DiagnosticError, match="Legacy transport"):
        runtime_files.inspect({"transport_diagnostic": True})


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "worker-start",
        "missing-reader",
        "foreign-reader",
        "wrong-release",
        "missing-authority-reader",
        "foreign-authority-reader",
        "duplicate-authority-reader",
        "unsafe-cookie",
        "missing-cookie",
        "worker-not-connected",
        "wrong-session-display",
        "unsafe-session-metadata",
        "missing-final",
        "missing-creator",
        "wrong-final-node",
        "oversized-environment",
        "changed-final-node",
    ],
)
def test_legacy_transport_inspection_observes_only_pinned_worker_final_reader(
    runtime_files: RuntimeFiles, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Actual proc-style files and pidfds bind the Worker, source and selected image."""
    metadata = prepare_legacy_worker_files(
        runtime_files=runtime_files, monkeypatch=monkeypatch, fault=fault
    )
    session, application_inodes = prepare_legacy_worker_session(runtime_files, fault)
    observe_legacy_worker_session(
        runtime_files=runtime_files,
        monkeypatch=monkeypatch,
        fault=fault,
        session=session,
        application_inodes=application_inodes,
    )
    runtime_files.status.update(
        worker_pid=7,
        worker_start=701 if fault == "worker-start" else 700,
        worker_connected=fault != "worker-not-connected",
        sources=[
            {
                "role": "final",
                "name": "batocera hotkeys",
                "source_pid": 0 if fault == "missing-creator" else 23,
                "node": "/dev/input/event10",
                "sysname": "input10",
            }
        ],
    )
    if fault == "missing-final":
        runtime_files.status["sources"] = []
    runtime_files.publish()
    if fault != "none":
        assert_legacy_worker_inspection_failure(
            runtime_files=runtime_files, fault=fault, metadata=metadata
        )
    else:
        assert_legacy_worker_inspection_success(runtime_files)
