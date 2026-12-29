"""Resolve pinned whole-case origins with an explicitly supplied current reader."""

import json
from collections.abc import Callable, Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.retired import admit_retired_report
from batocera_gow.host.native.reports.saved_context import saved_context
from batocera_gow.host.native.reports.saved_contracts import ORIGIN_SCHEMA


def saved_case_origin(
    *,
    root: Path,
    binding: Mapping[str, object],
    case_id: str,
    read_current: Callable[[Path], dict[str, object]],
) -> Path:
    """Resolve one original relative case or exact validated retired owner.

    External origins are permitted only by this versioned prior-completion
    contract. They are never filesystem aliases, copied owner registrations or
    replacement lifecycle rows.
    """
    if "retired_origin" not in binding:
        if set(binding) != {"path", "pin"}:
            message = "Original session case has no private publication pin"
            raise NativeError(message)
        return retained_artifact_path(root, binding.get("path"))
    if set(binding) != {"retired_origin"}:
        message = "Ambiguous retained case origin binding"
        raise NativeError(message)
    origin = record(binding.get("retired_origin"))
    if (
        set(origin) != {"schema", "report", "case_id"}
        or type(origin.get("schema")) is not int
        or origin.get("schema") != ORIGIN_SCHEMA
        or origin.get("case_id") != case_id
    ):
        message = "Unsupported retained case origin binding"
        raise NativeError(message)
    path = Path(text(origin.get("report")))
    if not path.is_absolute() or ".." in path.parts:
        message = "Retained case origin must identify its exact original owner"
        raise NativeError(message)
    report = read_current(path)
    if (
        admit_retired_report(path=path, report=report, context=saved_context(path))
        is None
    ):
        message = "External case origin has no validated prior completion"
        raise NativeError(message)
    if not any(
        record(row).get("case_id") == case_id for row in sequence(report.get("cases"))
    ):
        message = "Retained case origin does not contain the whole selected case"
        raise NativeError(message)
    return path


def read_bound_case_report(
    *,
    root: Path,
    binding: Mapping[str, object],
    case_id: str,
    maximum: int = 16 * 1024**2,
    read_current: Callable[[Path], dict[str, object]],
) -> tuple[Path, dict[str, object]]:
    """Reopen one bounded original, without trusting a replacement at its path."""
    origin = saved_case_origin(
        root=root, binding=binding, case_id=case_id, read_current=read_current
    )
    pin = record(binding.get("pin")) if "path" in binding else None
    return origin, record(json.loads(read_private_artifact(origin, maximum, pin=pin)))


def bound_case_row(report: Mapping[str, object], identifier: str) -> dict[str, object]:
    """Require the original to identify exactly the bound whole case."""
    rows = sequence(report.get("cases"))
    if len(rows) == 1:
        row = record(rows[0])
        if row.get("case_id") == identifier:
            return row
    message = "Original session binding does not identify its whole case"
    raise NativeError(message)


def saved_report_path(path: Path) -> Path:
    """Resolve only fixed report names inside an explicitly selected run.

    No sibling runs, timestamps or newest-pass discovery are consulted.
    """
    if not path.is_dir():
        return path.absolute()
    for name in ("session-report.json", "report.json", "progress.json"):
        candidate = path / name
        if candidate.exists() or candidate.is_symlink():
            return candidate.absolute()
    message = "Explicit run has no retained report"
    raise NativeError(message)
