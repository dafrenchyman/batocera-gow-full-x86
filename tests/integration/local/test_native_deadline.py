"""Keep observed helper interruption facts through the private recovery reducer."""

import json
import sys
from pathlib import Path

import pytest

from batocera_gow.host.integration_results import failure_record
from batocera_gow.host.native_integration import DeliveredTransport
from batocera_gow.host.native_remote import record, sequence
from batocera_gow.host.native_request import RequestError


class DeadlineTransport(DeliveredTransport):
    """Use real helper pipes and timers without a target transport or effects."""

    def __init__(self, depth: int) -> None:
        """Select only bounded fixture stack depth, not a helper timing change."""
        super().__init__()
        self.depth = depth

    def observation_command(self) -> list[str]:
        """Invoke the maintained bounded helper fixture."""
        fixture = (
            Path(__file__).parent / "native_executable_fixtures/native_deadline.py"
        )
        return [sys.executable, str(fixture), str(self.depth)]


@pytest.mark.parametrize(("depth", "truncated"), [(0, False), (12, True)])
def test_observed_deadline_stack_survives_request_and_reconciliation_reduction(
    depth: int, *, truncated: bool
) -> None:
    """A settled timer refusal retains actual frames, never locals or public paths."""
    transport = DeadlineTransport(depth)
    with pytest.raises(RequestError, match="native/deadline") as caught:
        transport.request({"action": "retention_inspect", "timeout": 0.03}, timeout=3)
    reduced = failure_record("reconcile-resources", caught.value)
    details = record(reduced["details"])
    original = record(details["original_failure"])
    assert original["class"] == "NativeError"
    assert original["message"] == "Native operation deadline expired"
    assert original["operation"] == "retention_inspect"
    assert "operations" not in original
    deadline = record(record(original["operands"])["deadline"])
    frames = [record(frame) for frame in sequence(deadline["interrupted_stack"])]
    assert frames[0]["function"] == "wait_for_deadline"
    assert frames[0]["file"] == "native_deadline.py"
    line = frames[0]["line"]
    assert type(line) is int
    assert line > 0
    if not truncated:
        assert any(frame["function"] == "dispatch" for frame in frames)
    assert 1 <= len(frames) <= 8
    assert deadline["stack_truncated"] is truncated
    assert reduced["details_truncated"] is False
    assert all(set(frame) == {"file", "function", "line"} for frame in frames)
    assert "private-local-value" not in json.dumps(reduced)
    assert "native_deadline.py" not in str(caught.value)
    assert "wait_for_deadline" not in str(caught.value)
    assert transport.last_exchange is not None
    facts = transport.last_exchange.facts
    assert facts["payload_received"] is True
    assert facts["returncode"] == 1
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    assert record(details["transport"])["control_lost"] is False
    assert transport.last_exchange.stderr == b""
