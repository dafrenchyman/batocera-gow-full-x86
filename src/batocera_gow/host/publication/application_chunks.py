"""Run chunked application publication with private scratch and scoped authority."""

import fcntl
import os
import stat
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.application_blobs import prepare_application
from batocera_gow.host.publication.authentication import GitHubLogin
from batocera_gow.host.publication.ghcr.clock import RunClock, boot_id, boot_time
from batocera_gow.host.publication.ghcr.files import PRIVATE_FILE_MODE
from batocera_gow.host.publication.ghcr.inputs import MANIFEST_MEDIA_TYPE
from batocera_gow.host.publication.ghcr.protocol import (
    MAX_RANGE_BYTES,
    Binding,
    ResumeError,
    UploadPolicy,
)
from batocera_gow.host.publication.ghcr.responses import RegistryWire, WireError
from batocera_gow.host.publication.ghcr.resume import ResumeAttempt
from batocera_gow.host.publication.ghcr.targets import APPLICATION_REPOSITORY_PATH
from batocera_gow.host.publication.ghcr.transport import CurlWire
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, decode, record, text

_SCOPE = (
    "/token?service=ghcr.io&scope=repository%3A"
    + APPLICATION_REPOSITORY_PATH.removeprefix("/v2/")
    + "%3Apull%2Cpush"
)


class ApplicationBearer:
    """Use the same scoped bearer throughout a blob session."""

    def __init__(
        self, *, clock: RunClock, wire: RegistryWire, login: GitHubLogin
    ) -> None:
        """Borrow the bounded wire and the GitHub identity for this attempt."""
        self.clock = clock
        self.wire = wire
        self.login = login
        self.token = ""
        self.expires: float | None = None

    def __call__(self, operation: str, timeout: float) -> str:
        """Refresh at a new session, never after an uncertain range or commit."""
        if not self.token or operation in {"session-open", "alias-put"}:
            started = self.clock.now()
            response = self.wire.request(
                method="GET",
                target=_SCOPE,
                headers={"Authorization": self.login.authorization},
                body=b"",
                timeout=self.clock.request_timeout(),
            )
            if response.status != HTTPStatus.OK:
                message = f"GHCR application token refused (HTTP {response.status})"
                raise ResumeError(message)
            try:
                data = record(decode(response.body.decode("utf-8")))
                token = text(data.get("token", data.get("access_token")))
                seconds = data.get("expires_in")
                self.expires = (
                    started + seconds
                    if type(seconds) is int and 0 < seconds <= 7 * 24 * 3600
                    else None
                )
            except (TypeError, ValueError) as error:
                message = "GHCR application credential is not usable"
                raise ResumeError(message) from error
            if not token or ("expires_in" in data and self.expires is None):
                message = "GHCR application credential is not usable"
                raise ResumeError(message)
            self.token = token
        if self.expires is not None and self.expires - self.clock.now() < timeout:
            message = "GHCR application bearer cannot cover the next bounded request"
            raise ResumeError(message)
        return self.token


@contextmanager
def application_lock(paths: ProjectPaths) -> Iterator[int]:
    """Serialize chunked writes in this checkout; callers still serialize globally."""
    lock = paths.assert_local("output/tmp/ghcr-application.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(
        lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, PRIVATE_FILE_MODE
    )
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != PRIVATE_FILE_MODE
        ):
            message = "Application publication lock is not a private owned file"
            raise ResumeError(message)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            message = "Another chunked application publisher holds this checkout's lock"
            raise ResumeError(message) from error
        yield descriptor
    finally:
        os.close(descriptor)


class ApplicationChunks:
    """Upload a selected application once, then move aliases by manifest only."""

    def __init__(
        self, *, paths: ProjectPaths, login: GitHubLogin, lock_fd: int
    ) -> None:
        """Borrow the login and the checkout-wide chunked publication lock."""
        self.paths = paths
        self.login = login
        self.lock_fd = lock_fd
        self.attempt: ResumeAttempt | None = None

    def publish(
        self, *, reference: str, producer: dict[str, Json], fresh: Callable[[], None]
    ) -> Binding:
        """Create a fresh, timestamped transfer journal and bind the immutable tag."""
        clock = RunClock(started=boot_time(), now=boot_time, sleep=time.sleep)
        parent = self.paths.assert_local("output/test-runs")
        parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        directory = Path(
            tempfile.mkdtemp(prefix=f"{timestamp}-publish-ghcr-chunked.", dir=parent)
        )
        sys.stdout.write(
            f"Private GHCR checkpoint: {directory.relative_to(self.paths.root)}\n"
        )
        sys.stdout.flush()
        with tempfile.TemporaryDirectory(prefix="encoded-", dir=directory) as spool:
            prepared = prepare_application(
                paths=self.paths,
                build=producer,
                spool=Path(spool),
                check=clock.check_settled,
            )
            wire = CurlWire(
                lock_fd=self.lock_fd, repository_path=APPLICATION_REPOSITORY_PATH
            )
            attempt = ResumeAttempt(
                directory=directory,
                reference=reference,
                prepared=prepared,
                clock=clock,
                boot=boot_id(),
                policy=UploadPolicy(
                    range_bytes=MAX_RANGE_BYTES,
                    ranged_commit=False,
                    status_read=True,
                    cancel=False,
                ),
                encoder=None,
                wire=wire,
                authorize=ApplicationBearer(clock=clock, wire=wire, login=self.login),
                repository_path=APPLICATION_REPOSITORY_PATH,
                lock_fd=self.lock_fd,
                open_encoded=lambda layer: layer.path.open("rb"),
            )
            self.attempt = attempt
            return attempt.publish(fresh=fresh)

    def alias(self, reference: str) -> None:
        """Write the already-verified manifest bytes without pushing any layer."""
        attempt = self.attempt
        if attempt is None or not reference.startswith(REPOSITORY + ":"):
            message = "Application alias has no verified immutable publication"
            raise ResumeError(message)
        registry = attempt.registry
        digest = attempt.prepared.digest
        if not registry.manifest(attempt.tag) or not registry.manifest(digest):
            message = "The verified immutable manifest is no longer readable"
            raise ResumeError(message)
        tag = reference.removeprefix(REPOSITORY + ":")
        try:
            response = registry.request(
                method="PUT",
                target=APPLICATION_REPOSITORY_PATH + "/manifests/" + tag,
                operation="alias-put",
                headers={"Content-Type": MANIFEST_MEDIA_TYPE},
                body=attempt.prepared.manifest,
            )
        except WireError:
            if not registry.settled or not registry.manifest(tag):
                raise
            return
        if response.status != HTTPStatus.CREATED and not registry.manifest(tag):
            message = f"Application alias write not verified (HTTP {response.status})"
            raise ResumeError(message)
