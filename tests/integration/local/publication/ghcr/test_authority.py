"""Preserved exact GHCR authority contracts."""

import gzip
import json
import time
from typing import TYPE_CHECKING

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.authentication import GitHubLogin
from batocera_gow.host.publication.ghcr.clock import RunClock
from batocera_gow.host.publication.ghcr.inputs import STOCK_43
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.stock.attempt import resumable_attempt
from batocera_gow.host.remote_payload.json_data import decode, record

from .fixtures import Case
from .values import LOCATION, digest

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("evidence", "authority", "attempt_scope", "error"),
    [
        ((2700, 2434, 2700), 7500, (2, False), None),
        ((602, 2434, 2700), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2461, 2700), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2671, 2700), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2434, 2699), 7500, (2, False), "Guarded upload evidence"),
        ((7200, 6901, 7200), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2434, 2700), 7199, (2, False), "Missing fresh exclusive authority"),
        ((7200, 2434, 7200), 7500, (1, False), "Missing fresh exclusive authority"),
        ((2700, 2434, 2700), 7500, (3, False), "settled terminal"),
        ((2700, 2434, 2700), 7500, (3, True), None),
        ((2700, 2434, 2700), 7500, (4, False), "settled terminal"),
        ((2700, 2434, 2700), 7500, (4, True), None),
        ((2700, 2434, 2700), 7500, (4, "missing"), "settled commit-pending"),
        ((2700, 2434, 2700), 7500, (4, "unsettled"), "settled commit-pending"),
    ],
)
def test_guarded_bulk_grant_uses_observed_evidence_and_full_authority(
    case: Case,
    evidence: tuple[int, int, int],
    authority: int,
    attempt_scope: tuple[int, bool | str],
    error: str | None,
) -> None:
    """Allow planning against 45 observed minutes, not against the hard stop."""
    schema, retained = attempt_scope
    lifetime, timing, bearer = evidence
    root = case.registry.directory.parents[2]
    now = int(time.time())
    placement = root / "operator"
    placement.mkdir(mode=0o700)
    histories = []
    for label, failure in [
        ("original", {"type": "DeliveryError"}),
        ("guarded", {"type": "_PushError", "client_cleanup_complete": True}),
    ]:
        receipt = placement / f"{label}.json"
        receipt.write_text(
            json.dumps(
                {
                    "immutable_reference": STOCK_43.reference,
                    "image_id": STOCK_43.image,
                    "immutable_status": "push-unknown",
                    "digest": None,
                    "failure": failure,
                }
            ),
            encoding="utf-8",
        )
        receipt.chmod(0o600)
        histories.append(str(receipt))
    generation = case.registry.directory.parent
    original = generation / ".resumable-43"
    original_receipt = generation / "base-resumable-publication-manifest.json"
    saved: dict[Path, bytes] = {}
    if retained:
        original.mkdir(mode=0o700)
        layer = case.prepared.layers[0]
        saved = {
            original / "layer.gzip": gzip.compress(layer.path.read_bytes(), mtime=0),
            original / "checkpoint.json": json.dumps(
                {
                    "schema": 1,
                    "reference": STOCK_43.reference,
                    "image": case.prepared.config_blob.digest,
                    "descriptors": [
                        item.record() for item in case.prepared.descriptors
                    ],
                    "manifest": {
                        "digest": case.prepared.digest,
                        "size": len(case.prepared.manifest),
                    },
                    "spool": layer.blob.digest,
                    "active": {
                        "digest": layer.blob.digest,
                        "size": layer.blob.size,
                        "offset": 11,
                        "end": 22,
                        "phase": "patch-pending",
                        "location": LOCATION,
                    },
                    "spent": 22,
                    "verified_commits": [],
                    "binding": None,
                    "manifest_pending": False,
                    "failure": {
                        "operation": "range-patch",
                        "client_cleanup_complete": True,
                    },
                    "remote_cleanup": "unknown",
                }
            ).encode(),
            original_receipt: json.dumps(
                {
                    "immutable_reference": STOCK_43.reference,
                    "image_id": case.prepared.config_blob.digest,
                    "immutable_status": "push-unknown",
                    "status": "failed",
                    "digest": None,
                    "failure": {
                        "client_cleanup_complete": True,
                        "remote_cleanup": "unknown",
                    },
                }
            ).encode(),
        }
        if schema == 4 and retained != "missing":
            followup = generation / ".resumable-43-followup"
            followup.mkdir(mode=0o700)
            prior = record(decode(saved[original / "checkpoint.json"].decode()))
            prior.update(
                prior_checkpoint=digest(
                    json.dumps(prior, sort_keys=True, separators=(",", ":")).encode()
                ),
                spool=None,
                spent=layer.blob.size,
                budget=layer.blob.size + len(case.prepared.manifest),
                missing=[layer.blob.digest],
                checked_layers=[layer.blob.digest],
                active={
                    "phase": "commit-pending",
                    "digest": layer.blob.digest,
                    "size": layer.blob.size,
                    "offset": layer.blob.size,
                    "end": layer.blob.size,
                    "location": LOCATION,
                },
                failure={
                    "operation": "blob-commit",
                    "client_cleanup_complete": retained != "unsettled",
                },
            )
            saved.update(
                {
                    followup / "checkpoint.json": json.dumps(prior).encode(),
                    generation / "base-resumable-followup-manifest.json": saved[
                        original_receipt
                    ],
                }
            )
        for path, contents in saved.items():
            path.write_bytes(contents)
            path.chmod(0o600)
    grant = placement / "grant.json"
    grant.write_text(
        json.dumps(
            {
                "schema": schema,
                "reference": STOCK_43.reference,
                "image_id": STOCK_43.image,
                "exclusive": True,
                "docker_push_idle": True,
                "daemon_checked_at": now,
                "approved_until": now + authority,
                "authority": "fixture approval",
                "historical_receipts": histories,
                "status_read": schema < 3,
                "cancel": schema < 3,
                "proof": {
                    "lifetime": "fixture",
                    "range": "fixture",
                    "commit": "fixture",
                    "timing": "fixture",
                    "bearer": "fixture",
                    "lifetime_seconds": lifetime,
                    "timing_estimate_seconds": timing,
                    "range_bytes": 4194304,
                    "commit_form": "empty",
                    "bearer_seconds": bearer,
                },
            }
        ),
        encoding="utf-8",
    )
    grant.chmod(0o600)

    def no_auth(_clock: RunClock) -> GitHubLogin:
        pytest.fail("Grant admission alone must not authenticate")

    attempt = resumable_attempt(
        paths=ProjectPaths(root),
        generation=case.registry.directory.parent,
        prepared=case.prepared,
        grant_path=grant,
        encoder=None,
        login=no_auth,
    )
    if error is None:
        with attempt as (admitted, _login):
            assert not admitted.effects_possible
            if schema == 4:
                assert admitted.directory.name == ".resumable-43-commit-slot"
        if retained:
            assert admitted.directory != original
            assert not (admitted.directory / "layer.gzip").exists()
            assert all(
                path.read_bytes() == contents for path, contents in saved.items()
            )
            with (
                pytest.raises(ResumeError, match="does not authorize relaunching"),
                resumable_attempt(
                    paths=ProjectPaths(root),
                    generation=generation,
                    prepared=case.prepared,
                    grant_path=grant,
                    encoder=None,
                    login=no_auth,
                ),
            ):
                pytest.fail("The separately authorized attempt is single-use too")
    else:
        with pytest.raises(ResumeError, match=error), attempt:
            pytest.fail("Insufficient proof or authority cannot open an attempt")
    assert not case.registry.calls
