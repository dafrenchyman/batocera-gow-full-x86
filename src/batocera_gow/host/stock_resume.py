"""Admit a current grant for a pinned stock-base publication."""

import fcntl
import hashlib
import json
import os
import stat
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.ghcr_inputs import (
    LAYER_SPOOL_NAME,
    PRIVATE_DIRECTORY_MODE,
    PRIVATE_FILE_MODE,
    STOCK_43,
    STOCK_44,
    PreparedBase,
    admit_base,
)
from batocera_gow.host.ghcr_resume import (
    MAX_RANGE_BYTES,
    ResumeAttempt,
    ResumeError,
    TerminalSpool,
    UploadPolicy,
    bound_digest,
    checkpoint_start,
)
from batocera_gow.host.ghcr_wire import (
    EMPTY_COMMIT_SECONDS,
    RESUMABLE_ATTEMPT_SECONDS,
    RESUMABLE_REPOSITORY_PATH,
    CurlWire,
    RegistryWire,
    RunClock,
    WireError,
    boot_id,
    boot_time,
)
from batocera_gow.host.registry_auth import GitHubLogin, RegistryAuthenticationError
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)

STATE_DIRECTORY = ".resumable-43"
RESUMABLE_RECEIPT = "base-resumable-publication-manifest.json"
FOLLOWUP_DIRECTORY = ".resumable-43-followup"
FOLLOWUP_RECEIPT = "base-resumable-followup-manifest.json"
COMMIT_SLOT_DIRECTORY = ".resumable-43-commit-slot"
_STOCK_44_DIRECTORY = ".resumable-44"
_STOCK_44_RECEIPT = "base-resumable-44-publication-manifest.json"
_ATTEMPT_RECEIPTS = {
    COMMIT_SLOT_DIRECTORY: "base-resumable-commit-slot-manifest.json",
    FOLLOWUP_DIRECTORY: FOLLOWUP_RECEIPT,
    STATE_DIRECTORY: RESUMABLE_RECEIPT,
}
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
_RECORD_LIMIT = 128 * 1024
_CITATION_LIMIT = 1024
_HISTORICAL_ATTEMPTS = 2
_SCOPE = "/token?service=ghcr.io&scope=repository%3A" + (
    RESUMABLE_REPOSITORY_PATH.removeprefix("/v2/") + "%3Apull%2Cpush"
)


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


def _private_record(paths: ProjectPaths, path: Path) -> dict[str, Json]:
    raw = path if path.is_absolute() else paths.root / path
    if raw != paths.assert_local(raw):
        message = "Private attempt evidence must be a direct project path"
        raise ResumeError(message)
    descriptor = os.open(raw, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or stat.S_IMODE(info.st_mode) != PRIVATE_FILE_MODE
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or not 0 < info.st_size <= _RECORD_LIMIT
        ):
            message = "Private attempt evidence must be an owned bounded 0600 file"
            raise ResumeError(message)
        raw_bytes = stream.read(_RECORD_LIMIT + 1)
    if len(raw_bytes) != info.st_size:
        message = "Private attempt evidence changed while reading"
        raise ResumeError(message)
    return record(decode(raw_bytes.decode("utf-8")))


def _seconds(value: Json) -> int:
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
class _Grant:
    expires: int
    policy: UploadPolicy
    bearer_seconds: int
    directory: str
    timing_estimate_seconds: int
    blob_timing_seconds: dict[str, int] | None

    def current(self) -> None:
        if time.time() >= self.expires:
            message = "The scoped resumable publication authority expired"
            raise ResumeError(message)


