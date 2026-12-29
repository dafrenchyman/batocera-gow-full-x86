"""Admit exact stock-base inputs and current scoped publication grants."""

import time
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.ghcr.clock import (
    EMPTY_COMMIT_SECONDS,
    RESUMABLE_ATTEMPT_SECONDS,
    RunClock,
)
from batocera_gow.host.publication.ghcr.inputs import (
    STOCK_43,
    STOCK_44,
    PreparedBase,
    admit_base,
)
from batocera_gow.host.publication.ghcr.protocol import (
    MAX_RANGE_BYTES,
    ResumeError,
    UploadPolicy,
)
from batocera_gow.host.publication.stock.records import (
    COMMIT_SLOT_DIRECTORY,
    FOLLOWUP_DIRECTORY,
    STATE_DIRECTORY,
    STOCK_44_DIRECTORY,
    read_private_record,
)
from batocera_gow.host.remote_payload.json_data import Json, record, sequence, text

_GRANT_SCHEMA = 2
_FOLLOWUP_GRANT_SCHEMA = 3
_COMMIT_SLOT_GRANT_SCHEMA = 4
_STOCK_44_GRANT_SCHEMA = 6
_GRANT_DIRECTORIES = {
    _GRANT_SCHEMA: STATE_DIRECTORY,
    _FOLLOWUP_GRANT_SCHEMA: FOLLOWUP_DIRECTORY,
    _COMMIT_SLOT_GRANT_SCHEMA: COMMIT_SLOT_DIRECTORY,
}
_AUTHORITY_SECONDS = 90
_TIMING_MARGIN_SECONDS = 5 * 60
_OBSERVED_LIFETIME_SECONDS = 45 * 60
_CITATION_LIMIT = 1024
_HISTORICAL_ATTEMPTS = 2


def admit_resumable(
    *, paths: ProjectPaths, plan: dict[str, Json], v44: bool
) -> PreparedBase:
    """Refuse any profile, build or image outside the explicitly selected tuple."""
    exact = STOCK_44 if v44 else STOCK_43
    producer = record(plan["producer"])
    if (
        plan["immutable_reference"] != exact.reference
        or producer["image_id"] != exact.image
    ):
        profile = "44/v3" if v44 else "43.1"
        message = f"The resumable route only admits the pinned {profile} stock base"
        raise ResumeError(message)
    return admit_base(paths=paths, producer=producer, exact=exact)


