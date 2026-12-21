"""One exact, non-replaying GHCR upload attempt and its private journal."""

import hashlib
import io
import json
import math
import os
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import BinaryIO
from urllib.parse import parse_qsl, urlsplit

from batocera_gow.host.ghcr_inputs import (
    LAYER_SPOOL_NAME,
    MANIFEST_MEDIA_TYPE,
    METADATA_LIMIT,
    PRIVATE_FILE_MODE,
    STOCK_44,
    Blob,
    LayerInput,
    PreparedBase,
    SpoolUnsettledError,
    admit_capacity,
    prepare_layer,
    retire_layer,
    verify_layer,
)
from batocera_gow.host.ghcr_wire import (
    EMPTY_COMMIT_SECONDS,
    REQUEST_SECONDS,
    RESUMABLE_REPOSITORY_PATH,
    RegistryWire,
    Response,
    RunClock,
    TransferDiagnostics,
    WireError,
    upload_session_id,
)
from batocera_gow.host.output_retention import atomic_record
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)

_JOURNAL = "checkpoint.json"
_ORIGIN = "https://ghcr.io"
_BLOBS = RESUMABLE_REPOSITORY_PATH + "/blobs/"
_UPLOADS = _BLOBS + "uploads/"
_MANIFESTS = RESUMABLE_REPOSITORY_PATH + "/manifests/"
_SCHEMA2 = MANIFEST_MEDIA_TYPE
_MANIFEST_ACCEPT = (
    f"{_SCHEMA2}, application/vnd.oci.image.manifest.v1+json, "
    "application/vnd.docker.distribution.manifest.list.v2+json, "
    "application/vnd.oci.image.index.v1+json"
)
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_TOKEN = re.compile(r"[A-Za-z0-9._~+/=-]+")
_MAX_LOCATION = 8192
_MAX_CHECKPOINT = 64 * 1024
_FINAL_CHECKPOINT_SECONDS = 1
_PARTIAL_CHECKPOINT = re.compile(r"checkpoint\.json\.partial-[0-9a-f]{32}")
_NO_LONGER_ABSENT = "The exact blob or manifest is no longer absent; no upload allowed"
MAX_RANGE_BYTES = 4 * 1024 * 1024


class ResumeError(RuntimeError):
    """Report an exact-upload failure without external content or session URLs."""


@dataclass(frozen=True)
class UploadPolicy:
    """Proven upload protocol and the current permissions for writes and recovery."""

    range_bytes: int
    ranged_commit: bool
    status_read: bool
    cancel: bool
    upload_only: str | None = None
    require_absent: bool = False
    expected_missing: frozenset[str] | None = None


@dataclass(frozen=True)
class Binding:
    """A tag and its exact digest reference both matched the admitted bytes."""

    digest: str
    reused: bool


@dataclass(frozen=True)
class TerminalSpool:
    """Borrow immutable bytes without opening or changing the stopped attempt."""

    directory: Path
    checkpoint_digest: str


def _number(value: Json) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        message = "Invalid private upload checkpoint counter"
        raise ResumeError(message)
    return value


def _session(location: str) -> tuple[str, str]:
    """Validate the repository, preserve the opaque query, and pin the session ID."""
    absolute = _ORIGIN + location if location.startswith(_BLOBS) else location
    if (
        len(absolute) > _MAX_LOCATION
        or not absolute.isascii()
        or re.search(r"[\x00-\x20\x7f]", absolute)
        or any(char in absolute for char in "\\#")
        or re.search(r"%(?![0-9A-Fa-f]{2})", absolute)
    ):
        message = "Invalid GHCR upload session location"
        raise ResumeError(message)
    try:
        parts = urlsplit(absolute)
    except ValueError as error:
        message = "Invalid GHCR upload session location"
        raise ResumeError(message) from error
    identifier = upload_session_id(parts.path)
    if (
        not absolute.startswith(_ORIGIN + "/")
        or (parts.scheme, parts.netloc) != ("https", "ghcr.io")
        or identifier is None
        or any(
            key == "digest" for key, _ in parse_qsl(parts.query, keep_blank_values=True)
        )
    ):
        message = "GHCR returned a different origin, repository or invalid session"
        raise ResumeError(message)
    return absolute, identifier


def _checkpoint(directory: Path) -> dict[str, Json] | None:
    path = directory / _JOURNAL
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or stat.S_IMODE(info.st_mode) != PRIVATE_FILE_MODE
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or not 0 < info.st_size <= _MAX_CHECKPOINT
        ):
            message = "Private upload checkpoint ownership or size is invalid"
            raise ResumeError(message)
        contents = stream.read(_MAX_CHECKPOINT + 1)
    if len(contents) != info.st_size:
        message = "Private upload checkpoint changed while reading"
        raise ResumeError(message)
    return record(decode(contents.decode("utf-8")))


