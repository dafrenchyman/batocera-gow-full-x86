"""Preserved exact GHCR transfer contracts."""

import gzip
import json

import pytest

from batocera_gow.host.publication.ghcr.checkpoint import checkpoint_start
from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.protocol import (
    ResumeError,
    TerminalSpool,
    UploadPolicy,
)
from batocera_gow.host.publication.ghcr.responses import WireError
from batocera_gow.host.publication.ghcr.resume import ResumeAttempt
from batocera_gow.host.remote_payload.json_data import record

from .fixtures import Case, fresh
from .registry_fixture import Interrupted
from .values import BEARER, LOCATION, REFERENCE, REPOSITORY, digest


@pytest.mark.parametrize(
    "location",
    [
        LOCATION,
        f"https://ghcr.io{REPOSITORY}/blobs/upload/session-7",
        f"https://ghcr.io{REPOSITORY}/blobs/upload/session-7?opaque=a%2Bb",
    ],
)
@pytest.mark.parametrize("ranged_commit", [False, True])
def test_cross_window_continues_exact_session_and_reads_lost_commits(
    case: Case, *, ranged_commit: bool, location: str
) -> None:
    """No body is resent when the whole-blob or manifest response disappears."""
    case.registry.cross_window = True
    case.registry.location = location
    case.clock.current = 351
    case.registry.lose_commits = True
    result = case.start(ranged_commit=ranged_commit).publish(fresh=fresh)
    calls = case.registry.calls
    patches = [item for item in calls if item.method == "PATCH"]
    assert [item.at for item in patches[:2]] == [351, 400]
    assert case.clock.waits == [30]
    assert {item.target for item in patches} == {location}
    assert sum(item.method == "POST" for item in calls) == 1
    puts = [item for item in calls if item.method == "PUT"]
    assert len(puts) == 2
    assert (len(puts[0].body) > 0) is ranged_commit
    assert (
        b"".join(item.body for item in patches) + puts[0].body == case.prepared.config
    )
    assert result.digest == digest(puts[1].body)
    assert calls[-2].target.endswith("/manifests/exact-fixture")
    assert calls[-1].target.endswith("/manifests/" + result.digest)
    state = case.registry.checkpoint()
    assert state["verified_commits"] == [case.prepared.config_blob.digest]
    assert state["spent"] == len(case.prepared.config) + len(case.prepared.manifest)
    assert state["spent"] == state["budget"]
    assert location not in json.dumps(state)


def test_exact_missing_projection_refuses_new_missing_blob_without_writing(
    case: Case,
) -> None:
    """The path used for timing must match what GHCR actually needs now."""
    case.registry.committed.clear()
    with pytest.raises(ResumeError, match="missing descriptors differ"):
        case.start(
            expected_missing=frozenset({case.prepared.config_blob.digest}),
        ).publish(fresh=fresh)
    assert all(call.method in {"GET", "HEAD"} for call in case.registry.calls)
    assert case.registry.checkpoint()["spent"] == 0
    assert case.registry.checkpoint()["spool"] is None


def test_exact_missing_projection_uploads_separate_sessions_and_binds_in_order(
    case: Case,
) -> None:
    """Two missing descriptors use distinct sessions and one exact manifest."""
    case.registry.committed.clear()
    attempt = case.start(
        expected_missing=frozenset(blob.digest for blob in case.prepared.descriptors),
    )
    layer_bytes = gzip.compress(case.prepared.layers[0].path.read_bytes(), mtime=0)
    spool = case.registry.directory / "layer.gzip"
    spool.write_bytes(layer_bytes)
    spool.chmod(0o600)
    case.registry.next_uploads = [layer_bytes, case.prepared.config]
    binding = attempt.publish(fresh=fresh)
    assert binding.digest == case.prepared.digest
    assert not binding.reused
    calls = case.registry.calls
    assert sum(call.method == "POST" for call in calls) == 2
    patch_locations = list(
        dict.fromkeys(call.target for call in calls if call.method == "PATCH")
    )
    assert len(patch_locations) == 2
    assert [
        b"".join(
            call.body
            for call in calls
            if call.method == "PATCH" and call.target == location
        )
        for location in patch_locations
    ] == [layer_bytes, case.prepared.config]
    assert [
        call.timeout
        for call in calls
        if "digest=" in call.target and call.method == "PUT"
    ] == [240, 240]
    assert case.registry.manifest == case.prepared.manifest
    assert case.registry.checkpoint()["spent"] == len(layer_bytes) + len(
        case.prepared.config
    ) + len(case.prepared.manifest)
    assert not spool.exists()


