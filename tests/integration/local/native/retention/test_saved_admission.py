"""Retired original acceptance never grants new saved-evidence review."""

import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
)
from batocera_gow.host.native.reports.legacy_review import (
    GuestReviewInputs,
    review_mrboom_artifacts,
    review_xemu_artifacts,
    review_xenia_artifacts,
)
from batocera_gow.host.native.reports.retired import (
    admit_retired_case,
    admit_retired_report,
    refuse_new_review,
)
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.producer_fixtures import (
    original_bytes,
    produced,
)
from tests.integration.local.native.retention.ownership_fixtures import (
    last_activity,
    owned,
    owner_policy,
)


def test_actual_saved_producer_retirement_retains_prior_case_not_new_review(
    tmp_path: Path,
) -> None:
    """Exact original acceptance survives retirement without granting new review."""
    path, _world = produced(tmp_path / "producer", ("transport/lifecycle",))
    # Registration must originate before effects. The producer now registers
    # through RunContext; tests do not synthesize an owner from a historic path.
    assert (path.parent / "artifact-owner.json").is_file()
    report = json.loads(path.read_bytes())
    context = json.loads((path.parent / "run-context.json").read_bytes())
    assert report["status"] == "passed"
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(path.parent) + 1
    )
    assert retention.retire(path.parent, report_path=path)["status"] == "retired"
    assert admit_retired_report(path=path, report=report, context=context) == report
    row = record(sequence(report["cases"])[0])
    case_directory = path.parent / str(row["artifact_directory"])
    assert (
        admit_retired_case(
            directory=case_directory,
            row=row,
            definition=get_case("transport/lifecycle"),
            selection=ImageSelection.from_record(report),
        )
        == row
    )
    changed = {**row, "image": "sha256:" + "0" * 64}
    with pytest.raises(NativeError, match="new approval"):
        admit_retired_case(
            directory=case_directory,
            row=changed,
            definition=get_case("transport/lifecycle"),
            selection=ImageSelection.from_record(report),
        )
    with pytest.raises(NativeError, match="new content review"):
        refuse_new_review(path.parent)
    before = original_bytes(path.parent)

    assert validate_saved_run(path) == report
    assert (
        compose_saved_runs((path,), require=("transport/lifecycle",))["status"]
        == "passed"
    )
    assert original_bytes(path.parent) == before


@pytest.mark.parametrize("reviewer", ["mrboom", "xenia", "xemu"])
def test_specialized_review_refuses_expired_original_before_any_new_publication(
    tmp_path: Path,
    reviewer: str,
) -> None:
    """Specialized review refuses retired captures without publishing new records."""
    directory = owned(tmp_path)
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(directory) + 259201
    )
    assert retention.retire(directory)["status"] == "retired"
    before = original_bytes(directory)
    if reviewer == "mrboom":
        with pytest.raises(NativeError, match="Retired captures"):
            review_mrboom_artifacts(
                report_path=directory / "report.json",
                stock_manifest=tmp_path / "not-opened.json",
                reviewer="fixture",
                accepted=(),
                read_current=validate_saved_run,
            )
    else:
        review = (
            review_xenia_artifacts if reviewer == "xenia" else review_xemu_artifacts
        )
        with pytest.raises(NativeError, match="Retired captures"):
            review(
                inputs=GuestReviewInputs(
                    report_path=directory / "report.json",
                    stock_manifest=tmp_path / "not-opened.json",
                    project_root=tmp_path,
                    read_current=validate_saved_run,
                ),
                reviewer="fixture",
                judgments={},
            )
    assert original_bytes(directory) == before


def test_copied_completion_cannot_adopt_original_approved_identity(
    tmp_path: Path,
) -> None:
    """A copied receipt cannot adopt the original approved owner identity."""
    path, _world = produced(tmp_path / "producer", ("transport/lifecycle",))
    report = validate_saved_run(path)
    context = json.loads((path.parent / "run-context.json").read_bytes())
    retention = owner_policy(
        tmp_path / "visibility", now=last_activity(path.parent) + 1
    )
    assert retention.retire(path.parent, report_path=path)["status"] == "retired"
    copied = tmp_path / "copied"
    shutil.copytree(path.parent, copied)
    with pytest.raises(NativeError, match="owner changed"):
        admit_retired_report(path=copied / path.name, report=report, context=context)
    assert validate_saved_run(path) == report