def checkpoint_start(directory: Path, boot: str) -> float | None:
    """Read the original boot-clock origin without authorizing effects or reset."""
    state = _checkpoint(directory)
    if state is None:
        return None
    started = state.get("started")
    if (
        state.get("boot") != boot
        or not isinstance(started, (int, float))
        or isinstance(started, bool)
        or not math.isfinite(started)
        or started < 0
    ):
        message = "Original resumable upload clock cannot be verified"
        raise ResumeError(message)
    return float(started)


def bound_digest(directory: Path, reference: str, image: str) -> str:
    """Read a completed tag-and-digest binding without resuming a write."""
    state = _checkpoint(directory)
    if (
        state is not None
        and state.get("reference") == reference
        and state.get("image") == image
    ):
        binding = state.get("binding")
        if binding is not None:
            digest = text(record(binding).get("digest"))
            if _DIGEST.fullmatch(digest):
                return digest
    message = "Resumable stock-base publication has no verified immutable binding"
    raise ResumeError(message)


def _discard_incomplete_updates(directory: Path) -> None:
    """Bound atomic-update overlap after a hard stop without touching other files."""
    for path in directory.iterdir():
        if not _PARTIAL_CHECKPOINT.fullmatch(path.name):
            continue
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or info.st_size > _MAX_CHECKPOINT
        ):
            message = "Unexpected private upload checkpoint temporary"
            raise ResumeError(message)
        path.unlink()


