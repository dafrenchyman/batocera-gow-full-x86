"""Read private stock publication evidence and admit settled retained attempts."""

import hashlib
import json
import os
import stat
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.ghcr.checkpoint import bound_digest
from batocera_gow.host.publication.ghcr.files import (
    PRIVATE_DIRECTORY_MODE,
    PRIVATE_FILE_MODE,
)
from batocera_gow.host.publication.ghcr.inputs import (
    LAYER_SPOOL_NAME,
    STOCK_43,
    STOCK_44,
    PreparedBase,
)
from batocera_gow.host.publication.ghcr.protocol import ResumeError, TerminalSpool
from batocera_gow.host.remote_payload.json_data import Json, decode, record

STATE_DIRECTORY = ".resumable-43"
RESUMABLE_RECEIPT = "base-resumable-publication-manifest.json"
FOLLOWUP_DIRECTORY = ".resumable-43-followup"
FOLLOWUP_RECEIPT = "base-resumable-followup-manifest.json"
COMMIT_SLOT_DIRECTORY = ".resumable-43-commit-slot"
STOCK_44_DIRECTORY = ".resumable-44"
STOCK_44_RECEIPT = "base-resumable-44-publication-manifest.json"
_ATTEMPT_RECEIPTS = {
    COMMIT_SLOT_DIRECTORY: "base-resumable-commit-slot-manifest.json",
    FOLLOWUP_DIRECTORY: FOLLOWUP_RECEIPT,
    STATE_DIRECTORY: RESUMABLE_RECEIPT,
}
_RECORD_LIMIT = 128 * 1024


def read_private_record(paths: ProjectPaths, path: Path) -> dict[str, Json]:
    """Read one bounded, direct, owned 0600 evidence record without following links."""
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


def terminal_spool(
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
        prior = read_private_record(paths, directory / "checkpoint.json")
        receipt = read_private_record(paths, generation / RESUMABLE_RECEIPT)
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


def require_terminal_commit(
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
        prior = read_private_record(paths, directory / "checkpoint.json")
        receipt = read_private_record(paths, generation / FOLLOWUP_RECEIPT)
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


def require_private_attempt(directory: Path) -> None:
    """Require an actual owned 0700 attempt directory."""
    info = directory.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
    ):
        message = "Resumable attempt directory is not a private owned directory"
        raise ResumeError(message)


def resumable_receipt_name(directory: Path) -> str:
    """Choose the isolated receipt for the selected one-use journal."""
    if directory.name == STOCK_44_DIRECTORY:
        return STOCK_44_RECEIPT
    return _ATTEMPT_RECEIPTS.get(directory.name, RESUMABLE_RECEIPT)


def retained_binding(
    paths: ProjectPaths, generation: Path, reference: str
) -> tuple[str, str] | None:
    """After the opt-in route, a public check must not become a default push."""
    if reference == STOCK_44.reference:
        directory = generation / STOCK_44_DIRECTORY
        if paths.assert_local(directory) != directory:
            message = "Resumable attempt directory cannot be redirected"
            raise ResumeError(message)
        if directory.exists():
            require_private_attempt(directory)
        return bound_digest(
            directory, reference=reference, image=STOCK_44.image
        ), STOCK_44_RECEIPT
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
