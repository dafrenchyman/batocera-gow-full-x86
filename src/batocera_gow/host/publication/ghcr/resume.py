"""One exact, non-replaying GHCR upload and spool lifecycle."""

import io
import os
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import BinaryIO

from batocera_gow.host.publication.ghcr.admission import (
    ABSENCE_CHANGED,
    MissingDescriptors,
)
from batocera_gow.host.publication.ghcr.binding import bind_manifest
from batocera_gow.host.publication.ghcr.checkpoint import Checkpoint
from batocera_gow.host.publication.ghcr.clock import (
    EMPTY_COMMIT_SECONDS,
    REQUEST_SECONDS,
    RunClock,
)
from batocera_gow.host.publication.ghcr.inputs import (
    LAYER_SPOOL_NAME,
    STOCK_44,
    Blob,
    LayerInput,
    PreparedBase,
)
from batocera_gow.host.publication.ghcr.protocol import (
    MAX_RANGE_BYTES,
    Binding,
    ResumeError,
    TerminalSpool,
    UploadPolicy,
    checkpoint_number,
    opened_session,
    range_headers,
)
from batocera_gow.host.publication.ghcr.registry import RegistryReader
from batocera_gow.host.publication.ghcr.responses import (
    RegistryWire,
    WireError,
)
from batocera_gow.host.publication.ghcr.spool import SpoolUnsettledError, admit_capacity
from batocera_gow.host.publication.ghcr.staging import AttemptSpool
from batocera_gow.host.publication.ghcr.targets import RESUMABLE_REPOSITORY_PATH
from batocera_gow.host.remote_payload.json_data import Json, sequence, text


