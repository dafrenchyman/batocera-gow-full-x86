"""Copy declared original case evidence without ownership controls or later reviews."""

from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.session_summary import PARENT_CASE_REPORT

MAX_CASE_FILES = 4096


def case_directories(report: dict[str, object], *, parent_input: bool) -> set[str]:
    """Select only the original case-owned directory names."""
    return (
        {"cases"}
        if parent_input
        else {
            Path(text(record(value).get("artifact_directory"))).parts[0]
            for value in sequence(report.get("cases"))
        }
    )


def _copyable_member(path: Path, *, source: Path, reviewed: bool) -> Path | None:
    """Exclude ownership controls and later reviews without following links."""
    if path.is_symlink():
        message = "Saved case evidence traverses a link"
        raise NativeError(message)
    if path.is_dir():
        return None
    if path.suffix not in (
        ".json",
        ".jsonl",
        ".png",
        ".log",
        ".stdout",
        ".stderr",
        ".xml",
    ):
        return None
    relative = path.relative_to(source)
    excluded_owner = path.name in {
        "artifact-owner.json",
        "retention-members.json",
        "retention-completion.json",
        "retention-intent.json",
        "retention-outcome.json",
        "retention-original-failure.json",
    }
    hidden = any(part.startswith(".") for part in relative.parts)
    replaced_review = reviewed and relative.as_posix() in (
        "report.json",
        "run-context.json",
        "progress.json",
    )
    if (
        excluded_owner
        or hidden
        or replaced_review
        or relative.as_posix()
        in (
            PARENT_CASE_REPORT,
            "parent-input-report.json",
        )
    ):
        return None
    return relative


def copy_case(
    source: Path,
    artifacts: Artifacts,
    prefix: str,
    *,
    reviewed: bool,
    directories: set[str],
) -> None:
    """Copy only the declared original case tree, not later sibling reviews."""
    count = 0
    for child in source.iterdir():
        if child.is_symlink():
            message = "Saved case evidence traverses a link"
            raise NativeError(message)
        if child.is_dir() and child.name not in directories:
            continue
        paths = child.rglob("*") if child.is_dir() else (child,)
        for path in paths:
            count += 1
            if count > MAX_CASE_FILES:
                message = "Saved case file inventory exceeds its finite bound"
                raise NativeError(message)
            relative = _copyable_member(path=path, source=source, reviewed=reviewed)
            if relative is None:
                continue
            destination = (
                relative.as_posix()
                if not prefix
                else prefix + "/" + relative.as_posix()
            )
            artifacts.put_relative(destination, read_private_artifact(path))
