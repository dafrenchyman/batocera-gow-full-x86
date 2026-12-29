"""Real request payload, process and pipe settlement retain original boundaries."""

import json
import sys
import time
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.native_request import RecoveryDeadline, RequestError, exchange


def test_explicit_recovery_does_not_extend_deadline_for_process_settlement() -> None:
    """Actual success-looking stdout does not extend a spent recovery budget."""
    fixture = Path(__file__).parent / "executable_fixtures/native_request_child.py"
    deadline = RecoveryDeadline(time.monotonic() + 2.45)
    with pytest.raises(RequestError) as caught:
        exchange(
            command=[sys.executable, str(fixture), "payload-before-slow-settlement"],
            payload=b"request\n",
            timeout=15,
            recovery_deadline=deadline,
        )
    elapsed_after_deadline = time.monotonic() - deadline.expires_at
    retained = caught.value.exchange
    assert json.loads(retained.stdout)["ok"] is True
    assert retained.facts["timed_out"] is True
    assert retained.facts["exit_observed"] is False
    assert retained.facts["settled"] is True
    assert retained.facts["settlement_deadline"] == deadline.expires_at
    assert elapsed_after_deadline < 0


@pytest.mark.parametrize(
    ("action", "eof"),
    [("closed-pipes-without-exit", True), ("payload-without-eof", False)],
)
def test_actual_payload_and_pipe_closure_do_not_supply_child_exit(
    action: str,
    *,
    eof: bool,
) -> None:
    """The public exchange observes real independent pipes, exit and cleanup."""
    fixture = Path(__file__).parent / "executable_fixtures/native_request_child.py"
    with pytest.raises(RequestError) as caught:
        exchange([sys.executable, str(fixture), action], b"request\n", timeout=0.25)
    retained = caught.value.exchange
    assert json.loads(retained.stdout)["ok"] is True
    assert retained.stderr == b"unclassified-private\x00\xff\n"
    assert retained.facts["stdout_eof"] is eof
    assert retained.facts["stderr_eof"] is eof
    assert retained.facts["exit_observed"] is False
    assert retained.facts["settled"] is True
    facts = caught.value.facts
    assert facts is not None
    assert record(facts["transport"])["control_lost"] is True


def test_actual_settled_exchange_retains_unclassified_original_stderr() -> None:
    """A real completed child retains bytes that no classifier recognized."""
    fixture = Path(__file__).parent / "executable_fixtures/native_request_child.py"
    retained = exchange(
        [sys.executable, str(fixture), "success"], b"request\n", timeout=2
    )
    assert json.loads(retained.stdout)["result"]["received"] == len(b"request\n")
    assert retained.stderr == b"unclassified-private\x00\xff\n"
    assert all(
        retained.facts[key] is True
        for key in (
            "exit_observed",
            "stdout_eof",
            "stderr_eof",
            "settled",
        )
    )
