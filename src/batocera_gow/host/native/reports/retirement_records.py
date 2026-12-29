"""Read-only retirement records bound to original private artifact members."""

import json
import math
import os
import stat
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import (
    read_private_artifact,
    retention_file_pin,
)
from batocera_gow.host.native.artifacts.registration import (
    RETENTION_OWNER_SCHEMA,
    retention_registration,
)
from batocera_gow.host.native.validation.structured_preservation import (
    assess_preservation,
)
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION

RETIREMENT_SCHEMA = 2
MAX_RECEIPT_BYTES = 1024 * 1024
MAX_RETIREMENT_ORIGIN_DEPTH = 32
MAX_NESTED_RETIREMENT_OWNERS = 1024
RETIREMENT_OWNER_TOKEN_LENGTH = 32


class RetirementIncompleteError(NativeError):
    """A published intent or partial deletion is not completed retirement."""


def retention_equivalent(left: object, right: object) -> bool:
    """Compare retention values using the existing preservation rules."""
    return (
        assess_preservation({"value": left}, {"value": right}).get("equivalent") is True
    )


def retention_time(value: object) -> float | None:
    """Return positive finite seconds, refusing booleans and unknown values."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    number = float(value)
    return number if math.isfinite(number) and number > 0 else None


def read_retention_record(path: Path) -> dict[str, object]:
    """Read one bounded private record without changing its owner or evidence."""
    try:
        maximum = (
            MAX_RECEIPT_BYTES
            if path.name.startswith("retention-")
            and path.name != "retention-members.json"
            else 16 * 1024**2
        )
        return record(json.loads(read_private_artifact(path, maximum)))
    except (ValueError, TypeError) as error:
        message = "Malformed private diagnostic retention record"
        raise NativeError(message) from error


def require_retention_publication(directory: Path, name: str) -> None:
    """Reject adjacent annotations absent from the original owner publisher."""
    _owner, members = retention_registration(directory)
    verify_retention_member(directory, name, members.get(name))


def retention_member_path(root: Path, value: object) -> Path:
    """Resolve a canonical relative member name without filesystem access."""
    relative = Path(text(value))
    if (
        relative.is_absolute()
        or not relative.parts
        or ".." in relative.parts
        or relative.as_posix() != value
    ):
        message = "Unsafe diagnostic retirement reference"
        raise NativeError(message)
    return root / relative


def verify_retention_member(directory: Path, name: str, expected: object) -> None:
    """Inspect a private member and refuse a changed original file or parent."""
    current = retention_file_pin(directory, name)
    value = record(expected)
    if not retention_equivalent(
        current, {"file": value.get("file"), "parent": value.get("parent")}
    ):
        message = "Retained diagnostic member changed or became unsafe"
        raise NativeError(message)


def read_optional_retirement_record(
    directory: Path, name: str
) -> dict[str, object] | None:
    """Only actual absence is incomplete; unsafe or corrupt records refuse."""
    try:
        (directory / name).lstat()
    except FileNotFoundError:
        return None
    value = read_retention_record(directory / name)
    require_retention_publication(directory, name)
    return value


def _completion_owner(directory: Path, value: Mapping[str, object]) -> None:
    """Bind the original completion to its exact registered directory."""
    owner = read_retention_record(directory / "artifact-owner.json")
    metadata = directory.lstat()
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or metadata.st_mode & 0o077
    ):
        message = "Unsafe diagnostic retirement owner directory"
        raise NativeError(message)
    if (
        type(owner.get("schema")) is not int
        or owner.get("schema") != RETENTION_OWNER_SCHEMA
        or owner.get("directory") != str(directory.absolute())
        or owner.get("pin") != [metadata.st_dev, metadata.st_ino]
        or not retention_equivalent(value.get("owner"), owner)
        or value.get("directory") != str(directory.absolute())
    ):
        message = "Diagnostic retirement owner changed"
        raise NativeError(message)


def _retirement_progress(
    directory: Path, value: Mapping[str, object]
) -> tuple[bool, bool]:
    """Validate obtained intent/outcome records before classifying interruption."""
    intent = read_optional_retirement_record(directory, "retention-intent.json")
    outcome = read_optional_retirement_record(directory, "retention-outcome.json")
    if intent is not None and (
        type(intent.get("schema")) is not int
        or intent.get("schema") != RETIREMENT_SCHEMA
        or intent.get("operation") != value.get("operation")
        or not retention_equivalent(intent.get("files"), value.get("files"))
        or not retention_equivalent(intent.get("children"), value.get("children"))
    ):
        message = "Interrupted diagnostic intent differs"
        raise NativeError(message)
    if outcome is None:
        return intent is not None, False
    attempt = outcome.get("attempt")
    if (
        intent is None
        or type(outcome.get("schema")) is not int
        or outcome.get("schema") != RETIREMENT_SCHEMA
        or retention_time(outcome.get("observed_utc")) is None
        or type(attempt) is not int
        or attempt <= 0
        or outcome.get("operation") != value.get("operation")
        or outcome.get("status") not in ("retired", "partial")
    ):
        message = "Unsupported observed diagnostic retirement outcome"
        raise NativeError(message)
    removed = sequence(outcome.get("removed"))
    failures = sequence(outcome.get("failures"))
    if any(
        not isinstance(name, str) or name not in record(value.get("files"))
        for name in removed
    ):
        message = "Unsupported observed diagnostic retirement outcome"
        raise NativeError(message)
    complete = outcome.get("status") == "retired"
    if complete and (removed != list(record(value.get("files"))) or failures != []):
        message = "Unsupported observed diagnostic retirement outcome"
        raise NativeError(message)
    _original_retirement_failure(directory, value=value, outcome=outcome)
    return True, complete


def _original_retirement_failure(
    directory: Path,
    *,
    value: Mapping[str, object],
    outcome: Mapping[str, object],
) -> None:
    original_failure = outcome.get("original_failure")
    if original_failure is None:
        return
    if (
        not isinstance(original_failure, str)
        or original_failure != "retention-original-failure.json"
    ):
        message = "Unsupported original retirement failure reference"
        raise NativeError(message)
    require_retention_publication(directory, original_failure)
    failure = read_retention_record(directory / original_failure)
    if failure.get("operation") != value.get("operation") or not sequence(
        failure.get("failures")
    ):
        message = "Original diagnostic retirement failure changed"
        raise NativeError(message)


def _retired_members(
    directory: Path,
    value: Mapping[str, object],
    *,
    depth: int,
    intended: bool,
    complete: bool,
) -> None:
    """Permit planned absences only after the unchanged original durable intent."""
    retired_files = record(value.get("files"))
    for name, expected in retired_files.items():
        candidate = retention_member_path(directory, name)
        try:
            candidate.lstat()
        except FileNotFoundError:
            if intended:
                continue
            message = "Original diagnostic inventory changed before intent"
            raise NativeError(message) from None
        if complete:
            message = "Retired diagnostic bytes unexpectedly reappeared"
            raise NativeError(message)
        verify_retention_member(directory, name, expected)
    children = tuple(text(item) for item in sequence(value.get("children")))
    if (
        len(children) != len(set(children))
        or len(children) > MAX_NESTED_RETIREMENT_OWNERS
    ):
        message = "Invalid nested diagnostic retirement inventory"
        raise NativeError(message)
    for name in children:
        child = retention_member_path(directory, name)
        if read_retirement_receipt(child, _depth=depth + 1) is None:
            message = "Nested diagnostic retirement is unavailable"
            raise NativeError(message)
    _owner, members = retention_registration(directory)
    for name, expected in members.items():
        if name in retired_files or any(
            Path(name).is_relative_to(child) for child in children
        ):
            continue
        verify_retention_member(directory, name, expected)


def read_retirement_completion(directory: Path) -> dict[str, object] | None:
    """Read an optional original completion and verify its published ownership."""
    path = directory / "retention-completion.json"
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    value = read_retention_record(path)
    if type(value.get("schema")) is not int or value.get("schema") != RETIREMENT_SCHEMA:
        message = "Unsupported diagnostic retirement receipt"
        raise NativeError(message)
    if (
        value.get("manifest_version") != MANIFEST_VERSION
        or type(value.get("manifest_version")) is not int
    ):
        message = "Retired diagnostic case manifest differs"
        raise NativeError(message)
    operation = value.get("operation")
    if (
        not isinstance(operation, str)
        or len(operation) != RETIREMENT_OWNER_TOKEN_LENGTH
        or any(character not in "0123456789abcdef" for character in operation)
        or value.get("reason") not in ("reviewed-success", "expired")
    ):
        message = "Unsupported diagnostic retirement operation or reason"
        raise NativeError(message)
    _completion_owner(directory, value)
    require_retention_publication(directory, "retention-completion.json")
    return value


def read_retirement_receipt(
    directory: Path, *, _depth: int = 0
) -> dict[str, object] | None:
    """Read the original receipt chain and refuse incomplete or changed evidence."""
    if _depth >= MAX_RETIREMENT_ORIGIN_DEPTH:
        message = "Excessive nested diagnostic retirement origins"
        raise NativeError(message)
    value = read_retirement_completion(directory)
    if value is None:
        return None
    intended, complete = _retirement_progress(directory, value)
    _retired_members(
        directory=directory,
        value=value,
        depth=_depth,
        intended=intended,
        complete=complete,
    )
    if not retention_equivalent(
        value.get("context"), read_retention_record(directory / "run-context.json")
    ):
        message = "Retired diagnostic original context changed"
        raise NativeError(message)
    if value.get("reason") == "reviewed-success":
        report_name = value.get("report_name")
        if report_name not in ("report.json", "session-report.json"):
            message = "Retired diagnostic original report name differs"
            raise NativeError(message)
        if not retention_equivalent(
            value.get("report"), read_retention_record(directory / str(report_name))
        ):
            message = "Retired diagnostic original report changed"
            raise NativeError(message)
    if not complete:
        message = "Diagnostic retirement is incomplete or partial"
        raise RetirementIncompleteError(message)
    return value
