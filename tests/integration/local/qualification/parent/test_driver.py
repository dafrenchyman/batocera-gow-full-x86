"""Observe exact parent driver identity and cleanup before publication."""

import base64
import json
import shutil
import stat
from pathlib import Path

import pytest

from batocera_gow.common.records import record
from batocera_gow.host.qualification.parent import run as remote
from batocera_gow.host.qualification.parent.process import ParentOperationError

from .remote_fixtures import configure_driver, operations


def test_parent_driver_retains_inner_settlement_and_exact_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real run adapter publishes driver facts, not outer transport success."""
    result = remote.run(configure_driver(tmp_path, monkeypatch, "normal"))
    bundle = record(result["files"])
    settlement = record(
        json.loads(base64.b64decode(str(bundle["parent-driver-settlement.json"])))
    )
    assert settlement["source_role"] == "owned-parent-driver"
    assert settlement["clock_domain"] == "remote-host-monotonic"
    assert settlement["payload_received"] is True
    assert settlement["exit_observed"] is True
    assert settlement["returncode"] == 0
    assert settlement["stdout_eof"] is True
    assert settlement["stderr_eof"] is True
    assert settlement["settled"] is True
    assert result["cleanup_complete"] is True
    assert result["retained_remote_root"] is None
    assert not (tmp_path / "driver.json").exists()
    assert ["stop", "--time", "2", "c" * 64] in operations(tmp_path)
    assert (
        base64.b64decode(str(bundle["pytest.stderr"])) == b"private-unmatched\x00\xff\n"
    )


@pytest.mark.parametrize("mode", ["collision", "overflow"])
def test_parent_driver_cleanup_precedes_failed_output_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Publication refusal and flooded driver output cannot bypass owned stop."""
    with pytest.raises(ParentOperationError) as caught:
        remote.run(configure_driver(tmp_path, monkeypatch, mode))
    facts = caught.value.facts
    root = Path(str(facts["retained_remote_root"]))
    try:
        assert facts["cleanup_complete"] is True
        assert not (tmp_path / "driver.json").exists()
        assert ["stop", "--time", "2", "c" * 64] in operations(tmp_path)
        settlement = json.loads(
            (root / "evidence/parent-driver-settlement.json").read_bytes()
        )
        assert settlement["settled"] is True
        assert (
            stat.S_IMODE(
                (root / "evidence/parent-driver-settlement.json").stat().st_mode
            )
            == 0o600
        )
        assert stat.S_IMODE(root.stat().st_mode) == 0o700
        assert (
            base64.b64decode(str(record(facts["files"])["pytest.stderr"]))
            == b"private-unmatched\x00\xff\n"
        )
        if mode == "collision":
            assert isinstance(caught.value.__cause__, FileExistsError)
            assert (
                root / "evidence/pytest.stdout"
            ).read_bytes() == b"existing-private-proof"
        else:
            assert settlement["stdout_truncated"] is True
            assert settlement["stdout_bytes"] > 65536
    finally:
        shutil.rmtree(root)


@pytest.mark.parametrize(
    "mode", ["wrong-image", "wrong-label", "wrong-name", "replaced"]
)
def test_parent_driver_cleanup_refuses_changed_container_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Neither a shared name nor an old inspection authorizes stopping another actor."""
    with pytest.raises(ParentOperationError) as caught:
        remote.run(configure_driver(tmp_path, monkeypatch, mode))
    root = Path(str(caught.value.facts["retained_remote_root"]))
    try:
        assert caught.value.facts["cleanup_complete"] is False
        assert (tmp_path / "driver.json").exists()
        assert all(operation[0] != "stop" for operation in operations(tmp_path))
        failure = record(caught.value.facts["original_failure"])
        assert failure["operation"] == "cleanup-parent-driver"
        assert "changed" in str(failure["message"])
    finally:
        shutil.rmtree(root)


def test_parent_candidate_keeps_raw_query_bytes_when_json_interpretation_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A successful child exit does not erase the original unrecognized protocol."""
    request = configure_driver(tmp_path, monkeypatch, "malformed-query")
    with pytest.raises(ParentOperationError) as caught:
        remote.run(request)
    assert isinstance(caught.value.__cause__, json.JSONDecodeError)
    facts = caught.value.facts
    assert facts["operation"] == "docker.image.inspect"
    assert facts["returncode"] == 0
    assert facts["stdout_eof"] is True
    assert facts["stderr_eof"] is True
    assert facts["settled"] is True
    private = record(facts["private_output"])
    assert (
        base64.b64decode(str(private["stdout"])) == b"unclassified-private-candidate\n"
    )
    assert base64.b64decode(str(private["stderr"])) == b"private-query-error\x00\xff\n"
    assert all(operation[0] != "run" for operation in operations(tmp_path))
