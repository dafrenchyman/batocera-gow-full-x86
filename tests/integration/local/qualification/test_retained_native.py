"""Saved native readers reopen original proof independently of review models."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.qualification.admission import BuildSnapshot
from tests.integration.local.native.session.session_fixtures import (
    completed_native_receivers,
    native_receiver_config,
)
from tests.integration.local.qualification.review_fixtures import (
    qualification_session_path,
)


@pytest.mark.parametrize("damage", ["missing-case", "changed-inventory"])
def test_current_native_reader_never_admits_component_model_evidence(
    review_resume_inputs: tuple[BuildSnapshot, Path, Path, Path, dict[str, object]],
    damage: str,
) -> None:
    """Orchestration component outputs are not versioned complete native cases."""
    _, original, _, _, _ = review_resume_inputs
    path = qualification_session_path(original)
    component = json.loads(path.read_bytes())
    component["cases"] = (
        [] if damage == "missing-case" else [{"case_id": "unknown", "status": "passed"}]
    )
    path.write_bytes(json.dumps(component).encode())
    with pytest.raises(NativeError, match="Unsupported"):
        validate_saved_run(path, require_all=True)


@pytest.mark.parametrize("damage", ["root-missing", "consumer-changed"])
def test_retained_native_transport_reopens_original_independent_bytes(
    tmp_path: Path,
    damage: str,
) -> None:
    """Strict admission is independent of the orchestration review component."""
    report, path = completed_native_receivers(
        tmp_path / "transport", native_receiver_config()
    )
    assert validate_saved_run(path)["status"] == "passed"
    row = record(sequence(report["cases"])[0])
    proof = record(row["native_transport"])
    directory = path.parent / str(row["artifact_directory"])
    target = directory / (
        str(record(proof["root"])["raw_path"])
        if damage == "root-missing"
        else "receivers-native-transport-consumers-raw.json"
    )
    assert target.is_file()
    if damage == "root-missing":
        target.unlink()
    else:
        target.write_bytes(b"{}")
    before = path.read_bytes()
    with pytest.raises(NativeError):
        validate_saved_run(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize("damage", ["behavior", "cleanup", "contract", "probe"])
def test_retained_case_failure_cannot_be_repaired_by_carried_pass_status(
    tmp_path: Path,
    damage: str,
) -> None:
    """Reject altered original case proof despite a carried passing status."""
    report, path = completed_native_receivers(
        tmp_path / "transport", native_receiver_config()
    )
    assert validate_saved_run(path)["status"] == "passed"
    row = record(sequence(report["cases"])[0])
    if damage == "probe":
        files = record(record(row["evidence"])["files"])
        (
            path.parent
            / str(row["artifact_directory"])
            / str(files["transport-probe.json"])
        ).write_bytes(b"{}")
    else:
        if damage == "behavior":
            row["behavior"] = "failed"
        elif damage == "cleanup":
            row["cleanup"] = {**record(row["cleanup"]), "status": "failed"}
        else:
            row["contract_version"] = True
        report["cases"] = [row, *sequence(report["cases"])[1:]]
        path.write_bytes(json.dumps(report).encode())
    with pytest.raises(NativeError):
        validate_saved_run(path)
