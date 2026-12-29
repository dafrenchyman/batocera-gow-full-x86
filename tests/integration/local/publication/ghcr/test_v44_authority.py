"""Preserved exact GHCR v44_authority contracts."""

import gzip
import json
import stat
import sys
import time
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from pathlib import Path
from types import SimpleNamespace

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.authentication import GitHubLogin
from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.inputs import ExactBase
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import Response, WireError
from batocera_gow.host.publication.ghcr.resume import ResumeAttempt
from batocera_gow.host.publication.stock import attempt as stock_attempt
from batocera_gow.host.publication.stock import grant as stock_grant
from batocera_gow.host.publication.stock import records as stock_records
from batocera_gow.host.publication.stock.attempt import resumable_attempt
from batocera_gow.host.remote_payload.json_data import Json

from .fixtures import Case
from .values import BEARER, REFERENCE


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({}, None),
        ({"schema": 4}, "Missing fresh exclusive authority"),
        ({"schema": 5}, "Missing fresh exclusive authority"),
        ({"cancel": True}, "cannot query or cancel"),
        ({"status_read": True}, "cannot query or cancel"),
        ({"missing_digests": ["different-digest"]}, "pinned missing descriptors"),
        ({"timing": 6901}, "Guarded upload evidence"),
        ({"timing": 2400}, "Guarded upload evidence"),
        ({"blob_timing": "over"}, "Per-blob timing evidence"),
        ({"blob_timing": "absent"}, "Per-blob timing evidence"),
    ],
)
def test_v44_grant_has_isolated_single_use_state_and_conservative_bearer(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
    overrides: dict[str, Json],
    error: str | None,
) -> None:
    """An exact v44 grant cannot borrow a 43.1 scope or assert a longer TTL."""
    layer = case.prepared.layers[0]
    exact = ExactBase(
        reference=REFERENCE,
        image=case.prepared.config_blob.digest,
        layers=(layer.blob,),
        tar_names=(layer.path.name,),
        manifest_digest=case.prepared.digest,
    )
    monkeypatch.setattr(stock_attempt, "STOCK_44", exact)
    monkeypatch.setattr(stock_grant, "STOCK_44", exact)
    monkeypatch.setattr(stock_records, "STOCK_44", exact)
    root = case.registry.directory.parents[2]
    generation = case.registry.directory.parent
    older = generation / ".resumable-43"
    older.mkdir(mode=0o700)
    old_checkpoint = older / "checkpoint.json"
    old_checkpoint.write_bytes(b"43.1 terminal evidence")
    now = int(time.time())
    grant = root / "v44-grant.json"
    grant.write_text(
        json.dumps(
            {
                "schema": 6,
                "reference": exact.reference,
                "image_id": exact.image,
                "exclusive": True,
                "docker_push_idle": True,
                "daemon_checked_at": now,
                "approved_until": now + 7500,
                "authority": "fixture approval",
                "status_read": False,
                "cancel": False,
                "missing_digests": [exact.image, layer.blob.digest],
                **overrides,
                "proof": {
                    "lifetime": "fixture",
                    "range": "fixture",
                    "commit": "fixture",
                    "timing": "fixture",
                    "bearer": "fixture",
                    "lifetime_seconds": 7200,
                    "bearer_seconds": 7200,
                    "timing_estimate_seconds": overrides.get("timing", 3600),
                    "blob_timing_seconds": {}
                    if overrides.get("blob_timing") == "absent"
                    else {
                        exact.image: 1000,
                        layer.blob.digest: 2701
                        if overrides.get("blob_timing") == "over"
                        else 1500,
                    },
                    "range_bytes": 4194304,
                    "commit_form": "empty",
                },
            }
        ),
        encoding="utf-8",
    )
    grant.chmod(0o600)

    def no_auth(_clock: RunClock) -> GitHubLogin:
        pytest.fail("Local grant admission cannot contact GHCR")

    def select(
        *, v44: bool = True
    ) -> AbstractContextManager[tuple[ResumeAttempt, Callable[[], GitHubLogin]]]:
        return resumable_attempt(
            paths=ProjectPaths(root),
            generation=generation,
            prepared=case.prepared,
            grant_path=grant,
            encoder=None,
            login=no_auth,
            v44=v44,
        )

    directory = generation / ".resumable-44"
    if error is not None:
        with pytest.raises(ResumeError, match=error), select():
            pytest.fail("Insufficient admission opened an attempt")
        assert not directory.exists()
    else:
        with (
            pytest.raises(ResumeError, match="Missing fresh exclusive authority"),
            select(v44=False),
        ):
            pytest.fail("The 44/v3 grant cannot select the 43.1 route")
        with select() as (attempt, _login):
            assert attempt.directory == directory
            assert not attempt.effects_possible
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        with (
            pytest.raises(ResumeError, match="does not authorize relaunching"),
            select(),
        ):
            pytest.fail("The v44 grant is spent even without registry effects")
    assert old_checkpoint.read_bytes() == b"43.1 terminal evidence"