def _grant(*, paths: ProjectPaths, path: Path, clock: RunClock, v44: bool) -> _Grant:
    """Check the operator's evidence and current scope without claiming live proof."""
    value = _private_record(paths, path)
    exact = STOCK_44 if v44 else STOCK_43
    directories = (
        {_STOCK_44_GRANT_SCHEMA: _STOCK_44_DIRECTORY} if v44 else _GRANT_DIRECTORIES
    )
    checked = _seconds(value.get("daemon_checked_at"))
    schema = value.get("schema")
    expires = _seconds(value.get("approved_until"))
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
    range_bytes = _seconds(proof.get("range_bytes"))
    lifetime = _seconds(proof.get("lifetime_seconds"))
    estimate = _seconds(proof.get("timing_estimate_seconds"))
    bearer_seconds = _seconds(proof.get("bearer_seconds"))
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
    return _Grant(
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
        digest: _seconds(seconds)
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
    original, guarded = [_private_record(paths, Path(text(item))) for item in locations]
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


def _terminal_spool(
    paths: ProjectPaths, generation: Path, prepared: PreparedBase
) -> TerminalSpool:
    """Require the intact, settled first attempt, not a resumable in-flight one."""
    directory = generation / STATE_DIRECTORY
    message = "The follow-up requires the exact settled terminal attempt and spool"
    try:
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
        ):
            raise ResumeError(message)
        prior = _private_record(paths, directory / "checkpoint.json")
        receipt = _private_record(paths, generation / RESUMABLE_RECEIPT)
        spool = (directory / LAYER_SPOOL_NAME).lstat()
    except FileNotFoundError as error:
        raise ResumeError(message) from error
    expected = prepared.layers[0].blob
    active = record(prior.get("active"))
    failure = record(prior.get("failure"))
    receipt_failure = record(receipt.get("failure"))
    offset = active.get("offset")
    end = active.get("end")
    if (
        prior.get("schema") != 1
        or prior.get("reference") != STOCK_43.reference
        or prior.get("image") != prepared.config_blob.digest
        or prior.get("descriptors") != [blob.record() for blob in prepared.descriptors]
        or prior.get("manifest")
        != {"digest": prepared.digest, "size": len(prepared.manifest)}
        or prior.get("spool") != expected.digest
        or prior.get("binding") is not None
        or prior.get("manifest_pending") is not False
        or prior.get("verified_commits") != []
        or prior.get("remote_cleanup") != "unknown"
        or failure.get("operation") != "range-patch"
        or failure.get("client_cleanup_complete") is not True
        or active.get("phase") != "patch-pending"
        or active.get("digest") != expected.digest
        or active.get("size") != expected.size
        or type(offset) is not int
        or type(end) is not int
        or not 0 <= offset < end <= expected.size
        or prior.get("spent") != end
        or receipt.get("immutable_reference") != STOCK_43.reference
        or receipt.get("image_id") != prepared.config_blob.digest
        or receipt.get("status") != "failed"
        or receipt.get("immutable_status") != "push-unknown"
        or receipt.get("digest") is not None
        or receipt_failure.get("client_cleanup_complete") is not True
        or receipt_failure.get("remote_cleanup") != "unknown"
        or not stat.S_ISREG(spool.st_mode)
        or spool.st_uid != os.geteuid()
        or spool.st_nlink != 1
        or stat.S_IMODE(spool.st_mode) != PRIVATE_FILE_MODE
        or spool.st_size != expected.size
    ):
        raise ResumeError(message)
    encoded = json.dumps(prior, sort_keys=True, separators=(",", ":")).encode()
    return TerminalSpool(directory, "sha256:" + hashlib.sha256(encoded).hexdigest())


def _require_terminal_commit(
    paths: ProjectPaths,
    generation: Path,
    prepared: PreparedBase,
    spool: TerminalSpool,
) -> None:
    """Require the exact stopped empty-commit attempt without opening it."""
    directory = generation / FOLLOWUP_DIRECTORY
    message = "The commit-slot grant requires the exact settled commit-pending attempt"
    try:
        info = directory.lstat()
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
        ):
            raise ResumeError(message)
        prior = _private_record(paths, directory / "checkpoint.json")
        receipt = _private_record(paths, generation / FOLLOWUP_RECEIPT)
    except FileNotFoundError as error:
        raise ResumeError(message) from error
    blob = prepared.layers[0].blob
    expected: dict[str, Json] = {
        "schema": 1,
        "reference": STOCK_43.reference,
        "image": prepared.config_blob.digest,
        "descriptors": [item.record() for item in prepared.descriptors],
        "manifest": {"digest": prepared.digest, "size": len(prepared.manifest)},
        "prior_checkpoint": spool.checkpoint_digest,
        "missing": [blob.digest],
        "checked_layers": [blob.digest],
        "budget": blob.size + len(prepared.manifest),
        "spent": blob.size,
        "spool": None,
        "manifest_pending": False,
        "binding": None,
        "verified_commits": [],
        "remote_cleanup": "unknown",
    }
    active: dict[str, Json] = {
        "phase": "commit-pending",
        "digest": blob.digest,
        "size": blob.size,
        "offset": blob.size,
        "end": blob.size,
    }
    observed = record(prior.get("active"))
    failure = record(prior.get("failure"))
    receipt_failure = record(receipt.get("failure"))
    if (
        any(prior.get(key) != value for key, value in expected.items())
        or any(observed.get(key) != value for key, value in active.items())
        or failure.get("operation") != "blob-commit"
        or failure.get("client_cleanup_complete") is not True
        or receipt.get("immutable_reference") != STOCK_43.reference
        or receipt.get("image_id") != prepared.config_blob.digest
        or receipt.get("status") != "failed"
        or receipt.get("immutable_status") != "push-unknown"
        or receipt.get("digest") is not None
        or receipt_failure.get("client_cleanup_complete") is not True
        or receipt_failure.get("remote_cleanup") != "unknown"
    ):
        raise ResumeError(message)


