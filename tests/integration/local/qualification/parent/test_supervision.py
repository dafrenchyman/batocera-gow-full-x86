"""Retain independent process exit, pipe and original error observations."""

import base64
import errno
import os
import sys
from importlib.resources import files
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.native_request import RequestError
from batocera_gow.host.qualification.parent import process as remote
from batocera_gow.host.ssh_config import SSHConfig

from .remote_fixtures import FIXTURE


def test_parent_query_retains_nonzero_exit_operands_and_unmatched_private_bytes() -> (
    None
):
    """An actual failing child is not flattened to a generic Docker boolean."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.command([sys.executable, str(FIXTURE)], ["fail"])
    failure = remote.failure_record(caught.value, operation="query")
    assert failure["operation"] == "docker.fail"
    cause = record(sequence(failure["causes"])[0])
    assert cause["class"] == "CalledProcessError"
    assert record(cause["operands"])["returncode"] == 23
    assert record(cause["operands"])["command"] == [
        sys.executable,
        str(FIXTURE),
        "fail",
    ]
    facts = caught.value.facts
    assert facts["exit_observed"] is True
    assert facts["returncode"] == 23
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    private = record(facts["private_output"])
    assert base64.b64decode(str(private["stderr"])) == b"private-unmatched\x00\xff\n"
    assert base64.b64decode(str(private["stdout"])) == b'{"payload":"received"}\n'
    assert "private-unmatched" not in str(caught.value)


def test_parent_query_preserves_missing_executable_errno_and_original_operand(
    tmp_path: Path,
) -> None:
    """The supervisor's launch refusal retains ENOENT and the attempted executable."""
    executable = tmp_path / "absent-private-executable"
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.command([str(executable)], ["inspect", "private-resource"])
    assert isinstance(caught.value.__cause__, FileNotFoundError)
    assert caught.value.__cause__.errno == errno.ENOENT
    assert record(caught.value.facts["operands"])["argv"] == [
        str(executable),
        "inspect",
        "private-resource",
    ]
    assert caught.value.facts["exit_observed"] is False
    assert caught.value.facts["settled"] is True
    assert str(executable) not in str(caught.value)


@pytest.mark.parametrize("action", ["open-pipes", "closed-pipes"])
def test_parent_payload_and_pipe_closure_do_not_substitute_for_exit(
    action: str,
) -> None:
    """A payload and even both EOFs cannot turn a still-running actor into success."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.supervise(
            argv=[sys.executable, str(FIXTURE), action],
            timeout=0.2,
            operation="parent-driver",
            stdout_limit=65536,
        )
    facts = caught.value.facts
    assert isinstance(caught.value.__cause__, TimeoutError)
    assert facts["timed_out"] is True
    assert facts["payload_received"] is False
    assert facts["exit_observed"] is True
    assert facts["returncode"] != 0
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    assert facts["last_completed"] is None
    assert record(facts["settlement"])["cleanup_complete"] is True
    assert (
        base64.b64decode(str(record(facts["private_output"])["stderr"]))
        == b"private-unmatched\x00\xff\n"
    )


def test_parent_supervision_reaps_an_adopted_session_child(tmp_path: Path) -> None:
    """A setsid orphan holding inherited output descriptors is owned and reaped."""
    receipt = tmp_path / "descendant.pid"
    result = remote.supervise(
        argv=[sys.executable, str(FIXTURE), "adopted-child", str(receipt)],
        timeout=3,
        operation="parent-driver",
        stdout_limit=65536,
    )
    pid = int(receipt.read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert result.facts["returncode"] == 0
    assert result.facts["stdout_eof"] is True
    assert result.facts["stderr_eof"] is True
    assert result.facts["settled"] is True
    assert result.facts["payload_received"] is False


def test_parent_output_overflow_retains_bounded_bytes_and_still_reaps() -> None:
    """An actual pipe flood fails closed without blocking cleanup or losing stderr."""
    with pytest.raises(remote.ParentOperationError) as caught:
        remote.supervise(
            argv=[sys.executable, str(FIXTURE), "overflow"],
            timeout=3,
            operation="parent-driver",
            stdout_limit=65536,
        )
    facts = caught.value.facts
    assert isinstance(caught.value.__cause__, ValueError)
    total = facts["stdout_bytes"]
    assert isinstance(total, int)
    assert total > 65536
    assert facts["stdout_truncated"] is True
    assert facts["settled"] is True
    assert facts["stdout_eof"] is True
    private = record(facts["private_output"])
    output = base64.b64decode(str(private["stdout"]))
    assert len(output) == 65536
    assert output.startswith(b'{"payload":"received"}\n')
    assert output.endswith(b"x" * 32)
    assert base64.b64decode(str(private["stderr"])) == b"private-unmatched\x00\xff\n"


def test_delivered_parent_payload_preserves_typed_private_refusal_through_ssh_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retain original errors through the isolated loader and transport."""
    monkeypatch.setattr(
        SSHConfig, "argv", lambda _self: [sys.executable, str(FIXTURE), "ssh"]
    )
    payload = (
        files("batocera_gow.host.qualification.parent")
        .joinpath("remote.py")
        .read_text(encoding="utf-8")
    )
    transport = SSHTransport(SSHConfig("fixture"), payload)
    with pytest.raises(RequestError) as caught:
        transport.request({"owner": "private-owner-that-must-not-be-public"}, timeout=3)
    original = record(caught.value.facts["original_failure"])
    assert original["class"] == "ValueError"
    assert original["message"] == "Invalid parent-input identity"
    assert original["operation"] == "parent-input-request"
    assert "private-owner" not in str(caught.value)
    assert transport.last_exchange is not None
    facts = transport.last_exchange.facts
    assert facts["payload_received"] is True
    assert facts["returncode"] == 1
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True


def test_parent_error_envelope_keeps_implicit_os_error_and_both_path_operands(
    tmp_path: Path,
) -> None:
    """Keep the first filesystem error through implicit exception context."""
    source = tmp_path / "missing-private-source"
    destination = tmp_path / "private-destination"
    failure: dict[str, object] | None = None
    try:
        try:
            source.rename(destination)
        except OSError:
            message = "Nested parent operation failed"
            # Implicit context is the behavior under test.
            raise RuntimeError(message)  # noqa: B904
    except RuntimeError as error:
        failure = remote.failure_record(error, operation="parent.nested-query")
    assert failure is not None
    assert failure["class"] == "RuntimeError"
    cause = record(sequence(failure["causes"])[0])
    assert cause["class"] == "FileNotFoundError"
    assert cause["errno"] == errno.ENOENT
    assert record(cause["operands"])["filename"] == str(source)
    assert record(cause["operands"])["filename2"] == str(destination)
