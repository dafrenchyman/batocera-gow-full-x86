"""Preserved exact GHCR deadlines contracts."""

import pytest

from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import WireError
from batocera_gow.host.remote_payload.json_data import record

from .fixtures import Case, fresh
from .registry_fixture import SimClock
from .values import BEARER, LOCATION


@pytest.mark.parametrize(
    ("last_ack_at", "commit_at"),
    [(154, 154), (156, 400), (7056, None)],
)
def test_empty_commit_needs_one_full_slot_on_the_original_clock(
    case: Case, last_ack_at: float, commit_at: float | None
) -> None:
    """A late empty commit waits for the next window or refuses at the hard cap."""
    case.clock.current = 7000 if commit_at is None else 100
    case.registry.last_patch_time = last_ack_at
    case.registry.commit_wait = 40
    attempt = case.start()
    if commit_at is None:
        with pytest.raises(WireError, match="No full GHCR work request"):
            attempt.publish(fresh=fresh)
        active = record(case.registry.checkpoint()["active"])
        assert active["phase"] == "open"
        assert active["offset"] == len(case.prepared.config)
        assert all(call.method != "PUT" for call in case.registry.calls)
    else:
        assert attempt.publish(fresh=fresh).digest == case.prepared.digest
        commit = next(call for call in case.registry.calls if call.method == "PUT")
        assert commit.at == commit_at
        assert commit.timeout == 240
        assert commit.body == b""
    assert all(
        call.timeout == 30 for call in case.registry.calls if call.method == "PATCH"
    )
    assert case.registry.checkpoint()["finish"] == 7300


def test_unverified_empty_commit_leaves_only_exact_digest_readback(case: Case) -> None:
    """An empty commit with no exact HEAD proof remains pending without replay."""
    case.registry.commit_missing = True
    with pytest.raises(WireError, match="lost before verification"):
        case.start().publish(fresh=fresh)
    calls = case.registry.calls
    assert calls[-2].method == "PUT"
    assert calls[-2].timeout == 240
    assert calls[-1].method == "HEAD"
    assert calls[-1].timeout == 30
    assert calls[-1].target.endswith("/blobs/" + case.prepared.config_blob.digest)
    state = case.registry.checkpoint()
    assert record(state["active"])["phase"] == "commit-pending"
    assert state["verified_commits"] == []
    assert state["manifest_pending"] is False
    count = len(calls)
    with pytest.raises(ResumeError, match="authorized attempt stopped"):
        case.start()
    assert len(calls) == count


def test_empty_commit_refuses_bearer_that_cannot_cover_next_window(case: Case) -> None:
    """A bearer valid at the last range acknowledgment can expire during the wait."""
    case.registry.last_patch_time = 156

    def authorize(_operation: str, timeout: float) -> str:
        if case.clock.current + timeout > 639:
            message = "The fixture bearer cannot cover this request"
            raise ResumeError(message)
        return BEARER

    with pytest.raises(ResumeError, match="bearer cannot cover"):
        case.start(authorize=authorize).publish(fresh=fresh)
    assert case.clock.waits == [244]
    assert record(case.registry.checkpoint()["active"])["phase"] == "open"
    assert all(call.method != "PUT" for call in case.registry.calls)


def test_empty_commit_is_not_sent_if_pending_checkpoint_uses_slot(case: Case) -> None:
    """Stop rather than shift or shorten a commit already checkpointed in a window."""
    case.registry.last_patch_time = 154

    def authorize(operation: str, _timeout: float) -> str:
        if operation == "blob-commit":
            active = record(case.registry.checkpoint()["active"])
            if active["phase"] == "commit-pending":
                case.clock.current += 2
        return BEARER

    with pytest.raises(ResumeError, match="No full GHCR commit request fits"):
        case.start(authorize=authorize).publish(fresh=fresh)
    assert case.registry.checkpoint()["spent"] == len(case.prepared.config)
    assert record(case.registry.checkpoint()["active"])["phase"] == "commit-pending"
    assert all(call.method not in {"PUT", "DELETE"} for call in case.registry.calls)


def test_last_window_does_not_charge_after_range_auth_consumes_slot(case: Case) -> None:
    """A clean boundary stays clean if authorization uses the last range slot."""
    case.clock.current = 7260

    def authorize(operation: str, _timeout: float) -> str:
        if operation == "range-patch":
            case.clock.current += 7
        return BEARER

    with pytest.raises(WireError, match="No full GHCR work request"):
        case.start(authorize=authorize).publish(fresh=fresh)
    state = case.registry.checkpoint()
    assert state["spent"] == 0
    assert record(state["active"])["phase"] == "open"
    assert not any(item.method == "PATCH" for item in case.registry.calls)


def test_no_range_starts_if_pending_checkpoint_consumes_slot(case: Case) -> None:
    """Do not send or reconcile a range when the durable pending step runs too long."""
    case.clock.current = 7259

    def authorize(operation: str, _timeout: float) -> str:
        if operation == "range-patch":
            active = record(case.registry.checkpoint()["active"])
            if active["phase"] == "patch-pending":
                case.clock.current += 7
        return BEARER

    with pytest.raises(ResumeError, match="No full GHCR range request fits"):
        case.start(authorize=authorize).publish(fresh=fresh)
    state = case.registry.checkpoint()
    assert state["spent"] == 11
    assert record(state["active"])["phase"] == "patch-pending"
    assert not any(item.method == "PATCH" for item in case.registry.calls)
    assert not any(
        item.method == "GET" and item.target == LOCATION for item in case.registry.calls
    )


def test_authentication_consumes_time_on_the_original_window_clock(case: Case) -> None:
    """Authentication can cost the rest of a window before the first request."""
    case.clock.current = 364
    first = True

    def authorize(_operation: str, _timeout: float) -> str:
        nonlocal first
        if first:
            case.clock.current += 10
            first = False
        return BEARER

    assert (
        case.start(authorize=authorize).publish(fresh=fresh).digest
        == case.prepared.digest
    )
    assert case.registry.calls[0].at == 400
    assert case.clock.waits == [26]
    assert case.registry.checkpoint()["started"] == 100


def test_fixed_clock_has_only_24_work_windows_and_no_new_budget() -> None:
    """Remaining work and settlement are bounded even at the final window edge."""
    source = SimClock()
    clock = RunClock(started=100, now=source.read, sleep=source.wait)
    for window in range(24):
        assert source.current == 100 + 300 * window
        assert clock.request_timeout() == 30
        source.current += 295
        assert clock.request_timeout(settle=True) == 5
        if window < 23:
            assert clock.request_timeout() == 30
    assert source.waits == [5] * 23
    with pytest.raises(WireError, match="No full GHCR work request"):
        clock.request_timeout()
    source.current = 7300
    with pytest.raises(WireError, match="deadline expired"):
        clock.check_settled()
    with pytest.raises(WireError, match="clock is unverifiable"):
        RunClock(started=7301, now=source.read, sleep=source.wait).now()
