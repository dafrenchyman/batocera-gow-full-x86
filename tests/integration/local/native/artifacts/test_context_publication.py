"""Private publication quotas, durable failure context and host attribution."""

import errno
import json
import os
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.quota import ArtifactLimits
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.qualification.execution_context import qualify_host_context


def test_stream_quota_stops_generation_and_preserves_original_private_bytes(
    tmp_path: Path,
) -> None:
    """A streaming writer cannot fill storage before a later reader checks size."""
    limits = ArtifactLimits(artifact=8, case=16, run=32, history=64)
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex, limits=limits) as artifacts:
        original = b"\xff\x00raw\n"
        artifacts.put("original.log", original)
        assert read_private_artifact(artifacts.path / "original.log") == original
        generated = []

        def chunks() -> Iterator[bytes]:
            for index in range(100):
                generated.append(index)
                yield b"1234"

        with pytest.raises(NativeError, match="artifact evidence quota"):
            artifacts.put_stream("too-large.log", chunks())
        assert generated == [0, 1, 2]
        assert not (artifacts.path / "too-large.log").exists()
        assert artifacts.path.stat().st_mode & 0o777 == 0o700
        assert (artifacts.path / "original.log").stat().st_mode & 0o777 == 0o600
        with pytest.raises(FileExistsError):
            artifacts.put("original.log", b"new")
        assert read_private_artifact(artifacts.path / "original.log") == original


def test_nested_publishers_share_case_and_run_limits(tmp_path: Path) -> None:
    """Creating a child directory does not reset aggregate evidence allowance."""
    limits = ArtifactLimits(artifact=8, case=8, run=12, history=64)
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex, limits=limits) as parent:
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id="same-case"
        ) as first:
            first.put("first.log", b"123456")
        with (
            Artifacts(
                parent.path, uuid.uuid4().hex, parent=parent, case_id="same-case"
            ) as second,
            pytest.raises(NativeError, match="case evidence quota"),
        ):
            second.put("second.log", b"789")
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id="another-case"
        ) as third:
            third.put("third.log", b"123456")
            with pytest.raises(NativeError, match="run evidence quota"):
                third.put("fourth.log", b"x")


def test_durable_context_preserves_primary_error_and_has_no_terminal_pass(
    tmp_path: Path,
) -> None:
    """Atomic current progress cannot erase an original failure with cleanup errors."""
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts, {"image": "exact-image", "selectors": ["nes/fceumm"]}
        )
        context.entered(
            "open-role",
            stage="startup",
            case_id="nes/fceumm",
            facts={"roles": {"emulator": {"pid": 11, "start": 22}}},
        )
        try:
            try:
                (tmp_path / "actual-missing-input").read_bytes()
            except OSError:
                message = "Implicit kernel boundary wrapper"
                # Deliberate implicit cause is asserted in the retained chain.
                raise NativeError(message)  # noqa: B904
        except NativeError as implicit:
            try:
                message = "Outer operation wrapper"
                # The explicit cause complements the implicit boundary.
                raise RuntimeError(message) from implicit  # noqa: TRY301
            except RuntimeError as original:
                context.failed("open-role", original)
        try:
            (tmp_path / "actual-missing-parent" / "cleanup").unlink()
        except OSError as secondary:
            context.failed("cleanup", secondary)
        retained = json.loads(
            read_private_artifact(artifacts.path / "run-context.json")
        )
        assert retained["status"] == "running"
        assert retained["original_failure"]["class"] == "RuntimeError"
        causes = retained["original_failure"]["causes"]
        assert [cause["class"] for cause in causes] == [
            "NativeError",
            "FileNotFoundError",
        ]
        assert causes[-1]["errno"] == errno.ENOENT
        assert str(tmp_path / "actual-missing-input") in causes[-1]["message"]
        assert causes[-1]["operands"]["filename"] == str(
            tmp_path / "actual-missing-input"
        )
        assert retained["original_failure"]["operation"] == "open-role"
        assert retained["secondary_failures"][0]["errno"] == errno.ENOENT
        assert retained["operations"][0]["roles"]["emulator"] == {
            "pid": 11,
            "start": 22,
        }
        with pytest.raises(NativeError, match="Only foreground"):
            artifacts.replace("original.log", b"not mutable")


def test_undeleted_partial_bytes_keep_the_run_reservation(tmp_path: Path) -> None:
    """Actual unlink refusal cannot release bytes for another independent case."""
    limits = ArtifactLimits(artifact=8, case=8, run=6, history=64)
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex, limits=limits) as parent:
        with Artifacts(
            parent.path, uuid.uuid4().hex, parent=parent, case_id="first"
        ) as first:

            def source() -> Iterator[bytes]:
                yield b"1234"
                first.path.chmod(0o500)
                message = "Original source failure"
                raise RuntimeError(message)

            try:
                with pytest.raises(
                    RuntimeError, match="Original source failure"
                ) as caught:
                    first.put_stream("partial.log", source())
            finally:
                first.path.chmod(0o700)
            assert any("PermissionError" in note for note in caught.value.__notes__)
            residue = list(first.path.iterdir())
            assert len(residue) == 1
            assert residue[0].read_bytes() == b"1234"
        with (
            Artifacts(
                parent.path, uuid.uuid4().hex, parent=parent, case_id="second"
            ) as second,
            pytest.raises(NativeError, match="run evidence quota"),
        ):
            second.put("another.log", b"567")


def test_actual_child_context_and_creation_policy_are_published(tmp_path: Path) -> None:
    """The actual qualified interpreter imports from the real child working dir."""
    observed = qualify_host_context(cwd=tmp_path, environment=os.environ)
    assert observed["cwd"] == str(tmp_path.resolve())
    assert observed["interpreter"] == str(Path(sys.executable).resolve())
    assert observed["invocation_interpreter"] == str(Path(sys.executable).absolute())
    assert observed["prefix"] == sys.prefix
    assert observed["umask"] == 0o022
    settlement = observed["process_settlement"]
    assert isinstance(settlement, dict)
    assert all(
        settlement[key] is True
        for key in (
            "payload_received",
            "exit_observed",
            "stdout_eof",
            "stderr_eof",
            "settled",
        )
    )
    with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
        context = RunContext(artifacts, {"host_execution_context": observed})
        context.settled("failed", cleanup_complete=True)
        retained = json.loads(
            read_private_artifact(artifacts.path / "run-context.json")
        )
        assert retained["host_execution_context"] == observed
