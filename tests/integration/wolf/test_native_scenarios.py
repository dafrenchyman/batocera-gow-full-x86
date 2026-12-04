"""Run maintained frontend, receivers and release-selected native assertions."""

import pytest

from batocera_gow.host.native_matrix import RECEIVER_CASES
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import record, sequence
from batocera_gow.runtime.media_catalog import EMULATOR_CASES, emulator_cases
from batocera_gow.runtime.native_transport_diagnostic import TRANSPORT_CASES

pytestmark = pytest.mark.wolf


def test_frontend(native_session: NativeSession) -> None:
    """Normal frontend readiness includes actual final-input transport evidence."""
    report = native_session.run("frontend")
    assert report["status"] == "passed"
    assert report["evidence_complete"] is True
    assert report["cleanup_complete"] is True


def test_receiver(native_session: NativeSession, pytestconfig: pytest.Config) -> None:
    """Assert complete release-selected receivers or one explicitly selected case."""
    receiver: str | None = pytestconfig.getoption("native_receiver_case")
    if receiver is not None:
        names: tuple[str, ...] = (receiver,)
    else:
        names = ("receivers",)
    # NativeSession refuses new allocations after a cleanup/blocking barrier.
    reports = [(name, native_session.run(name)) for name in names]
    for name, report in reports:
        rows = [record(value) for value in sequence(report["receiver_checks"])]
        checks = RECEIVER_CASES if name == "receivers" else (name,)
        for check in checks:
            selected = next(row for row in rows if row["name"] == check)
            assert selected["status"] == "passed", check
        assert report["status"] == "passed", name
        assert report["evidence_complete"] is True, name
        assert report["cleanup_complete"] is True, name
        if name == "receivers":
            transport = [
                record(row) for row in sequence(report["native_transport_checks"])
            ]
            assert [row["name"] for row in transport] == list(TRANSPORT_CASES)
            assert all(row["status"] == "passed" for row in transport)


@pytest.mark.parametrize("case", [case.identifier for case in EMULATOR_CASES])
def test_backend(native_session: NativeSession, case: str) -> None:
    """Eligible exact backends exercise stock launch and observed native chord exit."""
    assert case in {
        declaration.identifier
        for declaration in emulator_cases(native_session.config.image_selection)
    }
    report = native_session.run(case)
    rows = [record(value) for value in sequence(report["cases"])]
    selected = next(row for row in rows if row["name"] == case)
    assert report["evidence_complete"] is True
    assert report["cleanup_complete"] is True
    if selected["status"] == "skipped-no-media":
        assert case != "mrboom-mrboom", "Shipped stock content cannot be a media skip"
        assert selected["reason"] == "Skipped: no compatible mounted media"
        pytest.skip("Skipped: no compatible mounted media. No emulator exit coverage.")
    assert selected["status"] == "passed"
    assert report["status"] == "passed"
    assert report["emulator_exit_coverage"] != "No emulator exit coverage"
