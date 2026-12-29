"""Owned private checkpoint admission, accounting and atomic publication."""

import json
import math
import os
import re
import stat
from http import HTTPStatus
from pathlib import Path

from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.publication.ghcr.files import PRIVATE_FILE_MODE
from batocera_gow.host.publication.ghcr.inputs import (
    METADATA_LIMIT,
    Blob,
    LayerInput,
    PreparedBase,
)
from batocera_gow.host.publication.ghcr.protocol import (
    ResumeError,
    acknowledged_location,
    checkpoint_number,
    upload_session,
)
from batocera_gow.host.publication.ghcr.responses import Response, TransferDiagnostics
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)

_JOURNAL = "checkpoint.json"
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_MAX_CHECKPOINT = 64 * 1024
_PARTIAL_CHECKPOINT = re.compile(r"checkpoint\.json\.partial-[0-9a-f]{32}")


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


class Checkpoint:
    """Own the original admitted record and every atomic progress update."""

    def __init__(
        self,
        *,
        directory: Path,
        identity: dict[str, Json],
        prepared: PreparedBase,
        blobs: dict[str, Blob],
        layers: dict[str, LayerInput],
    ) -> None:
        """Read original progress once and validate its immutable input binding."""
        self.directory = directory
        self.identity = identity
        self.prepared = prepared
        self.blobs = blobs
        self.layers = layers
        previous = _checkpoint(directory)
        self.reopened = previous is not None
        self.data: dict[str, Json] = (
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
        self.validate()

    def validate(self) -> None:
        """Require immutable identity, admitted bytes and original progress."""
        if any(self.data.get(key) != value for key, value in self.identity.items()):
            message = "Private upload checkpoint belongs to a different attempt"
            raise ResumeError(message)
        if self.data["failure"] is not None:
            message = (
                "The one authorized attempt stopped; inspect its private checkpoint"
            )
            raise ResumeError(message)
        missing = self.data["missing"]
        budget = checkpoint_number(self.data["budget"])
        spent = checkpoint_number(self.data["spent"])
        if missing is None:
            if budget or spent or self.data["active"] is not None:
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
            not {text(item) for item in sequence(self.data["checked_layers"])}
            <= self.layers.keys()
        ):
            message = "Private checkpoint layer identity changed"
            raise ResumeError(message)
        if (
            not {text(item) for item in sequence(self.data["verified_commits"])}
            <= self.blobs.keys()
        ):
            message = "Private checkpoint committed blob identity changed"
            raise ResumeError(message)
        spool = self.data["spool"]
        if spool is not None and text(spool) not in self.layers:
            message = "Private checkpoint spool identity changed"
            raise ResumeError(message)
        if self.data["active"] is not None:
            self.active()
        self.validate_consumption(spent)

    def validate_consumption(self, spent: int) -> None:
        """Require every attempted body byte to remain charged exactly once."""
        commits = [text(key) for key in sequence(self.data["verified_commits"])]
        manifest_pending = self.data["manifest_pending"]
        if not isinstance(manifest_pending, bool) or len(set(commits)) != len(commits):
            message = "Private checkpoint has conflicting write dispositions"
            raise ResumeError(message)
        expected = sum(self.blobs[key].size for key in commits)
        if manifest_pending:
            expected += len(self.prepared.manifest)
        if self.data["active"] is not None:
            active, _, phase, offset = self.active()
            expected += (
                checkpoint_number(active["end"])
                if phase.endswith("-pending")
                else offset
            )
        if spent != expected:
            message = (
                "Private checkpoint does not account for all attempted request bytes"
            )
            raise ResumeError(message)

    def save(self) -> None:
        """Atomically publish progress within the shared private metadata cap."""
        # Match atomic_record's JSON encoding; leave room for replacement overlap.
        checkpoint_size = len(json.dumps(self.data, indent=2).encode()) + 1
        available = min(
            _MAX_CHECKPOINT,
            (METADATA_LIMIT - len(self.prepared.config) - len(self.prepared.manifest))
            // 2,
        )
        if checkpoint_size > available:
            message = "Private config, manifest and checkpoint exceed their byte cap"
            raise ResumeError(message)
        atomic_record(self.directory / _JOURNAL, self.data)

    def save_active(self, active: dict[str, Json]) -> None:
        """Publish the current upload transition before further remote effects."""
        self.data["active"] = active
        self.save()

    def active(self) -> tuple[dict[str, Json], Blob, str, int]:
        """Admit one exact active blob and its durable pending range."""
        active = record(self.data["active"])
        digest = text(active["digest"])
        blob = self.blobs.get(digest)
        phase = text(active["phase"])
        offset = checkpoint_number(active["offset"])
        if (
            blob is None
            or digest not in sequence(self.data["missing"])
            or digest in sequence(self.data["verified_commits"])
            or active["size"] != blob.size
            or offset > blob.size
            or phase not in {"opening", "open", "patch-pending", "commit-pending"}
        ):
            message = "Private checkpoint has an invalid active blob"
            raise ResumeError(message)
        if phase != "opening":
            upload_session(
                text(active["location"]), "/v2/" + text(self.identity["repository"])
            )
            checkpoint_number(active["minimum"])
        if (
            phase == "patch-pending"
            and not offset < checkpoint_number(active["end"]) <= blob.size
        ):
            message = "Private checkpoint pending range is invalid"
            raise ResumeError(message)
        return active, blob, phase, offset

    def charge(self, amount: int) -> None:
        """Account attempted body bytes against the original admitted budget."""
        spent = checkpoint_number(self.data["spent"]) + amount
        if spent > checkpoint_number(self.data["budget"]):
            message = "Exact missing-blob and manifest body budget exhausted"
            raise ResumeError(message)
        self.data["spent"] = spent

    def acknowledge(
        self,
        active: dict[str, Json],
        response: Response,
        end: int,
        *,
        expected_status: HTTPStatus = HTTPStatus.ACCEPTED,
        drain_failure: TransferDiagnostics | None = None,
    ) -> None:
        """Commit only an admitted cumulative acknowledgment of the same session."""
        location = acknowledged_location(
            active=active,
            response=response,
            end=end,
            expected_status=expected_status,
            repository_path="/v2/" + text(self.identity["repository"]),
        )
        active.update(phase="open", offset=end, location=location, end=None)
        if drain_failure is not None:
            self.data["recovered_range"] = {
                **drain_failure.record(),
                "next_offset": end,
            }
        self.save_active(active)

    def verified(self, blob: Blob) -> None:
        """Durably advance the exact committed descriptor and clear its session."""
        commits = sequence(self.data["verified_commits"])
        commits.append(blob.digest)
        self.data["verified_commits"] = commits
        self.data["active"] = None
        self.save()
