"""Owned diagnostic expiry and exact-image prior-completion receipts.

Only explicit workflow hooks mutate evidence. Readers never acquire locks or
publish records, and a completion receipt cannot authorize a new visual review.
"""

import fcntl
import json
import math
import os
import stat
import time
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from batocera_gow.host.integration_results import RunContext

from batocera_gow.host.audio_health import assess_preservation
from batocera_gow.host.common import docker_command
from batocera_gow.host.native_artifacts import (
    RETENTION_OWNER_SCHEMA,
    Artifacts,
    check_artifact_path,
    read_private_artifact,
    retention_file_pin,
    retention_registration,
)
from batocera_gow.host.native_remote import (
    NativeError,
    open_directory,
    record,
    sequence,
    text,
)
from batocera_gow.host.output_references import ReferenceScanner
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    CaseDefinition,
    get_case,
)
from batocera_gow.runtime.selection import ImageSelection

SCHEMA = 2
DEFAULT_EXPIRY_SECONDS = 3 * 24 * 60 * 60
MAX_RECEIPT_BYTES = 1024 * 1024
_MAX_HISTORY_OWNERS = 4096
_MAX_ORIGIN_DEPTH = 32
_MAX_CASE_ORIGIN_DEPTH = 16
_MAX_NESTED_OWNERS = 1024
_OWNER_TOKEN_LENGTH = 32
_REPORT_SCHEMA = 3
_CONTEXT_SCHEMA = 2
_MAX_PROTECTION_REASONS = 128
_MAX_PROTECTION_REASON_LENGTH = 512
_SNAPSHOT_PIN_FIELDS = 5
_RECEIPTS = frozenset(
    {
        "artifact-owner.json",
        "retention-completion.json",
        "retention-intent.json",
        "retention-members.json",
        "retention-outcome.json",
        "run-context.json",
        "progress.json",
        "report.json",
        "parent-case-report.json",
        "session-report.json",
        "original-report.json",
        "original-session-report.json",
        "original-run-context.json",
        "visual-review.json",
        "qualification-report.json",
        "original-qualification-report.json",
        "preservation-reuse.json",
        "packaged-check.json",
        "saved-native-composition.json",
        "retention-original-failure.json",
        "reconciliation-report.json",
        "reconciliation-resources.json",
    }
)


class DiagnosticEvidenceExpiredError(NativeError):
    """Intentional expiry is not lost evidence, pending review or approval."""


class RetirementIncompleteError(NativeError):
    """A published intent or partial deletion is not completed retirement."""


def _same(left: object, right: object) -> bool:
    return (
        assess_preservation({"value": left}, {"value": right}).get("equivalent") is True
    )


def _unavailable(error: OSError) -> None:
    raise error


def _finite_time(value: object) -> float | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    number = float(value)
    return number if math.isfinite(number) and number > 0 else None


@dataclass(frozen=True)
class RetentionPolicy:
    """Positive finite diagnostic eligibility, independent of disk pressure."""

    expiry_seconds: float = DEFAULT_EXPIRY_SECONDS

    def __post_init__(self) -> None:
        """Refuse disabled, negative, nonfinite and boolean expiry settings."""
        if _finite_time(self.expiry_seconds) is None:
            message = "Diagnostic expiry must be positive finite seconds"
            raise NativeError(message)

    def eligibility(
        self,
        context: Mapping[str, object],
        *,
        now: float,
        reviewed: bool,
        reconciled: bool = False,
    ) -> str:
        """Describe eligibility only; actual non-use is a separate prerequisite."""
        current = _finite_time(now)
        activity = _finite_time(context.get("last_activity_utc"))
        if current is None or activity is None or activity > current:
            return "deferred-unknown-clock"
        ended = context.get("ended_utc")
        if ended is not None:
            boundary = _finite_time(ended)
            if boundary is None or boundary > activity or boundary > current:
                return "deferred-unknown-clock"
        elif not reconciled:
            return "deferred-unreconciled"
        else:
            boundary = activity
        if reviewed and context.get("status") == "passed" and ended is not None:
            return "reviewed-success"
        return "expired" if current - boundary >= self.expiry_seconds else "retained"


def process_identity(pid: int) -> dict[str, object]:
    """Read actual Linux start/boot/PID namespace identity, never process names."""
    raw = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    fields = raw[raw.rfind(")") + 2 :].split()
    namespace = Path(f"/proc/{pid}/ns/pid").stat()
    return {
        "pid": pid,
        "start_ticks": int(fields[19]),
        "boot_id": Path("/proc/sys/kernel/random/boot_id")
        .read_text(encoding="ascii")
        .strip(),
        "pid_namespace": [namespace.st_dev, namespace.st_ino],
    }


def register_owner(artifacts: Artifacts) -> None:
    """Register a newly created workflow publisher before resource effects.

    Historical directories are never adopted. The immutable registration pins
    both directories and the actual creator lifetime. It grants no target action.
    """
    artifacts.register_retention_owner(process_identity(os.getpid()))


def _read(path: Path) -> dict[str, object]:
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


def _require_published(directory: Path, name: str) -> None:
    """Reject adjacent annotations absent from the original owner publisher."""
    _owner, members = retention_registration(directory)
    _verify_member(directory, name, members.get(name))


def _relative(root: Path, value: object) -> Path:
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


def _verify_member(directory: Path, name: str, expected: object) -> None:
    current = retention_file_pin(directory, name)
    value = record(expected)
    if not _same(current, {"file": value.get("file"), "parent": value.get("parent")}):
        message = "Retained diagnostic member changed or became unsafe"
        raise NativeError(message)


def _optional_retirement_record(directory: Path, name: str) -> dict[str, object] | None:
    """Only actual absence is incomplete; unsafe or corrupt records refuse."""
    try:
        (directory / name).lstat()
    except FileNotFoundError:
        return None
    value = _read(directory / name)
    _require_published(directory, name)
    return value


def _completion_owner(directory: Path, value: Mapping[str, object]) -> None:
    """Bind the original completion to its exact registered directory."""
    owner = _read(directory / "artifact-owner.json")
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
        or not _same(value.get("owner"), owner)
        or value.get("directory") != str(directory.absolute())
    ):
        message = "Diagnostic retirement owner changed"
        raise NativeError(message)


