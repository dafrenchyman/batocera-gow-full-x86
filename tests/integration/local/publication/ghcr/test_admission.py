"""Preserved exact GHCR admission contracts."""

import gzip
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from batocera_gow.common.storage import storage_observation
from batocera_gow.host.publication.ghcr import spool as ghcr_spool
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.spool import prepare_layer

from .fixtures import Case, fresh
from .registry_fixture import Interrupted

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize("fault", ["head", "collision", "missing-layer", "freshness"])
def test_failed_admission_sends_no_body_or_session(case: Case, fault: str) -> None:
    """An immutable collision, stale source, or unverified descriptor won't upload."""
    check: Callable[[], None] = fresh
    if fault == "head":
        case.registry.head_mismatch = True
    if fault == "collision":
        case.registry.manifest = b'{"schemaVersion":2,"other":true}'
    if fault == "missing-layer":
        case.registry.committed.clear()
    if fault == "freshness":

        def refuse() -> None:
            message = "Retained source changed"
            raise ResumeError(message)

        check = refuse
    with pytest.raises(
        (ValueError, ResumeError),
        match=r"digest or length|different manifest|Missing exact layer spool|source",
    ):
        case.start().publish(fresh=check)
    assert all(
        item.method in {"HEAD", "GET"} and not item.body for item in case.registry.calls
    )


def test_guarded_attempt_cannot_upload_a_previously_committed_blob(case: Case) -> None:
    """A missing config refuses even if the authorized layer could be staged."""
    with pytest.raises(ResumeError, match="Previously committed stock descriptor"):
        case.start(upload_only=case.prepared.layers[0].blob.digest).publish(fresh=fresh)
    assert {item.method for item in case.registry.calls} == {"HEAD", "GET"}


def test_capacity_refusal_precedes_staging_or_transport(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unavailable consuming filesystem budget is not a remote-stage failure."""

    def full(path: Path) -> dict[str, object]:
        return {**storage_observation(path), "available_bytes": 0}

    monkeypatch.setattr(ghcr_spool, "storage_observation", full)
    with pytest.raises(ValueError, match="Insufficient consuming filesystem"):
        case.start()
    assert not case.registry.calls
    assert list(case.registry.directory.iterdir()) == []


def test_pending_body_charge_cannot_be_reset_on_continuation(case: Case) -> None:
    """An in-flight range cannot disappear from the accounted request bytes."""
    case.registry.first_patch = "crash"
    with pytest.raises(Interrupted):
        case.start().publish(fresh=fresh)
    calls = list(case.registry.calls)
    state = case.registry.checkpoint()
    state["spent"] = 0
    path = case.registry.directory / "checkpoint.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(
        ResumeError, match="does not account for all attempted request bytes"
    ):
        case.start()
    assert case.registry.calls == calls


def test_wrong_spool_does_not_supply_pinned_bytes(case: Case) -> None:
    """Same-size corruption is refused by verifying the exact spool."""
    layer = case.prepared.layers[0]
    spool = case.registry.directory / "layer.gzip"
    correct = gzip.compress(layer.path.read_bytes(), mtime=0)
    spool.write_bytes(correct)
    spool.chmod(0o600)
    with prepare_layer(
        directory=spool.parent, layer=layer, encoder=None, check=fresh
    ) as stream:
        assert stream.read() == correct
    spool.write_bytes(correct[:-1] + bytes([correct[-1] ^ 1]))
    with pytest.raises(ValueError, match=r"valid gzip stream|exact descriptor"):
        prepare_layer(directory=spool.parent, layer=layer, encoder=None, check=fresh)


def test_existing_binding_does_not_write_and_digest_readback_is_required(
    case: Case,
) -> None:
    """A matching tag alone never supplies the exact manifest acceptance."""
    case.registry.manifest = case.prepared.manifest
    case.registry.committed[case.prepared.config_blob.digest] = len(
        case.prepared.config
    )
    case.registry.manifest_readback = False
    with pytest.raises(ResumeError, match="digest readback is absent"):
        case.start().publish(fresh=fresh)
    assert all(item.method in {"HEAD", "GET"} for item in case.registry.calls)


def test_checkpoint_cannot_inherit_the_larger_deadline(case: Case) -> None:
    """The cap revision cannot extend an earlier attempt's original clock."""
    case.start()
    state = case.registry.checkpoint()
    state["finish"] = 2800
    checkpoint = case.registry.directory / "checkpoint.json"
    original = json.dumps(state)
    checkpoint.write_text(original, encoding="utf-8")
    case.clock.current = 2801
    with pytest.raises(ResumeError, match="checkpoint belongs to a different attempt"):
        case.start()
    assert checkpoint.read_text(encoding="utf-8") == original
    assert not case.registry.calls