@pytest.mark.parametrize(
    "fault",
    ["none", "explicit-expiry", "attempt-deadline", "commit-auth", "commit-unknown"],
)
def test_v44_checks_each_blob_without_assuming_whole_image_bearer_lifetime(
    case: Case, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """An unknown TTL permits fresh checks, not replay or a presumed renewal."""
    root = case.registry.directory.parents[2]
    generation = case.registry.directory.parent
    directory = generation / ".resumable-44"
    layer = case.prepared.layers[0]
    exact = ExactBase(
        reference=REFERENCE,
        image=case.prepared.config_blob.digest,
        layers=(layer.blob,),
        tar_names=(layer.path.name,),
        manifest_digest=case.prepared.digest,
    )
    case.registry.directory = directory
    case.registry.committed.clear()
    case.registry.next_uploads = [
        case.prepared.config,
        gzip.compress(layer.path.read_bytes(), mtime=0),
    ]
    case.registry.commit_missing = fault == "commit-unknown"
    monkeypatch.setattr(stock_attempt, "STOCK_44", exact)
    monkeypatch.setattr(stock_grant, "STOCK_44", exact)
    monkeypatch.setattr(stock_records, "STOCK_44", exact)
    monkeypatch.setattr(stock_attempt, "boot_time", case.clock.read)
    monkeypatch.setattr(
        stock_attempt, "time", SimpleNamespace(time=time.time, sleep=case.clock.wait)
    )
    now = int(time.time())
    grant = root / "v44-grant.json"
    grant.write_text(
        json.dumps(
            {
                "schema": 6,
                "reference": exact.reference,
                "image_id": exact.image,
                "exclusive": True,
                "docker_push_idle": True,
                "daemon_checked_at": now,
                "approved_until": now + 7500,
                "authority": "fixture approval",
                "status_read": False,
                "cancel": False,
                "missing_digests": [exact.image, layer.blob.digest],
                "proof": {
                    "lifetime": "fixture",
                    "range": "fixture",
                    "commit": "fixture",
                    "timing": "fixture",
                    "bearer": "fixture",
                    "lifetime_seconds": 2700,
                    "bearer_seconds": 2700,
                    "timing_estimate_seconds": 4200,
                    "blob_timing_seconds": {exact.image: 1000, layer.blob.digest: 1500},
                    "range_bytes": 4194304,
                    "commit_form": "empty",
                },
            }
        ),
        encoding="utf-8",
    )
    grant.chmod(0o600)
    encoder = root / "fixture-encoder"
    encoder.write_text(
        f"#!{sys.executable}\n"
        + Path(__file__).with_name("encoder_fixture.py").read_text(encoding="ascii"),
        encoding="ascii",
    )
    encoder.chmod(0o700)
    exchanges = 0

    class V44Registry:
        def request(
            self,
            method: str,
            target: str,
            *,
            headers: Mapping[str, str],
            body: bytes,
            timeout: float,
        ) -> Response:
            nonlocal exchanges
            if target.startswith("/token?"):
                exchanges += 1
                assert method == "GET"
                assert not body
                assert headers["Authorization"] == "Basic fixture"
                result: dict[str, Json] = {"token": BEARER}
                if fault == "explicit-expiry":
                    result["expires_in"] = 3100
                return Response(200, {}, json.dumps(result).encode())
            if method == "POST":
                prior = case.registry.checkpoint()["verified_commits"]
                is_config = case.registry.next_uploads[0] == case.prepared.config
                expected = [] if is_config else [exact.image]
                assert prior == expected
            response = case.registry.request(
                method, target, headers=headers, body=body, timeout=timeout
            )
            if method == "PUT" and "digest=" in target and fault == "commit-auth":
                return Response(401, {})
            return response

    monkeypatch.setattr(stock_attempt, "CurlWire", lambda **_kwargs: V44Registry())

    def elapsed_at_next_blob() -> None:
        if case.registry.checkpoint()["verified_commits"] == [exact.image]:
            case.clock.current = 6250 if fault == "attempt-deadline" else 2820

    with resumable_attempt(
        paths=ProjectPaths(root),
        generation=generation,
        prepared=case.prepared,
        grant_path=grant,
        encoder=encoder,
        login=lambda _clock: GitHubLogin("fixture"),
        v44=True,
    ) as (attempt, _login):
        if fault == "none":
            binding = attempt.publish(fresh=elapsed_at_next_blob)
            assert binding.digest == case.prepared.digest
        else:
            error = {
                "explicit-expiry": "bearer cannot cover the next bounded request",
                "attempt-deadline": "does not fit the original attempt deadline",
                "commit-auth": "authorization refused",
                "commit-unknown": "whole-blob response was lost",
            }[fault]
            kind = WireError if fault == "commit-unknown" else ResumeError
            with pytest.raises(kind, match=error):
                attempt.publish(fresh=elapsed_at_next_blob)
    assert exchanges == 1
    writes = [r for r in case.registry.calls if r.method not in {"HEAD", "GET"}]
    assert [r.method for r in writes] == (
        ["POST", "PATCH", "PUT", "POST", "PATCH", "PUT", "PUT"]
        if fault == "none"
        else ["POST", "PATCH", "PUT"]
    )
    checkpoint = case.registry.checkpoint()
    expected_commits = {
        "none": [exact.image, layer.blob.digest],
        "explicit-expiry": [exact.image],
        "attempt-deadline": [exact.image],
        "commit-auth": [],
        "commit-unknown": [],
    }[fault]
    assert checkpoint["verified_commits"] == expected_commits
    assert checkpoint["finish"] == 7300