@pytest.mark.parametrize("failure", ["timeout", "416", "contradictory"])
@pytest.mark.parametrize("status", ["partial", "redirect"])
def test_unknown_range_stops_without_replay(
    case: Case, failure: str, status: str
) -> None:
    """Neither contradictory status nor a redirect authorizes another write."""
    case.registry.first_patch = failure
    case.registry.status = status
    with pytest.raises(
        (ResumeError, WireError), match=r"first range|HTTP 416|cumulative acknowledged"
    ):
        case.start().publish(fresh=fresh)
    assert [
        item.method
        for item in case.registry.calls
        if item.method in {"POST", "PATCH", "PUT", "DELETE"}
    ] == ["POST", "PATCH", "DELETE"]
    state = case.registry.checkpoint()
    assert state["remote_cleanup"] == "unknown"
    assert state["spent"] == 11
    assert record(state["active"])["offset"] == 0
    assert record(state["failure"])["client_cleanup_complete"] is True
    with pytest.raises(ResumeError, match="one authorized attempt stopped"):
        case.start()


@pytest.mark.parametrize("fault", ["unsettled", "foreign"])
def test_unproved_local_settlement_or_other_session_refuses(
    case: Case, fault: str
) -> None:
    """No request transfers credentials to a returned other origin."""
    case.registry.first_patch = fault
    case.registry.status = "redirect"
    with pytest.raises((ResumeError, WireError), match=r"settlement|different origin"):
        case.start().publish(fresh=fresh)
    calls = case.registry.calls
    assert sum(item.method == "PATCH" for item in calls) == 1
    assert not any("other.invalid" in item.target for item in calls)
    if fault == "unsettled":
        assert calls[-1].method == "PATCH"
        assert (
            record(case.registry.checkpoint()["failure"])["client_cleanup_complete"]
            is False
        )


def test_pending_after_interruption_requires_exact_independent_status(
    case: Case,
) -> None:
    """A new client queries the existing session, then continues at the next byte."""
    case.registry.first_patch = "crash"
    with pytest.raises(Interrupted):
        case.start().publish(fresh=fresh)
    assert checkpoint_start(case.registry.directory, "test-boot") == 100
    with pytest.raises(ResumeError, match="clock cannot be verified"):
        checkpoint_start(case.registry.directory, "different-boot")
    case.clock.current = 404
    assert case.start().publish(fresh=fresh).digest == case.prepared.digest
    session_calls = [item for item in case.registry.calls if item.target == LOCATION]
    assert [item.method for item in session_calls[:3]] == ["PATCH", "GET", "PATCH"]
    assert session_calls[2].body == case.prepared.config[11:22]
    assert sum(item.method == "POST" for item in case.registry.calls) == 1


@pytest.mark.parametrize("fault", ["none", "corrupt", "late-commit"])
def test_new_attempt_borrows_terminal_spool_without_replacing_it(
    case: Case, fault: str
) -> None:
    """The new session starts at zero only if the old commit is still absent."""
    retained = case.registry.directory.with_name("terminal")
    retained.mkdir(mode=0o700)
    layer = case.prepared.layers[0]
    encoded = gzip.compress(layer.path.read_bytes(), mtime=0)
    spool = retained / "layer.gzip"
    spool.write_bytes(encoded if fault != "corrupt" else bytes(len(encoded)))
    spool.chmod(0o600)
    before = spool.read_bytes()
    case.registry.committed = {
        case.prepared.config_blob.digest: case.prepared.config_blob.size
    }
    case.registry.upload = encoded
    attempt = ResumeAttempt(
        directory=case.registry.directory,
        reference=REFERENCE,
        prepared=case.prepared,
        clock=RunClock(started=100, now=case.clock.read, sleep=case.clock.wait),
        boot="test-boot",
        policy=UploadPolicy(
            range_bytes=11,
            ranged_commit=False,
            status_read=False,
            cancel=False,
            upload_only=layer.blob.digest,
            require_absent=True,
        ),
        encoder=None,
        wire=case.registry,
        authorize=lambda _operation, _timeout: BEARER,
        prior_spool=TerminalSpool(retained, digest(b"first checkpoint")),
    )
    if fault == "late-commit":

        def finalized_during_staging() -> None:
            case.registry.committed[layer.blob.digest] = layer.blob.size

        with pytest.raises(ResumeError, match="no longer absent"):
            attempt.publish(fresh=finalized_during_staging)
        assert all(item.method in {"GET", "HEAD"} for item in case.registry.calls)
    elif fault == "corrupt":
        with pytest.raises(ValueError, match="not a valid gzip"):
            attempt.publish(fresh=fresh)
        assert all(item.method in {"GET", "HEAD"} for item in case.registry.calls)
    else:
        assert attempt.publish(fresh=fresh).digest == case.prepared.digest
        assert sum(item.method == "POST" for item in case.registry.calls) == 1
        patches = [item.body for item in case.registry.calls if item.method == "PATCH"]
        assert b"".join(patches) == encoded
        commits = [item for item in case.registry.calls if "digest=" in item.target]
        assert [(item.method, item.timeout, item.body) for item in commits] == [
            ("PUT", 240, b""),
        ]
    assert spool.read_bytes() == before
    assert not (attempt.directory / "layer.gzip").exists()
