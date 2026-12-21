"""Run the authoritative installed runtime inventory through NativeSession."""

import pytest

from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import record, sequence
from batocera_gow.runtime.integration_cases import CASES, get_case

pytestmark = pytest.mark.wolf


@pytest.mark.parametrize("case_id", [case.id for case in CASES])
def test_native_case(native_session: NativeSession, case_id: str) -> None:
    """Missing media, evidence or review cannot become a green runtime skip."""
    report = native_session.run(case_id)
    rows = [record(value) for value in sequence(report["cases"])]
    assert len(rows) == 1
    row = rows[0]
    assert row["case_id"] == case_id
    definition = get_case(case_id)
    if not definition.applicable(native_session.config.image_selection):
        assert row["status"] == "inapplicable"
        return
    assert report["evidence_complete"] is True
    assert report["cleanup_complete"] is True
    assert row["status"] == "passed", row
    assert report["status"] == "passed"
    assert report["acceptance_complete"] is True