def _retirement_progress(
    directory: Path, value: Mapping[str, object]
) -> tuple[bool, bool]:
    """Validate obtained intent/outcome records before classifying interruption."""
    intent = _optional_retirement_record(directory, "retention-intent.json")
    outcome = _optional_retirement_record(directory, "retention-outcome.json")
    if intent is not None and (
        type(intent.get("schema")) is not int
        or intent.get("schema") != SCHEMA
        or intent.get("operation") != value.get("operation")
        or not _same(intent.get("files"), value.get("files"))
        or not _same(intent.get("children"), value.get("children"))
    ):
        message = "Interrupted diagnostic intent differs"
        raise NativeError(message)
    if outcome is None:
        return intent is not None, False
    attempt = outcome.get("attempt")
    if (
        intent is None
        or type(outcome.get("schema")) is not int
        or outcome.get("schema") != SCHEMA
        or _finite_time(outcome.get("observed_utc")) is None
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
    _require_published(directory, original_failure)
    failure = _read(directory / original_failure)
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
        candidate = _relative(directory, name)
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
        _verify_member(directory, name, expected)
    children = tuple(text(item) for item in sequence(value.get("children")))
    if len(children) != len(set(children)) or len(children) > _MAX_NESTED_OWNERS:
        message = "Invalid nested diagnostic retirement inventory"
        raise NativeError(message)
    for name in children:
        child = _relative(directory, name)
        if _receipt(child, _depth=depth + 1) is None:
            message = "Nested diagnostic retirement is unavailable"
            raise NativeError(message)
    _owner, members = retention_registration(directory)
    for name, expected in members.items():
        if name in retired_files or any(
            Path(name).is_relative_to(child) for child in children
        ):
            continue
        _verify_member(directory, name, expected)


def _completion_record(directory: Path) -> dict[str, object] | None:
    path = directory / "retention-completion.json"
    try:
        path.lstat()
    except FileNotFoundError:
        return None
    value = _read(path)
    if type(value.get("schema")) is not int or value.get("schema") != SCHEMA:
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
        or len(operation) != _OWNER_TOKEN_LENGTH
        or any(character not in "0123456789abcdef" for character in operation)
        or value.get("reason") not in ("reviewed-success", "expired")
    ):
        message = "Unsupported diagnostic retirement operation or reason"
        raise NativeError(message)
    _completion_owner(directory, value)
    _require_published(directory, "retention-completion.json")
    return value


def _receipt(directory: Path, *, _depth: int = 0) -> dict[str, object] | None:
    if _depth >= _MAX_ORIGIN_DEPTH:
        message = "Excessive nested diagnostic retirement origins"
        raise NativeError(message)
    value = _completion_record(directory)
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
    if not _same(value.get("context"), _read(directory / "run-context.json")):
        message = "Retired diagnostic original context changed"
        raise NativeError(message)
    if value.get("reason") == "reviewed-success":
        report_name = value.get("report_name")
        if report_name not in ("report.json", "session-report.json"):
            message = "Retired diagnostic original report name differs"
            raise NativeError(message)
        if not _same(value.get("report"), _read(directory / str(report_name))):
            message = "Retired diagnostic original report changed"
            raise NativeError(message)
    if not complete:
        message = "Diagnostic retirement is incomplete or partial"
        raise RetirementIncompleteError(message)
    return value


def _original_report_path(
    directory: Path, *, context: Mapping[str, object], report_path: Path | None
) -> Path | None:
    if report_path is None and context.get("status") == "passed":
        reports = [
            directory / name
            for name in ("report.json", "session-report.json")
            if (directory / name).exists()
        ]
        if len(reports) != 1:
            message = "Successful diagnostic owner has no exact original report"
            raise NativeError(message)
        report_path = reports[0]
    if report_path is None:
        return None
    if report_path.parent.absolute() != directory:
        message = "Retirement report must belong to its registered owner"
        raise NativeError(message)
    return report_path


def _admit_original_report(
    directory: Path,
    *,
    context: Mapping[str, object],
    report_path: Path | None = None,
) -> tuple[
    Path | None,
    dict[str, object] | None,
    list[dict[str, object]],
    list[dict[str, object]],
]:
    """Use current read-only saved admission for the complete original selection."""
    report_path = _original_report_path(
        directory, context=context, report_path=report_path
    )
    # A development pass has no packaged approval to carry forward. Its
    # originals can still expire under the same age and non-use guards.
    if context.get("mode") == "development":
        return report_path, None, [], []
    if report_path is None:
        return None, None, [], []
    # Report/evidence/results admission imports retention consumers during startup.
    from batocera_gow.host import integration_report  # noqa: PLC0415

    report = integration_report.validate_saved_run(report_path)
    assessments: list[dict[str, object]] = []
    if report.get("status") == "passed":
        composed = integration_report.compose_saved_runs(
            (report_path,),
            require=tuple(text(item) for item in sequence(context.get("selectors"))),
        )
        if composed.get("acceptance_complete") is not True:
            message = "Successful diagnostic original selection is incomplete"
            raise NativeError(message)
        assessments = [
            record(value)
            for value in sequence(composed.get("preservation_assessments"))
        ]
    cases: list[dict[str, object]] = []
    if _reviewed(report):
        selection = ImageSelection.from_record(report)
        for item in sequence(report.get("cases")):
            row = record(item)
            if row.get("status") == "inapplicable":
                continue
            origin = directory
            bindings = report.get("report_evidence")
            if isinstance(bindings, dict):
                identifier = text(row.get("case_id"))
                origin_path, original = integration_report.read_bound_case_report(
                    root=directory,
                    binding=record(bindings.get(identifier)),
                    case_id=identifier,
                )
                row = integration_report.bound_case_row(original, identifier)
                origin = origin_path.parent
            cases.append(
                {
                    "directory": str(
                        origin
                        if get_case(text(row.get("case_id"))).adapter == "parent-input"
                        else _relative(origin, row.get("artifact_directory"))
                    ),
                    "row": row,
                    "definition": get_case(text(row.get("case_id"))).record(selection),
                }
            )
    return report_path, report, assessments, cases


def _reviewed(report: Mapping[str, object] | None) -> bool:
    return (
        report is not None
        and report.get("status") == "passed"
        and report.get("acceptance_complete") is True
    )


def preview_retention(
    directory: Path, *, policy: RetentionPolicy, now: float
) -> dict[str, object]:
    """Read eligibility and typed retirement state without effects or queries."""
    directory = directory.absolute()
    try:
        receipt = _receipt(directory)
    except RetirementIncompleteError as error:
        completion = _completion_record(directory)
        if completion is None:
            message = "Diagnostic completion changed during preview"
            raise NativeError(message) from error
        reason = completion["reason"]
        return {
            "directory": str(directory),
            "eligibility": reason,
            "retirement": {
                "status": "incomplete",
                "reason": reason,
                "error": type(error).__name__,
            },
        }
    if receipt is not None:
        return {
            "directory": str(directory),
            "eligibility": receipt["reason"],
            "retirement": {"status": "retired", "reason": receipt["reason"]},
        }
    for name in ("retention-intent.json", "retention-outcome.json"):
        if _optional_retirement_record(directory, name) is not None:
            message = "Diagnostic retirement has no original completion"
            raise NativeError(message)
    context = _read(directory / "run-context.json")
    _owner, members = retention_registration(directory)
    for name, expected in members.items():
        _verify_member(directory, name, expected)
    _path, report, _assessments, _cases = _admit_original_report(
        directory, context=context
    )
    return {
        "directory": str(directory),
        "eligibility": policy.eligibility(
            context=context, now=now, reviewed=_reviewed(report)
        ),
        "retirement": None,
    }


