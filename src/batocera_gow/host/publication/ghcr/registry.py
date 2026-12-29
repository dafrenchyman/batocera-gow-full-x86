"""Authenticated registry observations on the original attempt clock."""

import hashlib
import re
from collections.abc import Callable
from http import HTTPStatus

from batocera_gow.host.publication.ghcr.clock import REQUEST_SECONDS, RunClock
from batocera_gow.host.publication.ghcr.inputs import (
    MANIFEST_MEDIA_TYPE,
    Blob,
    PreparedBase,
)
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import (
    RegistryWire,
    Response,
    WireError,
)
from batocera_gow.host.publication.ghcr.targets import RESUMABLE_REPOSITORY_PATH

_SCHEMA2 = MANIFEST_MEDIA_TYPE
_MANIFEST_ACCEPT = (
    f"{_SCHEMA2}, application/vnd.oci.image.manifest.v1+json, "
    "application/vnd.docker.distribution.manifest.list.v2+json, "
    "application/vnd.oci.image.index.v1+json"
)
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_TOKEN = re.compile(r"[A-Za-z0-9._~+/=-]+")
_FINAL_CHECKPOINT_SECONDS = 1


class RegistryReader:
    """Own authorization, request settlement and exact remote observations."""

    def __init__(  # noqa: PLR0913 - one exact registry read/write scope.
        self,
        *,
        prepared: PreparedBase,
        clock: RunClock,
        wire: RegistryWire,
        authorize: Callable[[str, float], str],
        admit_blob: Callable[[str], None] | None,
        repository_path: str = RESUMABLE_REPOSITORY_PATH,
    ) -> None:
        """Borrow one attempt's inputs and transport without extending its clock."""
        self.prepared = prepared
        self.clock = clock
        self.wire = wire
        self.authorize = authorize
        self.admit_blob = admit_blob
        self.repository_path = repository_path
        self.settled = True
        self.operation = "registry-reconciliation"

    def request(  # noqa: PLR0913 - each body and its exact request metadata move together.
        self,
        method: str,
        target: str,
        *,
        operation: str,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
        settle: bool = False,
    ) -> Response:
        """Authorize and send one bounded observation or settlement request."""
        self.operation = operation
        timeout = self.clock.request_timeout(settle=settle)
        token = self.bearer(operation, REQUEST_SECONDS)
        timeout = min(timeout, self.clock.request_timeout(settle=settle))
        if settle:
            timeout -= _FINAL_CHECKPOINT_SECONDS
            if timeout <= 0:
                message = "No time remains for cancellation and checkpoint"
                raise ResumeError(message)
        return self.send(
            method, target, token=token, headers=headers, body=body, timeout=timeout
        )

    def bearer(self, operation: str, timeout: float) -> str:
        """Require a usable scoped bearer and preserve transport settlement."""
        try:
            token = self.authorize(operation, timeout)
        except WireError as error:
            self.settled = self.settled and error.settled
            raise
        if not _TOKEN.fullmatch(token):
            message = "Registry returned an unusable scoped bearer"
            raise ResumeError(message)
        return token

    def send(  # noqa: PLR0913 - apply an already authorized request in its slot.
        self,
        method: str,
        target: str,
        *,
        token: str,
        headers: dict[str, str] | None,
        body: bytes,
        timeout: float,
    ) -> Response:
        """Send with the existing bearer and observe original-clock settlement."""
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

    def write_work_end(self, timeout: float) -> float:
        """Reserve a complete original-clock write slot before charging bytes."""
        while True:
            work_end = self.clock.write_work_end(timeout)
            self.bearer(self.operation, timeout)
            if self.clock.write_fits(
                work_end=work_end, timeout=timeout, checkpoint_pending=True
            ):
                return work_end

    def head(self, blob: Blob) -> bool:
        """Require exact committed blob digest and length, or report absence."""
        response = self.request(
            method="HEAD",
            target=self.repository_path + "/blobs/" + blob.digest,
            operation="blob-head",
        )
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

    def manifest(self, reference: str, *, exact: bool = True) -> bool:
        """Read an immutable manifest and require its exact admitted bytes."""
        response = self.request(
            method="GET",
            target=self.repository_path + "/manifests/" + reference,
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

    def cancel(self, location: str) -> str:
        """Report only independently confirmed cancellation of the exact session."""
        try:
            response = self.request(
                method="DELETE",
                target=location,
                operation="session-cancel",
                settle=True,
            )
        except (ResumeError, WireError):
            return "unknown"
        return "confirmed" if response.status == HTTPStatus.NO_CONTENT else "unknown"
