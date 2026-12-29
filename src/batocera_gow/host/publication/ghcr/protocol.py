"""Exact-upload policy, binding and private checkpoint value contracts."""

import re
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from batocera_gow.host.publication.ghcr.responses import Response
from batocera_gow.host.publication.ghcr.targets import (
    RESUMABLE_REPOSITORY_PATH,
    upload_session_id,
)
from batocera_gow.host.remote_payload.json_data import Json, text

_ORIGIN = "https://ghcr.io"
_MAX_LOCATION = 8192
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


def checkpoint_number(value: Json) -> int:
    """Admit a nonnegative integral checkpoint counter without boolean coercion."""
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        message = "Invalid private upload checkpoint counter"
        raise ResumeError(message)
    return value


def upload_session(
    location: str, repository_path: str = RESUMABLE_REPOSITORY_PATH
) -> tuple[str, str]:
    """Validate the repository, preserve the opaque query, and pin the session ID."""
    absolute = (
        _ORIGIN + location
        if location.startswith(repository_path + "/blobs/")
        else location
    )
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
    identifier = upload_session_id(parts.path, repository_path)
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


def acknowledged_location(
    *,
    active: dict[str, Json],
    response: Response,
    end: int,
    expected_status: HTTPStatus,
    repository_path: str = RESUMABLE_REPOSITORY_PATH,
) -> str:
    """Admit the exact cumulative range and the original upload-session identity."""
    if response.status != expected_status:
        message = f"GHCR did not prove the sent range (HTTP {response.status})"
        raise ResumeError(message)
    # end is exclusive locally. GHCR's cumulative Range uses an inclusive end.
    if response.headers.get("range") != f"0-{end - 1}":
        message = "GHCR did not prove the exact cumulative acknowledged range"
        raise ResumeError(message)
    location, identity = upload_session(
        response.headers.get("location", ""), repository_path
    )
    _, previous = upload_session(text(active["location"]), repository_path)
    if identity != previous:
        message = "GHCR acknowledgment changed the upload session"
        raise ResumeError(message)
    return location


def opened_session(
    *,
    response: Response,
    size: int,
    policy: UploadPolicy,
    repository_path: str = RESUMABLE_REPOSITORY_PATH,
) -> tuple[str, int]:
    """Admit the advertised origin and minimum without changing attempt progress."""
    if response.status != HTTPStatus.ACCEPTED:
        message = f"GHCR did not open an upload session (HTTP {response.status})"
        raise ResumeError(message)
    location, _ = upload_session(response.headers.get("location", ""), repository_path)
    raw_minimum = response.headers.get("oci-chunk-min-length", "0")
    if not re.fullmatch(r"[0-9]{1,9}", raw_minimum):
        message = "GHCR advertised an invalid upload range minimum"
        raise ResumeError(message)
    minimum = int(raw_minimum)
    if response.headers.get("range") != "0-0" or minimum > policy.range_bytes:
        message = "GHCR session origin or advertised range is incompatible"
        raise ResumeError(message)
    remainder = size % policy.range_bytes or policy.range_bytes
    if not policy.ranged_commit and min(size, remainder) < minimum:
        message = "The final complete PATCH would be below GHCR's advertised minimum"
        raise ResumeError(message)
    return location, minimum


def range_headers(start: int, body: bytes) -> dict[str, str]:
    """Describe the complete exact request range and its byte length."""
    return {
        "Content-Type": "application/octet-stream",
        "Content-Length": str(len(body)),
        "Content-Range": f"{start}-{start + len(body) - 1}",
    }