class ResumeAttempt:
    """Own protocol transitions, staged bytes and the one attempt lifetime."""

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
        repository_path: str = RESUMABLE_REPOSITORY_PATH,
        open_encoded: Callable[[LayerInput], BinaryIO] | None = None,
    ) -> None:
        """Open or resume under the caller's already held exclusive attempt lock."""
        self.directory = directory
        self.prepared = prepared
        self.clock = clock
        self.policy = policy
        self.encoder = encoder
        self.admit_blob = admit_blob
        self.prior_spool = prior_spool
        self.open_encoded = open_encoded
        self.tag = reference.rsplit(":", 1)[1]
        self.layers = {layer.blob.digest: layer for layer in prepared.layers}
        self.blobs = {blob.digest: blob for blob in prepared.descriptors}
        self.registry = RegistryReader(
            prepared=prepared,
            clock=clock,
            wire=wire,
            authorize=authorize,
            admit_blob=admit_blob,
            repository_path=repository_path,
        )
        self.remote_cleanup = "not-needed"
        if not 0 < policy.range_bytes <= MAX_RANGE_BYTES:
            message = "The proven GHCR range is outside the maintained bounds"
            raise ResumeError(message)
        self.identity: dict[str, Json] = {
            "schema": 1,
            "reference": reference,
            "repository": repository_path.removeprefix("/v2/"),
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
        self.checkpoint = Checkpoint(
            directory=directory,
            identity=self.identity,
            prepared=prepared,
            blobs=self.blobs,
            layers=self.layers,
        )
        self.spool = AttemptSpool(
            directory=directory,
            checkpoint=self.checkpoint,
            clock=clock,
            encoder=encoder,
            lock_fd=lock_fd,
            prior_spool=prior_spool,
        )
        self.admission = MissingDescriptors(
            checkpoint=self.checkpoint,
            registry=self.registry,
            policy=policy,
            tag=self.tag,
        )
        if not self.checkpoint.reopened:
            admit_capacity(directory, 0)
            if (directory / LAYER_SPOOL_NAME).exists():
                message = "An unowned layer spool is already present"
                raise ResumeError(message)
            self.checkpoint.save()

    @property
    def effects_possible(self) -> bool:
        """Report that a write may have reached the registry, not rollback."""
        return (
            self.checkpoint.data["active"] is not None
            or bool(self.checkpoint.data["verified_commits"])
            or self.checkpoint.data["manifest_pending"] is True
        )

    def matches(self, *, reference: str, image: str) -> bool:
        """Allow the Publisher to reject any discrepant immutable admission."""
        return (
            reference == self.identity["reference"] and image == self.identity["image"]
        )

    def _open(self, blob: Blob) -> None:
        self.clock.request_timeout()
        active: dict[str, Json] = {
            "digest": blob.digest,
            "size": blob.size,
            "offset": 0,
            "phase": "opening",
        }
        self.checkpoint.data["active"] = active
        self.checkpoint.save()
        response = self.registry.request(
            method="POST",
            target=self.registry.repository_path + "/blobs/uploads/",
            operation="session-open",
            headers={"Content-Length": "0"},
        )
        location, minimum = opened_session(
            response=response,
            size=blob.size,
            policy=self.policy,
            repository_path=self.registry.repository_path,
        )
        active.update(location=location, phase="open", minimum=minimum)
        self.checkpoint.save_active(active)

    def _reconcile_patch(self, active: dict[str, Json], end: int) -> None:
        if not self.policy.status_read or not self.registry.settled or end == 1:
            message = "No independent proof of the complete pending GHCR range"
            raise ResumeError(message)
        response = self.registry.request(
            "GET", text(active["location"]), operation="session-status"
        )
        self.checkpoint.acknowledge(
            active=active,
            response=response,
            end=end,
            expected_status=HTTPStatus.NO_CONTENT,
        )

    def _patch(self, active: dict[str, Json], start: int, body: bytes) -> None:
        self.registry.operation = "range-patch"
        end = start + len(body)
        if len(body) < checkpoint_number(active["minimum"]):
            message = "Next complete range does not meet GHCR's advertised minimum"
            raise ResumeError(message)
        work_end = self.registry.write_work_end(REQUEST_SECONDS)
        self.checkpoint.charge(len(body))
        active.update(phase="patch-pending", end=end)
        self.checkpoint.save_active(active)
        token = self.registry.bearer(self.registry.operation, REQUEST_SECONDS)
        if not self.clock.write_fits(
            work_end=work_end, timeout=REQUEST_SECONDS, checkpoint_pending=False
        ):
            message = "No full GHCR range request fits after checkpointing"
            raise ResumeError(message)
        try:
            response = self.registry.send(
                method="PATCH",
                target=text(active["location"]),
                token=token,
                headers=range_headers(start, body),
                body=body,
                timeout=REQUEST_SECONDS,
            )
            self.checkpoint.acknowledge(active=active, response=response, end=end)
        except (WireError, ResumeError) as original:
            if (
                isinstance(original, WireError)
                and self.registry.settled
                and original.ack_candidate is not None
                and original.diagnostics is not None
            ):
                try:
                    self.clock.check_settled()
                    self.checkpoint.acknowledge(
                        active=active,
                        response=original.ack_candidate,
                        end=end,
                        drain_failure=original.diagnostics,
                    )
                except (WireError, ResumeError):
                    pass
                else:
                    return
            try:
                self._reconcile_patch(active, end)
            except (WireError, ResumeError):
                self.registry.operation = "range-patch"
                raise original from None

    def _commit(self, active: dict[str, Json], blob: Blob, tail: bytes) -> None:
        self.registry.operation = "blob-commit"
        start = checkpoint_number(active["offset"])
        location = text(active["location"])
        join = "&" if "?" in location else "?"
        timeout = REQUEST_SECONDS if tail else EMPTY_COMMIT_SECONDS
        work_end = self.registry.write_work_end(timeout)
        self.checkpoint.charge(len(tail))
        active.update(phase="commit-pending", end=start + len(tail))
        self.checkpoint.save_active(active)
        token = self.registry.bearer(self.registry.operation, timeout)
        if not self.clock.write_fits(
            work_end=work_end, timeout=timeout, checkpoint_pending=False
        ):
            message = "No full GHCR commit request fits after checkpointing"
            raise ResumeError(message)
        original: ResumeError | WireError | None = None
        try:
            response = self.registry.send(
                method="PUT",
                target=location + join + "digest=" + blob.digest,
                token=token,
                headers=range_headers(start, tail) if tail else {"Content-Length": "0"},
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
        if self.registry.settled:
            try:
                if self.registry.head(blob):
                    self.checkpoint.verified(blob)
                    return
            except (ResumeError, WireError):
                if original is None:
                    raise
        self.registry.operation = "blob-commit"
        if original is not None:
            raise original from None
        message = "GHCR did not prove the exact committed blob"
        raise ResumeError(message)

    def _recover(self) -> None:
        if self.checkpoint.data["active"] is None:
            return
        active, blob, phase, _ = self.checkpoint.active()
        if phase == "opening":
            message = "Prior GHCR session creation is uncertain; will not open another"
            raise ResumeError(message)
        if phase == "patch-pending":
            self._reconcile_patch(active, checkpoint_number(active["end"]))
        if phase == "commit-pending":
            if not self.registry.head(blob):
                message = "Prior whole-blob commit is unverified; will not commit again"
                raise ResumeError(message)
            self.checkpoint.verified(blob)

    def _upload(self, blob: Blob, source: BinaryIO) -> None:
        if (
            self.policy.expected_missing is not None
            and self.checkpoint.data["active"] is None
            and self.registry.head(blob)
        ):
            raise ResumeError(ABSENCE_CHANGED)
        if self.checkpoint.data["active"] is None:
            self._open(blob)
        active, current, phase, offset = self.checkpoint.active()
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

    def _upload_missing(self, absent: list[Blob], fresh: Callable[[], None]) -> None:
        if self.open_encoded is not None:
            self._send_missing(absent, fresh)
            return
        # Admit known capacity before any missing blob can enter a session.
        pending = [
            self.layers[blob.digest] for blob in absent if blob.digest in self.layers
        ]
        checked = sequence(self.checkpoint.data["checked_layers"])
        unchecked = [layer for layer in pending if layer.blob.digest not in checked]
        if unchecked and self.prior_spool is None:
            existing = self.directory / LAYER_SPOOL_NAME
            used = (
                existing.stat().st_size
                if self.checkpoint.data["spool"] is not None and existing.is_file()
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
                self.admission.recheck(absent)
            self._send_missing(absent, fresh)
            return
        for layer in unchecked[:-1]:
            with self.spool.stage(layer) as stream:
                checked.append(layer.blob.digest)
                self.checkpoint.data["checked_layers"] = checked
                self.checkpoint.save()
                self.spool.retire(stream)
        layer = unchecked[-1]
        with self.spool.stage(layer) as stream:
            checked.append(layer.blob.digest)
            self.checkpoint.data["checked_layers"] = checked
            self.checkpoint.save()
            fresh()
            if self.policy.require_absent and (
                self.registry.manifest(self.tag)
                or self.registry.manifest(self.prepared.digest)
                or not self.admission.missing()
            ):
                raise ResumeError(ABSENCE_CHANGED)
            self.admission.recheck(absent)
            self._upload(layer.blob, stream)
            self.spool.retire(stream)
        self._send_missing([blob for blob in absent if blob != layer.blob], fresh)

    def _send_missing(self, absent: list[Blob], fresh: Callable[[], None]) -> None:
        if self.checkpoint.data["active"] is not None:
            _, current, _, _ = self.checkpoint.active()
            if current not in absent:
                message = (
                    "An active upload unexpectedly acquired a committed target blob"
                )
                raise ResumeError(message)
            absent = [current, *(blob for blob in absent if blob != current)]
        for index, blob in enumerate(absent):
            with self._open_blob(blob) as stream:
                fresh()
                if self.admit_blob is not None:
                    self.admission.recheck(absent[index:])
                    self.registry.operation = "blob-admission"
                    self.admit_blob(blob.digest)
                self._upload(blob, stream)
                if blob.digest in self.layers and self.open_encoded is None:
                    self.spool.retire(stream)

    def _open_blob(self, blob: Blob) -> BinaryIO:
        layer = self.layers.get(blob.digest)
        if layer is None:
            return io.BytesIO(self.prepared.config)
        open_layer = self.open_encoded or self.spool.stage
        return open_layer(layer)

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
        if (
            self.registry.repository_path == RESUMABLE_REPOSITORY_PATH
            and not self.policy.require_absent
            and not projected
        ):
            self.registry.manifest(STOCK_44.reference.rsplit(":", 1)[1], exact=False)
        existing = self.registry.manifest(self.tag)
        digest_exists = (
            self.prior_spool is not None or projected
        ) and self.registry.manifest(self.prepared.digest)
        if projected and existing != digest_exists:
            message = "The exact tag and digest references do not agree"
            raise ResumeError(message)
        self._recover()
        missing = self.admission.missing()
        if self.policy.require_absent and (existing or digest_exists or not missing):
            raise ResumeError(ABSENCE_CHANGED)
        if (existing or digest_exists) and missing:
            message = "Existing exact manifest has a missing target blob"
            raise ResumeError(message)
        if not existing and self.checkpoint.data["manifest_pending"] is not True:
            self._upload_missing(missing, fresh)
        if self.checkpoint.data["spool"] is not None:
            self.spool.discard_unused_spool()
        return bind_manifest(
            checkpoint=self.checkpoint,
            registry=self.registry,
            tag=self.tag,
            fresh=fresh,
        )

    def stop(self, error: BaseException) -> None:
        """Record the original failure, client settlement and remote cleanup."""
        if self.checkpoint.data["failure"] is not None:
            return
        if isinstance(error, WireError):
            self.registry.settled = self.registry.settled and error.settled
        if isinstance(error, SpoolUnsettledError):
            self.registry.settled = False
        detail = (
            str(error)
            if isinstance(error, (ResumeError, WireError))
            else type(error).__name__
        )
        if isinstance(error, SpoolUnsettledError):
            detail = str(error)
        failure: dict[str, Json] = {
            "operation": self.registry.operation,
            "detail": detail,
            "client_cleanup_complete": self.registry.settled,
        }
        if isinstance(error, WireError) and error.diagnostics is not None:
            failure["transfer"] = error.diagnostics.record()
        self.checkpoint.data.update(
            failure=failure,
            remote_cleanup="unknown"
            if self.checkpoint.data["active"] is not None
            else "not-needed",
        )
        self.remote_cleanup = text(self.checkpoint.data["remote_cleanup"])
        self.checkpoint.save()
        self.remote_cleanup = self._cancel()
        self.checkpoint.data["remote_cleanup"] = self.remote_cleanup
        failure["client_cleanup_complete"] = self.registry.settled
        self.checkpoint.save()

    def _cancel(self) -> str:
        if self.checkpoint.data["active"] is None:
            return "not-needed"
        active, _, phase, _ = self.checkpoint.active()
        if (
            not self.policy.cancel
            or not self.registry.settled
            or phase in {"opening", "commit-pending"}
        ):
            return "unknown"
        return self.registry.cancel(text(active["location"]))