class _Bearer:
    """Use one scoped bearer, without inventing a TTL for the v44 route."""

    def __init__(
        self,
        *,
        clock: RunClock,
        wire: RegistryWire,
        grant: _Grant,
        login: Callable[[], GitHubLogin],
    ) -> None:
        self.clock = clock
        self.wire = wire
        self.grant = grant
        self.login = login
        self.token = ""
        self.fresh_until: float | None = None

    def __call__(self, _operation: str, timeout: float) -> str:
        self.grant.current()
        if self.token:
            self._require_coverage(timeout)
            return self.token
        return self._exchange(timeout)

    def _exchange(self, timeout: float) -> str:
        started = self.clock.now()
        wall_started = time.time()
        response = self.wire.request(
            method="GET",
            target=_SCOPE,
            headers={"Authorization": self.login().authorization},
            body=b"",
            timeout=self.clock.request_timeout(),
        )
        if response.status != HTTPStatus.OK:
            message = (
                f"GHCR scoped credential exchange refused (HTTP {response.status})"
            )
            raise ResumeError(message)
        try:
            result = record(decode(response.body.decode("utf-8")))
            token = text(result.get("token", result.get("access_token")))
            if self.grant.blob_timing_seconds is None:
                lifetime = _seconds(result.get("expires_in", self.grant.bearer_seconds))
                self.fresh_until = started + min(lifetime, self.grant.bearer_seconds)
            elif "expires_in" in result:
                lifetime = _seconds(result["expires_in"])
                self.fresh_until = started + lifetime
                if "issued_at" in result:
                    issued = datetime.fromisoformat(text(result["issued_at"]))
                    if issued.utcoffset() is None:
                        message = "GHCR bearer issue time lacks a time zone"
                        raise ResumeError(message)
                    self.fresh_until = min(
                        self.fresh_until,
                        started + issued.timestamp() + lifetime - wall_started,
                    )
        except (ValueError, TypeError, OverflowError) as error:
            message = "GHCR did not return a usable scoped credential"
            raise ResumeError(message) from error
        if not token:
            message = "GHCR did not return a usable scoped credential"
            raise ResumeError(message)
        if self.grant.blob_timing_seconds is None:
            self._require_coverage(
                self.grant.timing_estimate_seconds + EMPTY_COMMIT_SECONDS
            )
        else:
            self._require_coverage(timeout)
        self.token = token
        return token

    def _require_coverage(self, seconds: float) -> None:
        fresh_until = self.fresh_until
        if fresh_until is not None and fresh_until - self.clock.now() < seconds:
            message = "Scoped GHCR bearer cannot cover the next bounded request"
            raise ResumeError(message)

    def admit_blob(self, digest: str) -> None:
        """Check the planned work against this exact blob and current authority."""
        self.grant.current()
        timings = self.grant.blob_timing_seconds
        if timings is None or digest not in timings or not self.token:
            message = "No scoped timing or authenticated admission for this blob"
            raise ResumeError(message)
        seconds = timings[digest]
        if self.clock.finish - self.clock.now() < seconds:
            message = "Blob timing estimate does not fit the original attempt deadline"
            raise ResumeError(message)
        self._require_coverage(seconds)


def _attempt_directory(  # noqa: PLR0913 - check the selected work with its owned inputs.
    paths: ProjectPaths,
    generation: Path,
    prepared: PreparedBase,
    grant: _Grant,
    *,
    boot: str,
    encoder: Path | None,
) -> tuple[Path, TerminalSpool | None]:
    directory = generation / grant.directory
    if grant.directory != STATE_DIRECTORY:
        receipt = generation / resumable_receipt_name(directory)
        if any(path.exists() or path.is_symlink() for path in (directory, receipt)):
            message = "The guarded grant does not authorize relaunching the attempt"
            raise ResumeError(message)
        if grant.directory == _STOCK_44_DIRECTORY:
            directory.mkdir(mode=PRIVATE_DIRECTORY_MODE)
            return directory, None
        if encoder is not None:
            message = "The follow-up must borrow the original exact spool"
            raise ResumeError(message)
        prior_spool = _terminal_spool(paths, generation, prepared)
        if grant.directory == COMMIT_SLOT_DIRECTORY:
            _require_terminal_commit(paths, generation, prepared, prior_spool)
        directory.mkdir(mode=PRIVATE_DIRECTORY_MODE)
        return directory, prior_spool
    if directory.is_symlink():
        message = "Resumable attempt directory cannot be a symlink"
        raise ResumeError(message)
    if checkpoint_start(directory, boot) is not None:
        message = "The guarded grant does not authorize relaunching the attempt"
        raise ResumeError(message)
    directory.mkdir(mode=PRIVATE_DIRECTORY_MODE, exist_ok=True)
    return directory, None