def admit_retired_report(
    path: Path, report: Mapping[str, object], context: Mapping[str, object]
) -> dict[str, object] | None:
    """Admit only an already established, unchanged, reviewed exact-image result.

    None means no receipt exists. Expired, partial, unknown and contradictory
    receipts raise NativeError rather than masquerading as unavailable captures.
    """
    value = _receipt(path.parent)
    if value is None:
        return None
    if value.get("reason") != "reviewed-success":
        message = "Diagnostic evidence explicitly expired without completed review"
        raise DiagnosticEvidenceExpiredError(message)
    if (
        value.get("report_name") != path.name
        or not _same(value.get("report"), dict(report))
        or not _same(value.get("context"), dict(context))
        or report.get("schema") != _REPORT_SCHEMA
        or type(report.get("schema")) is not int
        or context.get("schema") != _CONTEXT_SCHEMA
        or type(context.get("schema")) is not int
        or report.get("status") != "passed"
        or context.get("status") != "passed"
        or report.get("acceptance_complete") is not True
        or report.get("cleanup_complete") is not True
        or context.get("cleanup_complete") is not True
        or report.get("image") != context.get("image")
        or report.get("build_id") != context.get("build_id")
        or report.get("mode") != "packaged"
        or context.get("mode") != "packaged"
    ):
        message = "Retired diagnostic prior approval differs from exact report/context"
        raise NativeError(message)
    return record(value.get("report"))


def admitted_shared_proof(
    path: Path,
    report: Mapping[str, object],
    context: Mapping[str, object],
) -> list[dict[str, object]] | None:
    """Return previously validated health assessments for the exact prior run."""
    if admit_retired_report(path, report, context) is None:
        return None
    value = _receipt(path.parent)
    if value is None:
        message = "Diagnostic retirement changed during admission"
        raise NativeError(message)
    return [record(item) for item in sequence(value.get("preservation_assessments"))]


def admit_retired_case(
    directory: Path,
    row: Mapping[str, object],
    *,
    definition: CaseDefinition,
    selection: ImageSelection,
) -> dict[str, object] | None:
    """Retain a whole approved case, never construct a new accepted lifecycle."""
    current = directory.absolute()
    for _depth in range(_MAX_CASE_ORIGIN_DEPTH):
        value = _receipt(current)
        if value is not None:
            if value.get("reason") != "reviewed-success":
                message = (
                    "Diagnostic evidence explicitly expired without completed review"
                )
                raise DiagnosticEvidenceExpiredError(message)
            for offered in sequence(value.get("cases")):
                candidate = record(offered)
                if candidate.get("directory") != str(directory.absolute()):
                    continue
                if (
                    not _same(candidate.get("row"), dict(row))
                    or not _same(
                        candidate.get("definition"), definition.record(selection)
                    )
                    or row.get("status") != "passed"
                    or row.get("behavior") != "passed"
                    or row.get("diagnostics") != "passed"
                    or (
                        definition.review(selection)
                        and row.get("visual_acceptance") != "accepted"
                    )
                ):
                    message = "Retired diagnostic case cannot establish a new approval"
                    raise NativeError(message)
                return record(candidate.get("row"))
            message = "Retired diagnostic receipt has no complete original case"
            raise NativeError(message)
        if current.parent == current:
            break
        current = current.parent
    return None


def refuse_new_review(directory: Path) -> None:
    """Refuse any new review after intentional retirement or expiry."""
    for current in (directory.absolute(), *directory.absolute().parents):
        if _receipt(current) is not None:
            message = "Retired captures cannot support a new content review"
            raise NativeError(message)


def _registered_evidence_owners(directory: Path) -> set[Path]:
    owners: set[Path] = set()
    for current in (directory, *directory.parents):
        marker = current / "artifact-owner.json"
        if not marker.exists() and not marker.is_symlink():
            continue
        owner = _read(marker)
        pin = current.lstat()
        if owner.get("directory") != str(current) or owner.get("pin") != [
            pin.st_dev,
            pin.st_ino,
        ]:
            # Copied history is not an owner; explicit source edges still apply.
            continue
        retention_registration(current)
        owners.add(current)
    return owners


def _bound_evidence_origins(
    directory: Path, bindings: Mapping[str, object]
) -> Iterator[Path]:
    for binding in bindings.values():
        entry = record(binding)
        if "retired_origin" in entry:
            yield Path(text(record(entry["retired_origin"]).get("report")))
        elif "path" in entry:
            yield _relative(directory, entry["path"])


def _document_origins(directory: Path, document: Path) -> list[Path]:
    value = _read(document)
    pending: list[Path] = []
    for key in (
        "shared_run_report",
        "review_source_report",
        "original_session_path",
        "source_report",
    ):
        origin = value.get(key)
        if isinstance(origin, str):
            reference = Path(origin)
            if not reference.is_absolute() or ".." in reference.parts:
                message = "Evidence consumer origin is not an original absolute path"
                raise NativeError(message)
            pending.append(reference)
    composition = value.get("composition")
    if isinstance(composition, dict):
        pending.extend(
            Path(text(item)) for item in sequence(composition.get("from_runs"))
        )
    phases = value.get("phases")
    if isinstance(phases, dict):
        pending.extend(
            _relative(directory, phase["evidence"])
            for phase in phases.values()
            if isinstance(phase, dict) and isinstance(phase.get("evidence"), str)
        )
    review = value.get("review_origin")
    if isinstance(review, dict) and isinstance(review.get("source_report"), str):
        pending.append(Path(text(review["source_report"])))
    bindings = value.get("report_evidence")
    if isinstance(bindings, dict):
        pending.extend(_bound_evidence_origins(directory, bindings))
    return pending


def _evidence_owners(paths: Sequence[Path]) -> tuple[Path, ...]:
    """Discover bounded original owners and explicitly named evidence origins."""
    pending = list(paths)
    visited: set[Path] = set()
    owners: set[Path] = set()
    while pending:
        path = pending.pop().absolute()
        if path in visited:
            continue
        if len(visited) >= _MAX_HISTORY_OWNERS:
            message = "Evidence consumer origin inventory exceeds its bound"
            raise NativeError(message)
        visited.add(path)
        directory = path if path.is_dir() else path.parent
        owners.update(_registered_evidence_owners(directory))
        documents = (directory / "run-context.json",) + (
            (path,) if path.is_file() and path.suffix == ".json" else ()
        )
        for document in documents:
            if document.exists():
                pending.extend(_document_origins(directory, document))
        pending.extend(
            candidate
            for name in ("report.json", "session-report.json")
            if (candidate := directory / name).exists() and candidate not in visited
        )
    return tuple(sorted(owners))