def positive_seconds(value: Json) -> int:
    """Admit positive whole seconds from grant and bearer records."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        message = "Resumable authorization requires positive whole seconds"
        raise ResumeError(message)
    return value


def _approval(value: Json) -> bool:
    if not isinstance(value, bool):
        message = "Resumable authorization requires explicit recovery permissions"
        raise ResumeError(message)
    return value


def _citation(value: Json) -> str:
    citation = text(value).strip()
    if not citation or len(citation) > _CITATION_LIMIT:
        message = "Resumable authorization lacks a bounded proof reference"
        raise ResumeError(message)
    return citation


@dataclass(frozen=True)
class PublicationGrant:
    """Keep the admitted scope, evidence limits and current authority deadline."""

    expires: int
    policy: UploadPolicy
    bearer_seconds: int
    directory: str
    timing_estimate_seconds: int
    blob_timing_seconds: dict[str, int] | None

    def current(self) -> None:
        """Refuse work after the original publication authority expires."""
        if time.time() >= self.expires:
            message = "The scoped resumable publication authority expired"
            raise ResumeError(message)


def admit_grant(
    *, paths: ProjectPaths, path: Path, clock: RunClock, v44: bool
) -> PublicationGrant:
    """Check the operator's evidence and current scope without claiming live proof."""
    value = read_private_record(paths, path)
    exact = STOCK_44 if v44 else STOCK_43
    directories = (
        {_STOCK_44_GRANT_SCHEMA: STOCK_44_DIRECTORY} if v44 else _GRANT_DIRECTORIES
    )
    checked = positive_seconds(value.get("daemon_checked_at"))
    schema = value.get("schema")
    expires = positive_seconds(value.get("approved_until"))
    now = time.time()
    if (
        type(schema) is not int
        or schema not in directories
        or value.get("reference") != exact.reference
        or value.get("image_id") != exact.image
        or value.get("exclusive") is not True
        or value.get("docker_push_idle") is not True
        or not 0 <= now - checked <= _AUTHORITY_SECONDS
        or expires <= now + clock.finish - clock.now()
    ):
        message = "Missing fresh exclusive authority or local Docker reconciliation"
        raise ResumeError(message)
    _citation(value.get("authority"))
    expected_missing = _missing_proof(value) if v44 else None
    if not v44:
        _historical(paths, sequence(value.get("historical_receipts")))
    proof = record(value.get("proof"))
    for key in ("lifetime", "range", "commit", "timing", "bearer"):
        _citation(proof.get(key))
    range_bytes = positive_seconds(proof.get("range_bytes"))
    lifetime = positive_seconds(proof.get("lifetime_seconds"))
    estimate = positive_seconds(proof.get("timing_estimate_seconds"))
    bearer_seconds = positive_seconds(proof.get("bearer_seconds"))
    timing_limit = RESUMABLE_ATTEMPT_SECONDS - _TIMING_MARGIN_SECONDS
    blob_timing = None
    if expected_missing is None:
        timing_limit = min(
            timing_limit, min(lifetime, bearer_seconds) - EMPTY_COMMIT_SECONDS
        )
    else:
        blob_timing = _blob_timing_proof(proof, expected_missing)
    if (
        min(lifetime, bearer_seconds) < _OBSERVED_LIFETIME_SECONDS
        or estimate > timing_limit
        or (blob_timing is not None and estimate < sum(blob_timing.values()))
        or range_bytes != MAX_RANGE_BYTES
        or proof.get("commit_form") != "empty"
    ):
        message = "Guarded upload evidence does not support the planned attempt"
        raise ResumeError(message)
    if schema != _GRANT_SCHEMA and (
        value.get("status_read") is not False or value.get("cancel") is not False
    ):
        message = "The separately granted attempt cannot query or cancel a session"
        raise ResumeError(message)
    policy = UploadPolicy(
        range_bytes=range_bytes,
        ranged_commit=False,
        status_read=_approval(value.get("status_read")),
        cancel=_approval(value.get("cancel")),
        upload_only=None if v44 else STOCK_43.layers[0].digest,
        require_absent=schema == _COMMIT_SLOT_GRANT_SCHEMA,
        expected_missing=expected_missing,
    )
    return PublicationGrant(
        expires=expires,
        policy=policy,
        bearer_seconds=bearer_seconds,
        timing_estimate_seconds=estimate,
        directory=directories[schema],
        blob_timing_seconds=blob_timing,
    )


def _missing_proof(value: dict[str, Json]) -> frozenset[str]:
    expected = [text(item) for item in sequence(value.get("missing_digests"))]
    pins = {STOCK_44.image, *(layer.digest for layer in STOCK_44.layers)}
    if len(set(expected)) != len(expected) or not pins.issuperset(expected):
        message = "The v44 timing proof requires a set of pinned missing descriptors"
        raise ResumeError(message)
    return frozenset(expected)


def _blob_timing_proof(
    proof: dict[str, Json], expected: frozenset[str]
) -> dict[str, int]:
    timings = {
        digest: positive_seconds(seconds)
        for digest, seconds in record(proof.get("blob_timing_seconds")).items()
    }
    if timings.keys() != expected or any(
        not EMPTY_COMMIT_SECONDS < seconds <= _OBSERVED_LIFETIME_SECONDS
        for seconds in timings.values()
    ):
        message = "Per-blob timing evidence does not cover the exact missing set"
        raise ResumeError(message)
    return timings


def _historical(paths: ProjectPaths, locations: list[Json]) -> None:
    if len(locations) != _HISTORICAL_ATTEMPTS:
        message = "Both distinct historical push-unknown receipts are required"
        raise ResumeError(message)
    original, guarded = [
        read_private_record(paths, Path(text(item))) for item in locations
    ]
    for value in (original, guarded):
        if (
            value.get("immutable_reference") != STOCK_43.reference
            or value.get("image_id") != STOCK_43.image
            or value.get("immutable_status") != "push-unknown"
            or value.get("digest") is not None
        ):
            message = "Historical receipt does not show the exact unresolved push"
            raise ResumeError(message)
    original_failure = record(original.get("failure"))
    if (
        original_failure.get("type") != "DeliveryError"
        or original_failure.get("detail") is not None
        or "client_cleanup_complete" in original_failure
        or record(guarded.get("failure")).get("client_cleanup_complete") is not True
    ):
        message = "Both original and guarded push-unknown histories are required"
        raise ResumeError(message)