def _require_private_attempt(directory: Path) -> None:
    info = directory.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
    ):
        message = "Resumable attempt directory is not a private owned directory"
        raise ResumeError(message)


@contextmanager
def resumable_attempt(  # noqa: PLR0913 - scoped resources supplied together at the CLI boundary.
    *,
    paths: ProjectPaths,
    generation: Path,
    prepared: PreparedBase,
    grant_path: Path,
    encoder: Path | None,
    login: Callable[[RunClock], GitHubLogin],
    v44: bool = False,
) -> Iterator[tuple[ResumeAttempt, Callable[[], GitHubLogin]]]:
    """Hold the operational publication lock across auth, readback and settlement."""
    exact = STOCK_44 if v44 else STOCK_43
    if v44 and (
        prepared.config_blob.digest != exact.image
        or tuple(layer.blob for layer in prepared.layers) != exact.layers
        or prepared.digest != exact.manifest_digest
    ):
        message = "The v44 grant requires the pinned config, layers and manifest"
        raise ResumeError(message)
    parent = paths.assert_local("output/tmp")
    parent.mkdir(parents=True, exist_ok=True)
    lock = parent / "g19-stock-base-publication.lock"
    descriptor = os.open(
        lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600
    )
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or info.st_mode & 0o022
        ):
            message = "Publication lock is not an owned regular file"
            raise ResumeError(message)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            message = "Another operator holds the stock-base publication lock"
            raise ResumeError(message) from error
        boot = boot_id()
        clock = RunClock(
            started=boot_time(),
            now=boot_time,
            sleep=time.sleep,
        )
        clock.request_timeout()
        grant = _grant(paths=paths, path=grant_path, clock=clock, v44=v44)
        directory, prior_spool = _attempt_directory(
            paths, generation, prepared, grant, boot=boot, encoder=encoder
        )
        _require_private_attempt(directory)
        credential: GitHubLogin | None = None

        def scoped_login() -> GitHubLogin:
            nonlocal credential
            if credential is None:
                grant.current()
                credential = login(clock)
            return credential

        wire = CurlWire(lock_fd=descriptor)
        authorize = _Bearer(
            clock=clock,
            wire=wire,
            grant=grant,
            login=scoped_login,
        )
        attempt = ResumeAttempt(
            directory=directory,
            reference=exact.reference,
            prepared=prepared,
            clock=clock,
            boot=boot,
            policy=grant.policy,
            encoder=encoder,
            wire=wire,
            authorize=authorize,
            admit_blob=authorize.admit_blob if v44 else None,
            prior_spool=prior_spool,
            lock_fd=descriptor,
        )
        try:
            yield attempt, scoped_login
            clock.check_settled()
        except (
            ResumeError,
            WireError,
            RegistryAuthenticationError,
            OSError,
            TypeError,
            ValueError,
            KeyboardInterrupt,
        ) as error:
            attempt.stop(error)
            raise
    finally:
        os.close(descriptor)


def resumable_receipt_name(directory: Path) -> str:
    """Choose the isolated receipt for the selected one-use journal."""
    if directory.name == _STOCK_44_DIRECTORY:
        return _STOCK_44_RECEIPT
    return _ATTEMPT_RECEIPTS.get(directory.name, RESUMABLE_RECEIPT)


def retained_binding(
    paths: ProjectPaths, generation: Path, reference: str
) -> tuple[str, str] | None:
    """After the opt-in route, a public check must not become a default push."""
    if reference == STOCK_44.reference:
        directory = generation / _STOCK_44_DIRECTORY
        if paths.assert_local(directory) != directory:
            message = "Resumable attempt directory cannot be redirected"
            raise ResumeError(message)
        if directory.exists():
            _require_private_attempt(directory)
        return bound_digest(
            directory, reference=reference, image=STOCK_44.image
        ), _STOCK_44_RECEIPT
    if reference != STOCK_43.reference:
        return None
    for dirname, receipt in _ATTEMPT_RECEIPTS.items():
        directory = generation / dirname
        if not directory.exists() and not directory.is_symlink():
            if dirname != STATE_DIRECTORY and (
                (generation / receipt).exists() or (generation / receipt).is_symlink()
            ):
                message = "Resumable receipt has no private attempt directory"
                raise ResumeError(message)
            continue
        if paths.assert_local(directory) != directory:
            message = "Resumable attempt directory cannot be redirected"
            raise ResumeError(message)
        digest = bound_digest(
            directory=directory, reference=reference, image=STOCK_43.image
        )
        return digest, receipt
    return None
