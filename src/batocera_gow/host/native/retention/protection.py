"""Original evidence consumer and publisher lock lifetimes."""

import fcntl
import os
import stat
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.reports.retirement_records import read_retention_record
from batocera_gow.host.native.retention.discovery import evidence_owners
from batocera_gow.host.native.retention.policy import RetentionPolicy


@contextmanager
def protect_evidence(
    paths: Sequence[Path], *, exclusive: bool = False
) -> Iterator[None]:
    """Hold original supported owner shared locks during effectful consumers.

    Unregistered history and copied registrations cannot be retired and are not
    adopted here. This creates no files or authority. Report/list never call it.
    """
    with ExitStack() as stack:
        for directory in evidence_owners(paths):
            owner, _members = retention_registration(directory)
            root = open_directory(directory)
            stack.callback(os.close, root)
            descriptor = os.open(
                ".foreground-owner", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=root
            )
            stack.callback(os.close, descriptor)
            metadata = os.fstat(descriptor)
            if (
                not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or metadata.st_mode & 0o077
                or metadata.st_nlink != 1
                or owner.get("foreground_pin") != [metadata.st_dev, metadata.st_ino]
            ):
                message = "Unsafe diagnostic consumer owner lock"
                raise NativeError(message)
            try:
                fcntl.flock(
                    descriptor,
                    (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB,
                )
            except BlockingIOError as error:
                message = "Diagnostic evidence has an active exclusive owner"
                raise NativeError(message) from error
            retention_registration(directory)
        yield


@contextmanager
def hold_publisher(artifacts: Artifacts) -> Iterator[None]:
    """Keep an actual native publisher's owner lock through qualification.

    Duplicating its held open description preserves the real ownership lifetime
    after the native session closes its own handle. Nothing is serialized or
    recreated, and this grants no resource action.
    """
    descriptor = os.dup(artifacts.retention_handles()[-1])
    try:
        yield
    finally:
        os.close(descriptor)


def guard_publishers(
    *,
    stack: ExitStack,
    artifacts: Artifacts,
    owner: Mapping[str, object],
    policy: RetentionPolicy,
    now: Callable[[], float],
) -> tuple[list[tuple[Artifacts, int]], str | None]:
    """Hold original exclusive foreground locks in the caller's retirement lifetime."""
    directory = artifacts.path
    publishers = [artifacts]
    run_directory = Path(text(record(owner.get("run_owner")).get("directory")))
    if run_directory != directory:
        run_artifacts = stack.enter_context(Artifacts.reopen_retention(run_directory))
        shared_quota = os.dup(artifacts.quota_descriptor)
        os.close(run_artifacts.quota_descriptor)
        run_artifacts.quota_descriptor = shared_quota
        publishers.append(run_artifacts)
    guards: list[tuple[Artifacts, int]] = []
    for publisher in reversed(publishers):
        original_owner = read_retention_record(publisher.path / "artifact-owner.json")
        original_context = read_retention_record(publisher.path / "run-context.json")
        foreground = os.open(
            ".foreground-owner",
            os.O_RDWR | os.O_NOFOLLOW,
            dir_fd=publisher.descriptor,
        )
        stack.callback(os.close, foreground)
        metadata = os.fstat(foreground)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != os.getuid()
            or metadata.st_mode & 0o077
            or metadata.st_nlink != 1
            or original_owner.get("foreground_pin")
            != [metadata.st_dev, metadata.st_ino]
        ):
            message = "Original diagnostic foreground owner changed"
            raise NativeError(message)
        try:
            fcntl.flock(foreground, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return guards, "active-owner"
        guards.insert(0, (publisher, foreground))
        if (
            policy.eligibility(original_context, now=now(), reviewed=False)
            == "deferred-unknown-clock"
        ):
            return guards, "deferred-unknown-clock"
    return guards, None