class ResumeAttempt:
    """Own the protocol transitions, exact staged bytes and durable progress."""

    def __init__(  # noqa: PLR0913 - bind one attempt to its effects and exact inputs.
        self,
        *,
        directory: Path,
        reference: str,
        prepared: PreparedBase,
        clock: RunClock,
        boot: str,
        policy: UploadPolicy,
        encoder: Path | None,
        wire: RegistryWire,
        authorize: Callable[[str, float], str],
        lock_fd: int | None = None,
        prior_spool: TerminalSpool | None = None,
        admit_blob: Callable[[str], None] | None = None,
    ) -> None:
        """Open or resume under the caller's already held exclusive attempt lock."""
        self.directory = directory
        self.prepared = prepared
        self.clock = clock
        self.policy = policy
        self.encoder = encoder
        self.wire = wire
        self.authorize = authorize
        self.admit_blob = admit_blob
        self.prior_spool = prior_spool
        self.lock_fd = lock_fd
        self.tag = reference.rsplit(":", 1)[1]
        self.layers = {layer.blob.digest: layer for layer in prepared.layers}
        self.blobs = {blob.digest: blob for blob in prepared.descriptors}
        self.settled = True
        self.remote_cleanup = "not-needed"
        self.operation = "registry-reconciliation"
        if not 0 < policy.range_bytes <= MAX_RANGE_BYTES:
            message = "The proven GHCR range is outside the maintained bounds"
            raise ResumeError(message)
        self.identity: dict[str, Json] = {
            "schema": 1,
            "reference": reference,
            "repository": RESUMABLE_REPOSITORY_PATH.removeprefix("/v2/"),
            "descriptors": [blob.record() for blob in prepared.descriptors],
            "image": prepared.config_blob.digest,
            "manifest": {"digest": prepared.digest, "size": len(prepared.manifest)},
            "boot": boot,
            "started": clock.started,
            "finish": clock.finish,
            "range_bytes": policy.range_bytes,
            "ranged_commit": policy.ranged_commit,
            "upload_only": policy.upload_only,
        }
        if prior_spool is not None:
            self.identity["prior_checkpoint"] = prior_spool.checkpoint_digest
        if policy.require_absent:
            self.identity["require_absent"] = True
        expected_missing = policy.expected_missing
        if expected_missing is not None:
            if not expected_missing <= self.blobs.keys():
                message = "Timing proof names a descriptor outside this exact image"
                raise ResumeError(message)
            self.identity["expected_missing"] = [
                digest for digest in self.blobs if digest in expected_missing
            ]
        previous = _checkpoint(directory)
        self.reopened = previous is not None
        self.state: dict[str, Json] = (
            previous
            if previous is not None
            else {
                **self.identity,
                "missing": None,
                "budget": 0,
                "spent": 0,
                "verified_commits": [],
                "checked_layers": [],
                "spool": None,
                "active": None,
                "manifest_pending": False,
                "binding": None,
                "failure": None,
                "remote_cleanup": "not-needed",
            }
        )
        _discard_incomplete_updates(directory)
        self._validate()
        if not self.reopened:
            admit_capacity(directory, 0)
            if (directory / LAYER_SPOOL_NAME).exists():
                message = "An unowned layer spool is already present"
                raise ResumeError(message)
            self._save()

    @property
    def effects_possible(self) -> bool:
        """Report that a write may have reached the registry, not rollback."""
        return (
            self.state["active"] is not None
            or bool(self.state["verified_commits"])
            or self.state["manifest_pending"] is True
        )

    def matches(self, *, reference: str, image: str) -> bool:
        """Allow the Publisher to reject any discrepant immutable admission."""
        return (
            reference == self.identity["reference"] and image == self.identity["image"]
        )

    def _validate(self) -> None:
        if any(self.state.get(key) != value for key, value in self.identity.items()):
            message = "Private upload checkpoint belongs to a different attempt"
            raise ResumeError(message)
        if self.state["failure"] is not None:
            message = (
                "The one authorized attempt stopped; inspect its private checkpoint"
            )
            raise ResumeError(message)
        missing = self.state["missing"]
        budget = _number(self.state["budget"])
        spent = _number(self.state["spent"])
        if missing is None:
            if budget or spent or self.state["active"] is not None:
                message = "Private checkpoint has no initial byte admission"
                raise ResumeError(message)
        else:
            digests = [text(item) for item in sequence(missing)]
            if (
                len(set(digests)) != len(digests)
                or not set(digests) <= self.blobs.keys()
                or budget
                != sum(self.blobs[key].size for key in digests)
                + len(self.prepared.manifest)
                or spent > budget
            ):
                message = "Private checkpoint byte admission changed"
                raise ResumeError(message)
        if (
            not {text(item) for item in sequence(self.state["checked_layers"])}
            <= self.layers.keys()
        ):
            message = "Private checkpoint layer identity changed"
            raise ResumeError(message)
        if (
            not {text(item) for item in sequence(self.state["verified_commits"])}
            <= self.blobs.keys()
        ):
            message = "Private checkpoint committed blob identity changed"
            raise ResumeError(message)
        spool = self.state["spool"]
        if spool is not None and text(spool) not in self.layers:
            message = "Private checkpoint spool identity changed"
            raise ResumeError(message)
        if self.state["active"] is not None:
            self._active()
        self._validate_consumption(spent)

    def _validate_consumption(self, spent: int) -> None:
        commits = [text(key) for key in sequence(self.state["verified_commits"])]
        manifest_pending = self.state["manifest_pending"]
        if not isinstance(manifest_pending, bool) or len(set(commits)) != len(commits):
            message = "Private checkpoint has conflicting write dispositions"
            raise ResumeError(message)
        expected = sum(self.blobs[key].size for key in commits)
        if manifest_pending:
            expected += len(self.prepared.manifest)
        if self.state["active"] is not None:
            active, _, phase, offset = self._active()
            expected += _number(active["end"]) if phase.endswith("-pending") else offset
        if spent != expected:
            message = (
                "Private checkpoint does not account for all attempted request bytes"
            )
            raise ResumeError(message)

    def _save(self) -> None:
        # Match atomic_record's JSON encoding; leave room for replacement overlap.
        checkpoint_size = len(json.dumps(self.state, indent=2).encode()) + 1
        available = min(
            _MAX_CHECKPOINT,
            (METADATA_LIMIT - len(self.prepared.config) - len(self.prepared.manifest))
            // 2,
        )
        if checkpoint_size > available:
            message = "Private config, manifest and checkpoint exceed their byte cap"
            raise ResumeError(message)
        atomic_record(self.directory / _JOURNAL, self.state)

    def _save_active(self, active: dict[str, Json]) -> None:
        self.state["active"] = active
        self._save()

    def _active(self) -> tuple[dict[str, Json], Blob, str, int]:
        active = record(self.state["active"])
        digest = text(active["digest"])
        blob = self.blobs.get(digest)
        phase = text(active["phase"])
        offset = _number(active["offset"])
        if (
            blob is None
            or digest not in sequence(self.state["missing"])
            or digest in sequence(self.state["verified_commits"])
            or active["size"] != blob.size
            or offset > blob.size
            or phase not in {"opening", "open", "patch-pending", "commit-pending"}
        ):
            message = "Private checkpoint has an invalid active blob"
            raise ResumeError(message)
        if phase != "opening":
            _session(text(active["location"]))
            _number(active["minimum"])
        if (
            phase == "patch-pending"
            and not offset < _number(active["end"]) <= blob.size
        ):
            message = "Private checkpoint pending range is invalid"
            raise ResumeError(message)
        return active, blob, phase, offset

    def _request(  # noqa: PLR0913 - each body and its exact request metadata move together.
        self,
        method: str,
        target: str,
        *,
        operation: str,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
        settle: bool = False,
    ) -> Response:
        self.operation = operation
        timeout = self.clock.request_timeout(settle=settle)
        token = self._bearer(operation, REQUEST_SECONDS)
        timeout = min(timeout, self.clock.request_timeout(settle=settle))
        if settle:
            timeout -= _FINAL_CHECKPOINT_SECONDS
            if timeout <= 0:
                message = "No time remains for cancellation and checkpoint"
                raise ResumeError(message)
        return self._send(
            method, target, token=token, headers=headers, body=body, timeout=timeout
        )

    def _bearer(self, operation: str, timeout: float) -> str:
        try:
            token = self.authorize(operation, timeout)
        except WireError as error:
            self.settled = self.settled and error.settled
            raise
        if not _TOKEN.fullmatch(token):
            message = "Registry returned an unusable scoped bearer"
            raise ResumeError(message)
        return token

    def _send(  # noqa: PLR0913 - apply an already authorized request in its slot.
        self,
        method: str,
        target: str,
        *,
        token: str,
        headers: dict[str, str] | None,
        body: bytes,
        timeout: float,
    ) -> Response:
        try:
            response = self.wire.request(
                method=method,
                target=target,
                headers={"Authorization": "Bearer " + token, **(headers or {})},
                body=body,
                timeout=timeout,
            )
            if self.admit_blob is not None and response.status in {
                HTTPStatus.UNAUTHORIZED,
                HTTPStatus.FORBIDDEN,
            }:
                message = f"GHCR authorization refused (HTTP {response.status})"
                raise ResumeError(message)
            self.clock.check_settled()
        except WireError as error:
            self.settled = self.settled and error.settled
            raise
        return response

    def _write_work_end(self, timeout: float) -> float:
        while True:
            work_end = self.clock.write_work_end(timeout)
            self._bearer(self.operation, timeout)
            if self.clock.write_fits(
                work_end=work_end, timeout=timeout, checkpoint_pending=True
            ):
                return work_end

    def _charge(self, amount: int) -> None:
        spent = _number(self.state["spent"]) + amount
        if spent > _number(self.state["budget"]):
            message = "Exact missing-blob and manifest body budget exhausted"
            raise ResumeError(message)
        self.state["spent"] = spent

    def _head(self, blob: Blob) -> bool:
        response = self._request("HEAD", _BLOBS + blob.digest, operation="blob-head")
        if response.status == HTTPStatus.NOT_FOUND:
            return False
        if (
            response.status != HTTPStatus.OK
            or response.headers.get("docker-content-digest") != blob.digest
            or response.headers.get("content-length") != str(blob.size)
        ):
            message = f"Unverified blob HEAD digest or length (HTTP {response.status})"
            raise ResumeError(message)
        return True

    def _manifest(self, reference: str, *, exact: bool = True) -> bool:
        response = self._request(
            method="GET",
            target=_MANIFESTS + reference,
            operation="manifest-read",
            headers={"Accept": _MANIFEST_ACCEPT},
        )
        if response.status == HTTPStatus.NOT_FOUND:
            return False
        digest = response.headers.get("docker-content-digest", "")
        if (
            response.status != HTTPStatus.OK
            or not _DIGEST.fullmatch(digest)
            or not response.body
        ):
            message = f"Unverified immutable manifest read (HTTP {response.status})"
            raise ResumeError(message)
        if exact and (
            digest != self.prepared.digest or response.body != self.prepared.manifest
        ):
            message = "Immutable tag or digest reference contains a different manifest"
            raise ResumeError(message)
        if (
            not exact
            and digest != "sha256:" + hashlib.sha256(response.body).hexdigest()
        ):
            message = "The other immutable tag's returned manifest digest disagrees"
            raise ResumeError(message)
        return True

    def _ack(
        self,
        active: dict[str, Json],
        response: Response,
        end: int,
        *,
        expected_status: HTTPStatus = HTTPStatus.ACCEPTED,
        drain_failure: TransferDiagnostics | None = None,
    ) -> None:
        if response.status != expected_status:
            message = f"GHCR did not prove the sent range (HTTP {response.status})"
            raise ResumeError(message)
        # end is exclusive locally. GHCR's cumulative Range uses an inclusive end.
        if response.headers.get("range") != f"0-{end - 1}":
            message = "GHCR did not prove the exact cumulative acknowledged range"
            raise ResumeError(message)
        location, identity = _session(response.headers.get("location", ""))
        _, previous = _session(text(active["location"]))
        if identity != previous:
            message = "GHCR acknowledgment changed the upload session"
            raise ResumeError(message)
        active.update(phase="open", offset=end, location=location, end=None)
        if drain_failure is not None:
            self.state["recovered_range"] = {
                **drain_failure.record(),
                "next_offset": end,
            }
        self._save_active(active)

    def _open(self, blob: Blob) -> None:
        self.clock.request_timeout()
        active: dict[str, Json] = {
            "digest": blob.digest,
            "size": blob.size,
            "offset": 0,
            "phase": "opening",
        }
        self.state["active"] = active
        self._save()
        response = self._request(
            method="POST",
            target=_UPLOADS,
            operation="session-open",
            headers={"Content-Length": "0"},
        )
        if response.status != HTTPStatus.ACCEPTED:
            message = f"GHCR did not open an upload session (HTTP {response.status})"
            raise ResumeError(message)
        location, _ = _session(response.headers.get("location", ""))
        raw_minimum = response.headers.get("oci-chunk-min-length", "0")
        if not re.fullmatch(r"[0-9]{1,9}", raw_minimum):
            message = "GHCR advertised an invalid upload range minimum"
            raise ResumeError(message)
        minimum = int(raw_minimum)
        if response.headers.get("range") != "0-0" or minimum > self.policy.range_bytes:
            message = "GHCR session origin or advertised range is incompatible"
            raise ResumeError(message)
        remainder = blob.size % self.policy.range_bytes or self.policy.range_bytes
        if not self.policy.ranged_commit and min(blob.size, remainder) < minimum:
            message = (
                "The final complete PATCH would be below GHCR's advertised minimum"
            )
            raise ResumeError(message)
        active.update(location=location, phase="open", minimum=minimum)
        self._save_active(active)

    def _reconcile_patch(self, active: dict[str, Json], end: int) -> None:
        if not self.policy.status_read or not self.settled or end == 1:
            message = "No independent proof of the complete pending GHCR range"
            raise ResumeError(message)
        response = self._request(
            "GET", text(active["location"]), operation="session-status"
        )
        self._ack(
            active=active,
            response=response,
            end=end,
            expected_status=HTTPStatus.NO_CONTENT,
        )

    def _patch(self, active: dict[str, Json], start: int, body: bytes) -> None:
        self.operation = "range-patch"
        end = start + len(body)
        if len(body) < _number(active["minimum"]):
            message = "Next complete range does not meet GHCR's advertised minimum"
            raise ResumeError(message)
        work_end = self._write_work_end(REQUEST_SECONDS)
        self._charge(len(body))
        active.update(phase="patch-pending", end=end)
        self._save_active(active)
        token = self._bearer(self.operation, REQUEST_SECONDS)
        if not self.clock.write_fits(
            work_end=work_end, timeout=REQUEST_SECONDS, checkpoint_pending=False
        ):
            message = "No full GHCR range request fits after checkpointing"
            raise ResumeError(message)
        try:
            response = self._send(
                method="PATCH",
                target=text(active["location"]),
                token=token,
                headers=_range_headers(start, body),
                body=body,
                timeout=REQUEST_SECONDS,
            )
            self._ack(active, response, end)
        except (WireError, ResumeError) as original:
            if (
                isinstance(original, WireError)
                and self.settled
                and original.ack_candidate is not None
                and original.diagnostics is not None
            ):
                try:
                    self.clock.check_settled()
                    self._ack(
                        active,
                        original.ack_candidate,
                        end,
                        drain_failure=original.diagnostics,
                    )
                except (WireError, ResumeError):
                    pass
                else:
                    return
            try:
                self._reconcile_patch(active, end)
            except (WireError, ResumeError):
                self.operation = "range-patch"
                raise original from None

    def _verified(self, blob: Blob) -> None:
        commits = sequence(self.state["verified_commits"])
        commits.append(blob.digest)
        self.state["verified_commits"] = commits
        self.state["active"] = None
        self._save()

    def _commit(self, active: dict[str, Json], blob: Blob, tail: bytes) -> None:
        self.operation = "blob-commit"
        start = _number(active["offset"])
        location = text(active["location"])
        join = "&" if "?" in location else "?"
        timeout = REQUEST_SECONDS if tail else EMPTY_COMMIT_SECONDS
        work_end = self._write_work_end(timeout)
        self._charge(len(tail))
        active.update(phase="commit-pending", end=start + len(tail))
        self._save_active(active)
        token = self._bearer(self.operation, timeout)
        if not self.clock.write_fits(
            work_end=work_end, timeout=timeout, checkpoint_pending=False
        ):
            message = "No full GHCR commit request fits after checkpointing"
            raise ResumeError(message)
        original: ResumeError | WireError | None = None
        try:
            response = self._send(
                method="PUT",
                target=location + join + "digest=" + blob.digest,
                token=token,
                headers=_range_headers(start, tail)
                if tail
                else {"Content-Length": "0"},
                body=tail,
                timeout=timeout,
            )
            if response.status != HTTPStatus.CREATED:
                message = (
                    f"GHCR did not acknowledge blob commit (HTTP {response.status})"
                )
                original = ResumeError(message)
        except WireError as error:
            original = error
        if self.settled:
            try:
                if self._head(blob):
                    self._verified(blob)
                    return
            except (ResumeError, WireError):
                if original is None:
                    raise
        self.operation = "blob-commit"
        if original is not None:
            raise original from None
        message = "GHCR did not prove the exact committed blob"
        raise ResumeError(message)

    def _recover(self) -> None:
        if self.state["active"] is None:
            return
        active, blob, phase, _ = self._active()
        if phase == "opening":
            message = "Prior GHCR session creation is uncertain; will not open another"
            raise ResumeError(message)
        if phase == "patch-pending":
            self._reconcile_patch(active, _number(active["end"]))
        if phase == "commit-pending":
            if not self._head(blob):
                message = "Prior whole-blob commit is unverified; will not commit again"
                raise ResumeError(message)
            self._verified(blob)

    def _upload(self, blob: Blob, source: BinaryIO) -> None:
        if (
            self.policy.expected_missing is not None
            and self.state["active"] is None
            and self._head(blob)
        ):
            raise ResumeError(_NO_LONGER_ABSENT)
        if self.state["active"] is None:
            self._open(blob)
        active, current, phase, offset = self._active()
        if current != blob or phase != "open":
            message = "Cannot send against a different or uncertain GHCR session"
            raise ResumeError(message)
        source.seek(offset)
        file_before = (
            os.fstat(source.fileno()) if not isinstance(source, io.BytesIO) else None
        )
        while blob.size - offset > 0:
            count = min(self.policy.range_bytes, blob.size - offset)
            body = source.read(count)
            if len(body) != count:
                message = "The verified local blob ended before its exact length"
                raise ResumeError(message)
            if file_before is not None:
                observed_file = os.fstat(source.fileno())
                if (
                    file_before.st_size != observed_file.st_size
                    or file_before.st_mtime_ns != observed_file.st_mtime_ns
                    or file_before.st_ctime_ns != observed_file.st_ctime_ns
                ):
                    message = "The verified seekable spool changed while uploading"
                    raise ResumeError(message)
            if self.policy.ranged_commit and offset + count == blob.size:
                self._commit(active, blob, body)
                return
            self._patch(active, offset, body)
            offset += count
        self._commit(active, blob, b"")

    def _local_work(self) -> None:
        self.clock.check_settled()

    def _stage(self, layer: LayerInput) -> BinaryIO:
        if self.prior_spool is not None:
            return verify_layer(
                directory=self.prior_spool.directory,
                layer=layer,
                check=self._local_work,
            )
        spool = self.state["spool"]
        if spool != layer.blob.digest:
            if spool is not None:
                self._discard_unused_spool()
            admit_capacity(self.directory, layer.blob.size)
            self.state["spool"] = layer.blob.digest
            self._save()
        return prepare_layer(
            directory=self.directory,
            layer=layer,
            encoder=self.encoder,
            check=self._local_work,
            lock_fd=self.lock_fd,
        )

    def _retire(self, stream: BinaryIO) -> None:
        if self.prior_spool is not None:
            return
        retire_layer(self.directory, stream)
        self.state["spool"] = None
        self._save()

    def _missing(self) -> list[Blob]:
        absent = [blob for blob in self.blobs.values() if not self._head(blob)]
        if self.policy.upload_only is not None and any(
            blob.digest != self.policy.upload_only for blob in absent
        ):
            message = (
                "Previously committed stock descriptor is missing; no upload allowed"
            )
            raise ResumeError(message)
        prior = self.state["missing"]
        if prior is None:
            if (
                self.policy.expected_missing is not None
                and self.policy.expected_missing != {blob.digest for blob in absent}
            ):
                message = "Fresh missing descriptors differ from the timing proof"
                raise ResumeError(message)
            self.state["missing"] = [blob.digest for blob in absent]
            self.state["budget"] = sum(blob.size for blob in absent) + len(
                self.prepared.manifest
            )
            self._save()
        elif any(
            blob.digest not in sequence(prior)
            or blob.digest in sequence(self.state["verified_commits"])
            for blob in absent
        ):
            message = "A previously reused or verified GHCR blob no longer matches"
            raise ResumeError(message)
        return absent

    def _upload_missing(self, absent: list[Blob], fresh: Callable[[], None]) -> None:
        # Admit known capacity before any missing blob can enter a session.
        pending = [
            self.layers[blob.digest] for blob in absent if blob.digest in self.layers
        ]
        checked = sequence(self.state["checked_layers"])
        unchecked = [layer for layer in pending if layer.blob.digest not in checked]
        if unchecked and self.prior_spool is None:
            existing = self.directory / LAYER_SPOOL_NAME
            used = (
                existing.stat().st_size
                if self.state["spool"] is not None and existing.is_file()
                else 0
            )
            admit_capacity(
                self.directory,
                max(0, max(layer.blob.size for layer in unchecked) - used),
            )
        if self.admit_blob is not None:
            if pending and self.encoder is None:
                message = "Missing layers require the approved exact GHCR encoder"
                raise ResumeError(message)
            self._send_missing(absent, fresh)
            return
        # For the historical 43.1 route, verify the missing layer before sending.
        if not unchecked:
            if absent:
                self._recheck_missing(absent)
            self._send_missing(absent, fresh)
            return
        for layer in unchecked[:-1]:
            with self._stage(layer) as stream:
                checked.append(layer.blob.digest)
                self.state["checked_layers"] = checked
                self._save()
                self._retire(stream)
        layer = unchecked[-1]
        with self._stage(layer) as stream:
            checked.append(layer.blob.digest)
            self.state["checked_layers"] = checked
            self._save()
            fresh()
            if self.policy.require_absent and (
                self._manifest(self.tag)
                or self._manifest(self.prepared.digest)
                or not self._missing()
            ):
                raise ResumeError(_NO_LONGER_ABSENT)
            self._recheck_missing(absent)
            self._upload(layer.blob, stream)
            self._retire(stream)
        self._send_missing([blob for blob in absent if blob != layer.blob], fresh)

    def _recheck_missing(self, absent: list[Blob]) -> None:
        if self.policy.expected_missing is not None and (
            self._manifest(self.tag)
            or self._manifest(self.prepared.digest)
            or self._missing() != absent
        ):
            raise ResumeError(_NO_LONGER_ABSENT)

    def _send_missing(self, absent: list[Blob], fresh: Callable[[], None]) -> None:
        if self.state["active"] is not None:
            _, current, _, _ = self._active()
            if current not in absent:
                message = (
                    "An active upload unexpectedly acquired a committed target blob"
                )
                raise ResumeError(message)
            absent = [current, *(blob for blob in absent if blob != current)]
        for index, blob in enumerate(absent):
            layer = self.layers.get(blob.digest)
            with (
                io.BytesIO(self.prepared.config)
                if layer is None
                else self._stage(layer)
            ) as stream:
                fresh()
                if self.admit_blob is not None:
                    self._recheck_missing(absent[index:])
                    self.operation = "blob-admission"
                    self.admit_blob(blob.digest)
                self._upload(blob, stream)
                if layer is not None:
                    self._retire(stream)

    def _bind(self, fresh: Callable[[], None]) -> Binding:
        reference, digest = self.tag, self.prepared.digest
        if not all(self._head(blob) for blob in self.blobs.values()):
            message = "Not all exact descriptors are committed before manifest binding"
            raise ResumeError(message)
        fresh()
        existing = self._manifest(reference)
        if not existing and self.state["binding"] is not None:
            message = "The previously bound immutable tag disappeared"
            raise ResumeError(message)
        original: ResumeError | WireError | None = None
        if not existing and self.state["manifest_pending"] is not True:
            self.clock.request_timeout()
            self._charge(len(self.prepared.manifest))
            self.state["manifest_pending"] = True
            self._save()
            try:
                response = self._request(
                    method="PUT",
                    target=_MANIFESTS + reference,
                    operation="manifest-put",
                    headers={"Content-Type": _SCHEMA2},
                    body=self.prepared.manifest,
                )
                if response.status != HTTPStatus.CREATED:
                    message = f"Unconfirmed manifest PUT (HTTP {response.status})"
                    original = ResumeError(message)
            except WireError as error:
                original = error
        try:
            if self.settled and self._manifest(reference) and self._manifest(digest):
                reused = self.state["manifest_pending"] is not True
                self.state["binding"] = {"digest": digest, "reused": reused}
                self._save()
                return Binding(digest, reused)
        except (ResumeError, WireError):
            if original is None:
                raise
        if original is not None:
            self.operation = "manifest-put"
            raise original from None
        message = (
            "Exact tag and digest readback is absent; the write will not be replayed"
        )
        raise ResumeError(message)

    def publish(self, *, fresh: Callable[[], None]) -> Binding:
        """Reconcile, upload only exact missing bytes, then verify immutable binding."""
        try:
            return self._publish(fresh)
        except (
            ResumeError,
            WireError,
            OSError,
            ValueError,
            KeyboardInterrupt,
        ) as error:
            self.stop(error)
            raise

    def _publish(self, fresh: Callable[[], None]) -> Binding:
        projected = self.policy.expected_missing is not None
        if not self.policy.require_absent and not projected:
            self._manifest(STOCK_44.reference.rsplit(":", 1)[1], exact=False)
        existing = self._manifest(self.tag)
        digest_exists = (self.prior_spool is not None or projected) and self._manifest(
            self.prepared.digest
        )
        if projected and existing != digest_exists:
            message = "The exact tag and digest references do not agree"
            raise ResumeError(message)
        self._recover()
        missing = self._missing()
        if self.policy.require_absent and (existing or digest_exists or not missing):
            raise ResumeError(_NO_LONGER_ABSENT)
        if (existing or digest_exists) and missing:
            message = "Existing exact manifest has a missing target blob"
            raise ResumeError(message)
        if not existing and self.state["manifest_pending"] is not True:
            self._upload_missing(missing, fresh)
        if self.state["spool"] is not None:
            self._discard_unused_spool()
        return self._bind(fresh)

    def _discard_unused_spool(self) -> None:
        if self.state["active"] is not None:
            message = "Cannot retire a layer spool with unsettled upload state"
            raise ResumeError(message)
        try:
            stream = verify_layer(
                directory=self.directory,
                layer=self.layers[text(self.state["spool"])],
                check=self._local_work,
            )
        except FileNotFoundError:
            # A previous client can die between unlink and clearing its checkpoint.
            self.state["spool"] = None
            self._save()
        else:
            with stream:
                self._retire(stream)

    def stop(self, error: BaseException) -> None:
        """Record the original failure, client settlement and remote cleanup."""
        if self.state["failure"] is not None:
            return
        if isinstance(error, WireError):
            self.settled = self.settled and error.settled
        if isinstance(error, SpoolUnsettledError):
            self.settled = False
        detail = (
            str(error)
            if isinstance(error, (ResumeError, WireError))
            else type(error).__name__
        )
        if isinstance(error, SpoolUnsettledError):
            detail = str(error)
        failure: dict[str, Json] = {
            "operation": self.operation,
            "detail": detail,
            "client_cleanup_complete": self.settled,
        }
        if isinstance(error, WireError) and error.diagnostics is not None:
            failure["transfer"] = error.diagnostics.record()
        self.state.update(
            failure=failure,
            remote_cleanup="unknown"
            if self.state["active"] is not None
            else "not-needed",
        )
        self.remote_cleanup = text(self.state["remote_cleanup"])
        self._save()
        self.remote_cleanup = self._cancel()
        self.state["remote_cleanup"] = self.remote_cleanup
        failure["client_cleanup_complete"] = self.settled
        self._save()

    def _cancel(self) -> str:
        if self.state["active"] is None:
            return "not-needed"
        active, _, phase, _ = self._active()
        if (
            not self.policy.cancel
            or not self.settled
            or phase in {"opening", "commit-pending"}
        ):
            return "unknown"
        try:
            response = self._request(
                "DELETE",
                text(active["location"]),
                operation="session-cancel",
                settle=True,
            )
        except (ResumeError, WireError):
            return "unknown"
        return "confirmed" if response.status == HTTPStatus.NO_CONTENT else "unknown"


def _range_headers(start: int, body: bytes) -> dict[str, str]:
    return {
        "Content-Type": "application/octet-stream",
        "Content-Length": str(len(body)),
        "Content-Range": f"{start}-{start + len(body) - 1}",
    }