@contextmanager
def protect_evidence(
    paths: Sequence[Path], *, exclusive: bool = False
) -> Iterator[None]:
    """Hold original supported owner shared locks during effectful consumers.

    Unregistered history and copied registrations cannot be retired and are not
    adopted here. This creates no files or authority. Report/list never call it.
    """
    with ExitStack() as stack:
        for directory in _evidence_owners(paths):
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


@contextmanager
def review_artifacts(
    source: Path, case_id: str
) -> Iterator[tuple[Artifacts, "RunContext"]]:
    """Create a durable review workflow sharing original physical quotas."""
    from batocera_gow.host.integration_results import RunContext  # noqa: PLC0415 - context registration uses this module.

    original = _read(source.parent / "run-context.json")
    with (
        Artifacts.reopen_retention(source.parent) as parent,
        Artifacts(
            root=parent.path,
            run_id=uuid.uuid4().hex,
            parent=parent,
            case_id=parent.case_id or parent.path.name,
        ) as artifacts,
    ):
        context = RunContext(
            artifacts,
            {
                **{
                    key: original.get(key)
                    for key in (
                        "image",
                        "build_id",
                        "selection",
                        "inventory",
                        "selectors",
                        "target",
                        "target_kind",
                        "target_identity",
                        "local_namespace",
                        "host_root",
                        "configuration",
                        "mode",
                    )
                },
                "shared_run_report": original.get("shared_run_report"),
                "review_source_case": case_id,
                "review_source_report": str(source.absolute()),
                "owned_requests": {},
                "case_directories": [],
                "parent_case_directories": [],
            },
        )
        context.entered(
            "review-copy",
            stage="review",
            case_id=case_id,
            facts={"source": str(source.absolute())},
        )
        workflow_retention(
            artifacts=artifacts,
            project_root=Path.cwd(),
            environment=os.environ,
        )
        try:
            yield artifacts, context
            workflow_retention(
                artifacts=artifacts,
                project_root=Path.cwd(),
                environment=os.environ,
            )
        except BaseException as error:
            try:
                context.failed("review", error)
                context.settled("failed", cleanup_complete=True)
            except (OSError, NativeError) as checkpoint_error:
                error.add_note(
                    "Review failure checkpoint was not published: "
                    + type(checkpoint_error).__name__
                )
            raise
        finally:
            context.close()


