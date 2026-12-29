"""Own a guarded stock publication lock, credentials and settled attempt."""

import fcntl
import os
import stat
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.authentication import (
    GitHubLogin,
    RegistryAuthenticationError,
)
from batocera_gow.host.publication.ghcr.checkpoint import checkpoint_start
from batocera_gow.host.publication.ghcr.clock import RunClock, boot_id, boot_time
from batocera_gow.host.publication.ghcr.files import PRIVATE_DIRECTORY_MODE
from batocera_gow.host.publication.ghcr.inputs import STOCK_43, STOCK_44, PreparedBase
from batocera_gow.host.publication.ghcr.protocol import ResumeError, TerminalSpool
from batocera_gow.host.publication.ghcr.responses import WireError
from batocera_gow.host.publication.ghcr.resume import ResumeAttempt
from batocera_gow.host.publication.ghcr.transport import CurlWire
from batocera_gow.host.publication.stock.credentials import ScopedBearer
from batocera_gow.host.publication.stock.grant import PublicationGrant, admit_grant
from batocera_gow.host.publication.stock.records import (
    COMMIT_SLOT_DIRECTORY,
    STATE_DIRECTORY,
    STOCK_44_DIRECTORY,
    require_private_attempt,
    require_terminal_commit,
    resumable_receipt_name,
    terminal_spool,
)


def _attempt_directory(  # noqa: PLR0913 - check the selected work with its owned inputs.
    paths: ProjectPaths,
    generation: Path,
    prepared: PreparedBase,
    grant: PublicationGrant,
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
        if grant.directory == STOCK_44_DIRECTORY:
            directory.mkdir(mode=PRIVATE_DIRECTORY_MODE)
            return directory, None
        if encoder is not None:
            message = "The follow-up must borrow the original exact spool"
            raise ResumeError(message)
        prior_spool = terminal_spool(paths, generation, prepared)
        if grant.directory == COMMIT_SLOT_DIRECTORY:
            require_terminal_commit(paths, generation, prepared, prior_spool)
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
        grant = admit_grant(paths=paths, path=grant_path, clock=clock, v44=v44)
        directory, prior_spool = _attempt_directory(
            paths, generation, prepared, grant, boot=boot, encoder=encoder
        )
        require_private_attempt(directory)
        credential: GitHubLogin | None = None

        def scoped_login() -> GitHubLogin:
            nonlocal credential
            if credential is None:
                grant.current()
                credential = login(clock)
            return credential

        wire = CurlWire(lock_fd=descriptor)
        authorize = ScopedBearer(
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
