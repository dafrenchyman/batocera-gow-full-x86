"""Allowlisted shareable report projection and explicitly requested exclusive export."""

import json
import os
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.files import open_directory
from batocera_gow.common.records import record, sequence
from batocera_gow.runtime.integration_cases import get_case


def _public_cases(
    report: Mapping[str, object], outcomes: set[str]
) -> list[dict[str, object]]:
    """Project known case IDs, dispositions and declared successful stage names."""
    rows: list[dict[str, object]] = []
    for item in sequence(report.get("cases", [])):
        row = record(item)
        identifier = row.get("case_id")
        if not isinstance(identifier, str):
            continue
        try:
            definition = get_case(identifier)
        except ValueError:
            continue
        safe: dict[str, object] = {"case_id": definition.id}
        for key in ("status", "behavior", "diagnostics", "visual_acceptance"):
            value = row.get(key)
            if isinstance(value, str) and value in outcomes:
                safe[key] = value
        stages = row.get("reached_stages")
        if isinstance(stages, list):
            safe["reached_stages"] = [
                stage
                for stage in stages
                if isinstance(stage, str) and stage in definition.successful_stages()
            ]
        rows.append(safe)
    return rows


def public_summary(report: dict[str, object]) -> dict[str, object]:
    """Export safe known values only, never arbitrary nested report content."""
    outcomes = {
        "passed",
        "failed",
        "blocked",
        "interrupted",
        "incomplete",
        "not-run",
        "inapplicable",
        "visual review pending",
        "not-due",
        "accepted",
        "unreviewed",
        "not-required",
        "not-started",
    }
    result: dict[str, object] = {
        key: report.get(key) is True
        for key in ("acceptance_complete", "cleanup_complete", "evidence_complete")
    }
    for key, pattern in (
        ("image", r"sha256:[a-f0-9]{64}"),
        ("build_id", r"[a-f0-9]{32}"),
    ):
        value = report.get(key)
        if isinstance(value, str) and re.fullmatch(pattern, value):
            result[key] = value
    for key in ("schema", "manifest_version"):
        if type(report.get(key)) is int:
            result[key] = report[key]
    for key, allowed in (
        ("status", outcomes),
        ("mode", {"packaged", "development"}),
        ("debug", {"0", "1"}),
    ):
        value = report.get(key)
        if isinstance(value, str) and value in allowed:
            result[key] = value
    result["cases"] = _public_cases(report, outcomes)
    return result


def export_public_summary(path: Path, report: dict[str, object]) -> None:
    """Exclusively write only the public allowlist to an explicit existing parent.

    The caller must request this output. Reporting/composition without export
    opens no writable descriptors and creates no locks or evidence records.
    """
    payload = (
        json.dumps(public_summary(report), indent=2, sort_keys=True).encode() + b"\n"
    )
    parent = open_directory(path.absolute().parent)
    try:
        descriptor = os.open(
            path.name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=parent,
        )
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(parent)
    finally:
        os.close(parent)
