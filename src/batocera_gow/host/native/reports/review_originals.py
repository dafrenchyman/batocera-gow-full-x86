"""Bind saved reviews to their original private artifacts and selected inventory."""

import json
import re
from collections.abc import Callable
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.validation.captures import png_identity
from batocera_gow.host.qualification.parent_evidence import retained_parent_input
from batocera_gow.runtime.selection import ImageSelection

NATIVE_REPORT_SCHEMA = 3


def capture_origins(report: dict[str, object]) -> dict[str, Path]:
    """Bind every retained review byte to one explicit original case directory."""
    origins: dict[str, Path] = {}
    for value in sequence(report.get("cases")):
        row = record(value)
        relative = (
            Path()
            if report.get("schema") == 1
            else Path(text(row.get("artifact_directory")))
        )
        if relative.is_absolute() or ".." in relative.parts:
            message = "Reviewed artifacts escape their original case"
            raise NativeError(message)
        names = set(record(row.get("captures", {})))
        names.update(
            text(name)
            for name in record(
                record(row.get("evidence", {})).get("files", {})
            ).values()
        )
        for name in names:
            if re.fullmatch(r"[a-z0-9_-]+\.(json|png|log)", name) is None:
                message = "Unsafe reviewed artifact name"
                raise NativeError(message)
            origin = relative / name
            if name in origins and origins[name] != origin:
                message = "Ambiguous complete case review origins"
                raise NativeError(message)
            origins[name] = origin
    return origins


def admit_review_case(
    report_path: Path,
    report: dict[str, object],
    *,
    read_current: Callable[[Path], dict[str, object]],
) -> None:
    """Historical review stays historical; current review needs current evidence."""
    if report.get("schema") == NATIVE_REPORT_SCHEMA:
        reader = read_current
        if reader(report_path) != report:
            message = "Current review origin changed during admission"
            raise NativeError(message)


def read_review_blobs(report_path: Path, report: dict[str, object]) -> dict[str, bytes]:
    """Read every declared owner-only artifact, with bounded PNG validation."""
    if (
        report.get("schema") == 1
        and "all" in sequence(report.get("selectors", []))
        and ImageSelection.from_record(report).display_backend == "stock-labwc"
    ):
        relative = Path(text(report.get("parent_input_evidence")))
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not relative.parts
            or not (report_path.parent / relative)
            .resolve()
            .is_relative_to(report_path.parent.resolve())
        ):
            message = "Invalid original parent-input evidence reference"
            raise NativeError(message)
        parent = retained_parent_input(
            report_path.parent / relative,
            image=text(report.get("image")),
            build_id=text(report.get("build_id")),
        )
        if parent != report.get("parent_input") or parent.get("status") != "passed":
            message = "Original normal parent-input regression failed"
            raise NativeError(message)
    blobs: dict[str, bytes] = {}
    for name, relative in capture_origins(report).items():
        data = read_private_artifact(report_path.parent / relative)
        if name.endswith(".png"):
            png_identity(data)
        blobs[name] = data
    return blobs


def read_review_stock_inventory(stock_manifest: Path) -> dict[str, object]:
    """Read the selected complete stock inventory for native proof replay."""
    return record(record(json.loads(stock_manifest.read_bytes())).get("entries"))