@dataclass(frozen=True)
class UseObservation:
    """Fresh actual resource visibility supplied by the authorized workflow."""

    complete: bool
    protected: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject truthy nonboolean visibility and unbounded protection facts."""
        if (
            type(self.complete) is not bool
            or len(self.protected) > _MAX_PROTECTION_REASONS
            or any(
                not isinstance(reason, str)
                or not reason
                or len(reason) > _MAX_PROTECTION_REASON_LENGTH
                for reason in self.protected
            )
        ):
            message = "Invalid actual diagnostic resource observation"
            raise NativeError(message)


@dataclass
class _OriginalResources:
    """Accumulate the original allocation and separate upload epochs unchanged."""

    originals: dict[str, dict[str, object]] = field(default_factory=dict)
    uploads: dict[str, dict[str, object]] = field(default_factory=dict)
    local_paths: list[Path] = field(default_factory=list)
    parent_roots: list[object] = field(default_factory=list)


class AuthorizedUseObserver:
    """Inspect original resources only through the current authorized transport.

    Saved requests identify what to inspect, never grant authority. Review-only
    invocations with no fresh target grant defer instead of replaying old grants.
    """

    def __init__(
        self,
        *,
        references: ReferenceScanner,
        request: Callable[[dict[str, object], float], dict[str, object]] | None,
        target: str | None,
        target_kind: str | None,
        host_root: str | None,
    ) -> None:
        """Borrow the current transport and its separately granted target scope."""
        self.references = references
        self.request = request
        self.target = target
        self.target_kind = target_kind
        self.host_root = host_root

    def _admit_rows(
        self,
        *,
        saved: Mapping[str, object],
        rows: Sequence[object],
        resources: _OriginalResources,
    ) -> UseObservation | None:
        for value in rows:
            original = record(value)
            if (
                original.get("target") != self.target
                or original.get("target_kind") != self.target_kind
                or original.get("host_root") != self.host_root
            ):
                return UseObservation(
                    complete=False,
                    protected=("original-resource-request-authority-differs",),
                )
            case_id = text(original.get("case_id"))
            previous = resources.originals.get(case_id)
            if previous is not None and not _same(previous, original):
                return UseObservation(
                    complete=False, protected=("contradictory-original-resource-pins",)
                )
            resources.originals[case_id] = original
            owners = [
                record(item)
                for item in record(saved.get("owned_requests")).values()
                if record(item).get("case_id") == case_id
            ]
            if len(owners) > 1:
                return UseObservation(
                    complete=False, protected=("ambiguous-original-upload-authority",)
                )
            snapshot = saved.get("retention_snapshot")
            if owners and isinstance(snapshot, dict):
                upload: dict[str, object] = {
                    "request": owners[0],
                    "snapshot": snapshot,
                }
                if case_id in resources.uploads and not _same(
                    resources.uploads[case_id], upload
                ):
                    return UseObservation(
                        complete=False,
                        protected=("contradictory-original-upload-pins",),
                    )
                resources.uploads[case_id] = upload
        return None

    @staticmethod
    def _collect_local(
        saved: Mapping[str, object], resources: _OriginalResources
    ) -> UseObservation | None:
        for name in ("development", "development_workspace"):
            value = saved.get(name)
            if not isinstance(value, dict):
                continue
            pin = value.get("pin")
            path = Path(text(value.get("path")))
            if (
                not path.is_absolute()
                or ".." in path.parts
                or not isinstance(pin, list)
                or len(pin) != _SNAPSHOT_PIN_FIELDS
                or any(type(item) is not int for item in pin)
            ):
                return UseObservation(
                    complete=False,
                    protected=("original-local-snapshot-pins-unavailable",),
                )
            resources.local_paths.append(path)
            try:
                path.lstat()
            except FileNotFoundError:
                pass
            else:
                return UseObservation(
                    complete=True, protected=("original-local-snapshot-present",)
                )
        return None

    def _admit_context(
        self, saved: Mapping[str, object], resources: _OriginalResources
    ) -> UseObservation | None:
        if (
            saved.get("target") != self.target
            or saved.get("target_kind") != self.target_kind
            or saved.get("host_root") != self.host_root
        ):
            return UseObservation(
                complete=False,
                protected=("original-resource-origin-authority-differs",),
            )
        rows = saved.get("retention_originals")
        if not isinstance(rows, list):
            return UseObservation(
                complete=False, protected=("original-resource-pins-unavailable",)
            )
        roots = saved.get("retention_parent_roots", [])
        if not isinstance(roots, list) or len(roots) != len(
            sequence(saved.get("parent_case_directories", []))
        ):
            return UseObservation(
                complete=False, protected=("original-parent-resource-pins-unavailable",)
            )
        resources.parent_roots.extend(roots)
        refused = self._admit_rows(saved=saved, rows=rows, resources=resources)
        if refused is not None:
            return refused
        return None

    @staticmethod
    def _enqueue_origins(
        root: Path,
        saved: Mapping[str, object],
        pending: list[tuple[Path, Mapping[str, object]]],
    ) -> UseObservation | None:
        for key in ("review_source_report", "original_session_path"):
            origin = saved.get(key)
            if isinstance(origin, str):
                source = Path(origin)
                if not source.is_absolute() or ".." in source.parts:
                    return UseObservation(
                        complete=False, protected=("invalid-original-resource-origin",)
                    )
                pending.append(
                    (source.parent, _read(source.parent / "run-context.json"))
                )
        for name in sequence(saved.get("case_directories", [])):
            child = _relative(root, name)
            pending.append((child, _read(child / "run-context.json")))
        return None

    def _collect_originals(
        self,
        directory: Path,
        context: Mapping[str, object],
        resources: _OriginalResources,
    ) -> UseObservation | None:
        pending = [(directory, context)]
        seen: set[Path] = set()
        while pending:
            root, saved = pending.pop()
            if root in seen:
                continue
            if len(seen) >= _MAX_NESTED_OWNERS:
                return UseObservation(
                    complete=False, protected=("invalid-original-resource-context",)
                )
            seen.add(root)
            refused = self._admit_context(saved, resources)
            if refused is not None:
                return refused
            refused = self._enqueue_origins(root=root, saved=saved, pending=pending)
            if refused is not None:
                return refused
            refused = self._collect_local(saved, resources)
            if refused is not None:
                return refused
        return None

    @staticmethod
    def _observed_use(observed: Mapping[str, object]) -> tuple[bool, list[str]]:
        if type(observed.get("complete")) is not bool or not isinstance(
            observed.get("protected"), list
        ):
            message = "Malformed original-resource observation"
            raise NativeError(message)
        return observed["complete"] is True, [
            text(item) for item in sequence(observed["protected"])
        ]

    def _inspect_originals(self, resources: _OriginalResources) -> UseObservation:
        if self.request is None:
            return UseObservation(
                complete=False,
                protected=("fresh-original-target-authority-unavailable",),
            )
        reasons: set[str] = set()
        complete = True
        for original in resources.originals.values():
            request = dict(original)
            request.update(
                action="retention_inspect", run_id=original["case_id"], timeout=14.0
            )
            request["retention_parent_roots"] = resources.parent_roots
            current_upload = resources.uploads.get(text(original["case_id"]))
            if current_upload is not None:
                captured = record(
                    record(current_upload["request"]).get("configuration")
                )
                request.update(
                    retention_original=original,
                    retention_upload=current_upload,
                    development_snapshot=captured.get("development_snapshot"),
                    development_mounts=captured.get("development_mounts"),
                    retention_snapshot=current_upload["snapshot"],
                    retention_resources={
                        **record(original.get("retention_resources")),
                        "development_snapshot": captured.get("development_snapshot"),
                    },
                )
            try:
                observed = self.request(request, 15.0)
                current_complete, current_reasons = self._observed_use(observed)
                complete = complete and current_complete
                reasons.update(current_reasons)
            except (OSError, NativeError, ValueError, TypeError):
                complete = False
                reasons.add("original-resource-visibility-unavailable")
        return UseObservation(complete=complete, protected=tuple(sorted(reasons)))

    def __call__(
        self, directory: Path, context: Mapping[str, object]
    ) -> UseObservation:
        """Reconcile bounded original identities without trusting cleanup flags."""
        if (
            self.request is None
            or context.get("target") != self.target
            or context.get("target_kind") != self.target_kind
            or context.get("host_root") != self.host_root
        ):
            return UseObservation(
                complete=False,
                protected=("fresh-original-target-authority-unavailable",),
            )
        resources = _OriginalResources()
        refused = self._collect_originals(
            directory=directory, context=context, resources=resources
        )
        if refused is not None:
            return refused
        if not resources.originals:
            return UseObservation(
                complete=False, protected=("original-resource-observation-unavailable",)
            )
        if resources.local_paths:
            protected = self.references.protected(resources.local_paths)
            if protected:
                return UseObservation(
                    complete=False, protected=tuple(sorted(set(protected.values())))
                )
        return self._inspect_originals(resources)


# Each dependency carries caller-owned policy, transport or resource authority.
def workflow_retention(  # noqa: PLR0913
    *,
    artifacts: Artifacts,
    project_root: Path,
    environment: Mapping[str, str],
    request: Callable[[dict[str, object], float], dict[str, object]] | None = None,
    target: str | None = None,
    target_kind: str | None = None,
    host_root: str | None = None,
    references: ReferenceScanner | None = None,
) -> list[dict[str, object]]:
    """Apply the owned lifecycle policy with fresh current authority, or defer.

    This is an effectful workflow hook, never a report/list/composition reader.
    No saved grant is replayed. Missing resource visibility remains an explicit
    per-owner deferral. Caller owns authorization for the current transport.
    """
    references = references or ReferenceScanner(
        root=project_root,
        docker=docker_command(environment),
        environment=environment,
    )
    observer = AuthorizedUseObserver(
        references=references,
        request=request,
        target=target,
        target_kind=target_kind,
        host_root=host_root,
    )
    active = artifacts if artifacts.descriptor >= 0 else None
    return DiagnosticRetention(
        policy=RetentionPolicy(),
        references=references,
        observe=observer,
        active_artifacts=active,
        now=time.time,
    ).workflow_pass(artifacts.history_root)


class DiagnosticRetention:
    """Retire registered owned evidence under existing publication/quota locks."""

    def __init__(
        self,
        *,
        policy: RetentionPolicy,
        references: ReferenceScanner,
        observe: Callable[[Path, Mapping[str, object]], UseObservation],
        now: Callable[[], float] = time.time,
        active_artifacts: Artifacts | None = None,
    ) -> None:
        """Borrow actual reference/resource inspectors, with an injectable clock."""
        self.policy = policy
        self.references = references
        self.observe = observe
        self.now = now
        self.active_artifacts = active_artifacts

    def workflow_pass(self, history_root: Path) -> list[dict[str, object]]:
        """Settle registered history at an explicitly authorized lifecycle hook.

        Call at start/finalization, between cases, and effectful review/cleanup.
        This never runs on a timer. Unknown/historical roots are not adopted.
        Resource visibility is obtained independently for every original owner.
        """
        history_root = history_root.absolute()
        root = open_directory(history_root)
        try:
            metadata = os.fstat(root)
            if metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
                message = "Unsafe diagnostic retention history root"
                raise NativeError(message)
            with os.scandir(root) as entries:
                names = [entry.name for entry in entries]
            if len(names) > _MAX_HISTORY_OWNERS:
                message = "Diagnostic history inventory exceeds its finite bound"
                raise NativeError(message)
            candidates = [
                history_root / name
                for name in sorted(names)
                if len(name) == _OWNER_TOKEN_LENGTH
                and all(character in "0123456789abcdef" for character in name)
            ]
        finally:
            os.close(root)
        results: list[dict[str, object]] = []
        visited: set[Path] = set()

        def visit(directory: Path, depth: int) -> None:
            if (
                directory in visited
                or depth >= _MAX_ORIGIN_DEPTH
                or len(visited) >= _MAX_HISTORY_OWNERS
            ):
                message = "Cyclic or excessive owned diagnostic history"
                raise NativeError(message)
            visited.add(directory)
            if self.active_artifacts is not None and (
                self.active_artifacts.path.is_relative_to(directory)
                or directory.is_relative_to(self.active_artifacts.path)
            ):
                results.append(
                    {
                        "directory": str(directory),
                        "status": "deferred",
                        "reason": "active-publisher",
                    }
                )
                return
            try:
                for child in self._history_children(directory, history_root):
                    visit(child, depth + 1)
                result = self._retire_history_owner(directory)
            except (OSError, NativeError, ValueError, TypeError) as error:
                result = {
                    "status": "deferred",
                    "reason": "unsafe-or-unavailable-owner",
                    "error": type(error).__name__,
                }
            results.append({"directory": str(directory), **result})

        for directory in candidates:
            visit(directory, 0)
        return results

    @staticmethod
    def _history_children(directory: Path, history_root: Path) -> tuple[Path, ...]:
        owner = _read(directory / "artifact-owner.json")
        pin = directory.lstat()
        registered_history = Path(text(owner.get("history_root")))
        if (
            type(owner.get("schema")) is not int
            or owner.get("schema") != RETENTION_OWNER_SCHEMA
            or owner.get("directory") != str(directory)
            or owner.get("pin") != [pin.st_dev, pin.st_ino]
            or not registered_history.is_relative_to(history_root)
            or not directory.is_relative_to(registered_history)
        ):
            message = "Diagnostic owner belongs to another history"
            raise NativeError(message)
        return tuple(
            child
            for child in sorted(directory.iterdir())
            if len(child.name) == _OWNER_TOKEN_LENGTH
            and all(character in "0123456789abcdef" for character in child.name)
            and (child / "artifact-owner.json").exists()
        )

    def _retire_history_owner(self, directory: Path) -> dict[str, object]:
        context = _read(directory / "run-context.json")
        report_path: Path | None = None
        if context.get("status") == "passed":
            reports = [
                directory / name
                for name in ("session-report.json", "report.json")
                if (directory / name).exists()
            ]
            if len(reports) != 1:
                message = "Successful diagnostic owner has ambiguous original reports"
                raise NativeError(message)
            report_path = reports[0]
        return self.retire(directory, report_path=report_path)

    def preview(self, directory: Path) -> dict[str, object]:
        """Read eligibility and typed retirement state without effects or queries."""
        return preview_retention(directory, policy=self.policy, now=self.now())

    def _guard_publishers(
        self, *, stack: ExitStack, artifacts: Artifacts, owner: Mapping[str, object]
    ) -> tuple[list[tuple[Artifacts, int]], str | None]:
        directory = artifacts.path
        publishers = [artifacts]
        run_directory = Path(text(record(owner.get("run_owner")).get("directory")))
        if run_directory != directory:
            run_artifacts = stack.enter_context(
                Artifacts.reopen_retention(run_directory)
            )
            shared_quota = os.dup(artifacts.quota_descriptor)
            os.close(run_artifacts.quota_descriptor)
            run_artifacts.quota_descriptor = shared_quota
            publishers.append(run_artifacts)
        guards: list[tuple[Artifacts, int]] = []
        for publisher in reversed(publishers):
            original_owner = _read(publisher.path / "artifact-owner.json")
            original_context = _read(publisher.path / "run-context.json")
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
                self.policy.eligibility(
                    original_context, now=self.now(), reviewed=False
                )
                == "deferred-unknown-clock"
            ):
                return guards, "deferred-unknown-clock"
        return guards, None

    def _retire_inactive(
        self,
        *,
        artifacts: Artifacts,
        context: Mapping[str, object],
        owner: Mapping[str, object],
        guards: Sequence[tuple[Artifacts, int]],
        report_path: Path | None,
    ) -> dict[str, object]:
        directory = artifacts.path
        observation = self._observe(guards)
        if not observation.complete or observation.protected:
            return {
                "status": "deferred",
                "reason": "unknown-or-active-resource",
                "protected": list(observation.protected),
            }
        with artifacts.retention_transaction():
            protected = self._references(guards)
        if protected:
            return {
                "status": "deferred",
                "reason": "actual-reference",
                "references": list(protected.values()),
            }
        existing = directory / "retention-completion.json"
        if existing.exists() or existing.is_symlink():
            return self._reconcile_intent(
                artifacts=artifacts,
                context=context,
                guards=guards,
            )
        report_path, report, assessments, cases = _admit_original_report(
            directory, context=context, report_path=report_path
        )
        reviewed = _reviewed(report)
        reason = self.policy.eligibility(
            context=context, now=self.now(), reviewed=reviewed, reconciled=True
        )
        if reason not in ("reviewed-success", "expired"):
            return {"status": "deferred", "reason": reason}
        with artifacts.retention_transaction():
            files, children = self._inventory(directory)
            operation = uuid.uuid4().hex
            completion = {
                "schema": SCHEMA,
                "manifest_version": MANIFEST_VERSION,
                "operation": operation,
                "directory": str(directory),
                "owner": owner,
                "reason": reason,
                "ended_utc": context.get("ended_utc"),
                "last_activity_utc": context.get("last_activity_utc"),
                "report_name": report_path.name if report_path is not None else None,
                "report": report if reviewed else None,
                "context": context,
                "cases": cases,
                "files": files,
                "preservation_assessments": assessments,
                "children": list(children),
            }
            self._publish(artifacts, "retention-completion.json", completion)
            self._publish(
                artifacts,
                "retention-intent.json",
                {
                    "schema": SCHEMA,
                    "operation": operation,
                    "files": files,
                    "children": list(children),
                },
            )
            return self._delete_recorded(
                artifacts,
                completion=completion,
                guards=guards,
            )

    def retire(
        self, directory: Path, *, report_path: Path | None = None
    ) -> dict[str, object]:
        """Apply only after fresh owner, actual resources and consumer checks.

        The caller must hold fresh workflow authorization for the saved target.
        This method grants none and never queries a target to fabricate proof.
        Failed publication blocks deletion. Partial outcomes remain partial.
        """
        directory = directory.absolute()
        try:
            completed = _receipt(directory)
        except RetirementIncompleteError:
            completed = None
        if completed is not None:
            return _read(directory / "retention-outcome.json")
        with ExitStack() as stack:
            artifacts = stack.enter_context(Artifacts.reopen_retention(directory))
            context = _read(directory / "run-context.json")
            owner = _read(directory / "artifact-owner.json")
            guards, refused = self._guard_publishers(
                stack=stack, artifacts=artifacts, owner=owner
            )
            if refused is not None:
                return {"status": "deferred", "reason": refused}
            return self._retire_inactive(
                artifacts=artifacts,
                context=context,
                owner=owner,
                guards=guards,
                report_path=report_path,
            )

    def _reconcile_intent(
        self,
        artifacts: Artifacts,
        *,
        context: Mapping[str, object],
        guards: Sequence[tuple[Artifacts, int]],
    ) -> dict[str, object]:
        """Reconcile only an original durable intent after fresh actual non-use."""
        completion = _read(artifacts.path / "retention-completion.json")
        _require_published(artifacts.path, "retention-completion.json")
        if (
            type(completion.get("schema")) is not int
            or completion.get("schema") != SCHEMA
            or completion.get("directory") != str(artifacts.path)
            or not _same(
                completion.get("owner"), _read(artifacts.path / "artifact-owner.json")
            )
            or not _same(completion.get("context"), dict(context))
            or completion.get("reason") not in ("expired", "reviewed-success")
        ):
            message = "Unsupported interrupted diagnostic retirement"
            raise NativeError(message)
        outcome = artifacts.path / "retention-outcome.json"
        if outcome.exists() or outcome.is_symlink():
            _require_published(artifacts.path, "retention-outcome.json")
            observed = _read(outcome)
            if (
                type(observed.get("schema")) is not int
                or observed.get("schema") != SCHEMA
                or observed.get("operation") != completion.get("operation")
                or observed.get("status") not in ("retired", "partial")
            ):
                message = "Unsupported observed diagnostic retirement outcome"
                raise NativeError(message)
            if observed.get("status") == "retired":
                _receipt(artifacts.path)
                return observed
        intent_path = artifacts.path / "retention-intent.json"
        expected = {
            "schema": SCHEMA,
            "operation": completion.get("operation"),
            "files": completion.get("files"),
            "children": completion.get("children"),
        }
        with artifacts.retention_transaction():
            if intent_path.exists() or intent_path.is_symlink():
                _require_published(artifacts.path, "retention-intent.json")
                if not _same(_read(intent_path), expected):
                    message = "Interrupted diagnostic intent differs"
                    raise NativeError(message)
            else:
                # Completion alone never authorized unlinking. Before creating
                # the first intent, every planned original must still exist.
                files, children = self._inventory(artifacts.path)
                if not _same(files, completion.get("files")) or not _same(
                    list(children), completion.get("children")
                ):
                    message = "Original diagnostic inventory changed before intent"
                    raise NativeError(message)
                self._publish(artifacts, "retention-intent.json", expected)
            return self._delete_recorded(
                artifacts,
                completion=completion,
                guards=guards,
            )

    def _delete_recorded(
        self,
        artifacts: Artifacts,
        *,
        completion: Mapping[str, object],
        guards: Sequence[tuple[Artifacts, int]],
    ) -> dict[str, object]:
        """Reinspect actual references under locks, then unlink only pinned files."""
        directory = artifacts.path
        self._inventory(
            directory, missing_allowed=frozenset(record(completion.get("files")))
        )
        observation = self._observe(guards)
        protected = self._references(guards)
        if protected or not observation.complete or observation.protected:
            return {
                "status": "deferred",
                "reason": "fresh-non-use-not-established",
                "references": list(protected.values()),
                "protected": list(observation.protected),
            }
        removed: list[str] = []
        failures: list[dict[str, object]] = []
        for name, pin in record(completion.get("files")).items():
            try:
                check_artifact_path(artifacts)
                self._unlink(directory, name, pin)
            except FileNotFoundError:
                # Only a durable original intent permits reconciliation of an
                # already absent member. No new acceptance is inferred here.
                removed.append(name)
            except (OSError, NativeError) as error:
                failures.append(
                    {
                        "file": name,
                        "error": type(error).__name__,
                        "errno": getattr(error, "errno", None),
                        "message": str(error)[:512],
                    }
                )
            else:
                removed.append(name)
        previous_path = directory / "retention-outcome.json"
        previous = _read(previous_path) if previous_path.exists() else {}
        attempt = previous.get("attempt", 0)
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt < 0:
            message = "Invalid diagnostic retirement attempt counter"
            raise NativeError(message)
        original_failure = directory / "retention-original-failure.json"
        if failures and not original_failure.exists():
            self._publish(
                artifacts,
                "retention-original-failure.json",
                {
                    "schema": SCHEMA,
                    "operation": completion.get("operation"),
                    "failures": failures,
                    "observed_utc": self.now(),
                },
            )
        if original_failure.exists():
            _require_published(directory, original_failure.name)
        outcome = {
            "schema": SCHEMA,
            "operation": completion.get("operation"),
            "status": "partial" if failures else "retired",
            "removed": removed,
            "failures": failures,
            "observed_utc": self.now(),
            "attempt": attempt + 1,
            "original_failure": original_failure.name
            if original_failure.exists()
            else None,
        }
        artifacts.refresh_retention_usage()
        self._publish(
            artifacts=artifacts,
            name="retention-outcome.json",
            value=outcome,
            update=previous_path.exists(),
        )
        return outcome

    def _observe(self, guards: Sequence[tuple[Artifacts, int]]) -> UseObservation:
        """Reconcile every original scope, not an inferred empty leaf claim."""
        observations = [
            self.observe(publisher.path, _read(publisher.path / "run-context.json"))
            for publisher, _foreground in guards
        ]
        return UseObservation(
            complete=all(observation.complete for observation in observations),
            protected=tuple(
                sorted(
                    {
                        reason
                        for observation in observations
                        for reason in observation.protected
                    }
                )
            ),
        )

    def _references(self, guards: Sequence[tuple[Artifacts, int]]) -> dict[Path, str]:
        """Exempt exact locked descriptors; include the original shared run."""
        candidates = tuple(publisher.path for publisher, _foreground in guards)
        descriptors: tuple[int, ...] = tuple(
            descriptor
            for publisher, foreground in guards
            for descriptor in (
                publisher.descriptor,
                publisher.history_descriptor,
                publisher.quota_descriptor,
                foreground,
            )
        )
        if self.active_artifacts is not None and not any(
            self.active_artifacts.path.is_relative_to(path) for path in candidates
        ):
            try:
                active = self.active_artifacts.retention_handles()
            except NativeError:
                return self.references.protected(
                    candidates, retention_descriptors=descriptors
                )
            held = guards[0][0].quota_descriptor
            active_quota = os.fstat(active[2])
            held_quota = os.fstat(held)
            if (active_quota.st_dev, active_quota.st_ino) == (
                held_quota.st_dev,
                held_quota.st_ino,
            ):
                descriptors += (active[0], active[1], held, active[3])
        return self.references.protected(candidates, retention_descriptors=descriptors)

    @staticmethod
    def _publish(
        artifacts: Artifacts,
        name: str,
        value: Mapping[str, object],
        *,
        update: bool = False,
    ) -> None:
        data = json.dumps(value, sort_keys=True).encode() + b"\n"
        if len(data) > MAX_RECEIPT_BYTES:
            message = "Compact diagnostic retention receipt exceeds its bound"
            raise NativeError(message)
        if update:
            if name != "retention-outcome.json":
                message = "Only observed diagnostic availability may be updated"
                raise NativeError(message)
            _require_published(artifacts.path, name)
            artifacts.replace_retention_outcome(data)
        else:
            artifacts.put(name, data)

    @staticmethod
    def _safe_inventory_members(descriptor: int, names: Sequence[str]) -> None:
        for name in names:
            metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            if (
                metadata.st_uid != os.getuid()
                or metadata.st_mode & 0o077
                or not (
                    stat.S_ISREG(metadata.st_mode) or stat.S_ISDIR(metadata.st_mode)
                )
            ):
                message = "Unsafe or foreign diagnostic retirement member"
                raise NativeError(message)
            if stat.S_ISREG(metadata.st_mode) and metadata.st_nlink != 1:
                message = "Linked diagnostic retirement member refused"
                raise NativeError(message)

    @staticmethod
    def _nested_retired_owner(directory: Path, child: Path) -> bool:
        marker = child / "artifact-owner.json"
        try:
            child_owner = _read(marker)
        except NativeError:
            try:
                marker.lstat()
            except FileNotFoundError:
                return False
            raise
        child_pin = child.lstat()
        history_root = Path(text(child_owner.get("history_root")))
        outer_history = Path(
            text(_read(directory / "artifact-owner.json").get("history_root"))
        )
        if not child.is_relative_to(history_root) or not history_root.is_relative_to(
            outer_history
        ):
            message = "Nested diagnostic owner history escapes its original scope"
            raise NativeError(message)
        history = open_directory(history_root)
        try:
            history_pin = os.fstat(history)
        finally:
            os.close(history)
        if (
            child_owner.get("directory") != str(child)
            or child_owner.get("pin") != [child_pin.st_dev, child_pin.st_ino]
            or child_owner.get("history_pin")
            != [history_pin.st_dev, history_pin.st_ino]
            or _receipt(child) is None
        ):
            message = "Nested registered evidence must settle retention first"
            raise NativeError(message)
        return True

    @staticmethod
    def _inventory_member_pin(descriptor: int, name: str) -> dict[str, object]:
        metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        parent_pin = os.fstat(descriptor)
        return {
            "file": [
                metadata.st_dev,
                metadata.st_ino,
                metadata.st_size,
                metadata.st_mtime_ns,
            ],
            "parent": [parent_pin.st_dev, parent_pin.st_ino],
        }

    @staticmethod
    def _inventory(
        directory: Path, *, missing_allowed: frozenset[str] = frozenset()
    ) -> tuple[dict[str, object], tuple[str, ...]]:
        _owner, members = retention_registration(directory)
        files: dict[str, object] = {}
        children: list[str] = []
        root = open_directory(directory)
        try:
            for parent, directories, names, descriptor in os.fwalk(
                ".", dir_fd=root, follow_symlinks=False, onerror=_unavailable
            ):
                DiagnosticRetention._safe_inventory_members(
                    descriptor, (*directories, *names)
                )
                for name in tuple(directories):
                    child = directory / parent / name
                    if DiagnosticRetention._nested_retired_owner(directory, child):
                        directories.remove(name)
                        children.append(child.relative_to(directory).as_posix())
                for name in names:
                    relative = (Path(parent) / name).as_posix().removeprefix("./")
                    if name not in {
                        "retention-members.json",
                        ".foreground-owner",
                        "retention-completion.json",
                        "retention-intent.json",
                        "retention-outcome.json",
                    }:
                        expected = DiagnosticRetention._inventory_member_pin(
                            descriptor, name
                        )
                        declared = record(members.get(relative, {}))
                        if not _same(
                            {
                                "file": declared.get("file"),
                                "parent": declared.get("parent"),
                            },
                            expected,
                        ):
                            message = "Unknown or changed diagnostic publication member"
                            raise NativeError(message)
                    if (
                        name in _RECEIPTS
                        or name.startswith(".")
                        or name.endswith(("-selection.json", "-qualification.json"))
                    ):
                        continue
                    files[relative] = DiagnosticRetention._inventory_member_pin(
                        descriptor, name
                    )
        finally:
            os.close(root)
        for name, member_pin in members.items():
            if name in missing_allowed or any(
                Path(name).is_relative_to(child) for child in children
            ):
                continue
            _verify_member(directory, name, member_pin)
        return dict(sorted(files.items())), tuple(sorted(children))

    @staticmethod
    def _unlink(directory: Path, name: str, pin: object) -> None:
        path = _relative(directory, name)
        parent = open_directory(path.parent)
        try:
            metadata = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            expected = record(pin)
            parent_pin = os.fstat(parent)
            if (
                [parent_pin.st_dev, parent_pin.st_ino] != expected.get("parent")
                or [
                    metadata.st_dev,
                    metadata.st_ino,
                    metadata.st_size,
                    metadata.st_mtime_ns,
                ]
                != expected.get("file")
                or not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or metadata.st_mode & 0o077
                or metadata.st_nlink != 1
            ):
                message = "Diagnostic artifact replaced before retirement"
                raise NativeError(message)
            os.unlink(path.name, dir_fd=parent)
            os.fsync(parent)
        finally:
            os.close(parent)
