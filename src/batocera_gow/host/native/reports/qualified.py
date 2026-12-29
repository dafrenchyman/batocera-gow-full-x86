"""Reopen exact qualified inputs and their original retained proof."""

import json
import re
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.reports.admission import admit_report
from batocera_gow.host.native.reports.matrix_contracts import (
    XEMU_CASE,
    XENIA_CASE,
    visual_cases,
)
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.reports.qualification_identity import (
    QualifiedInput,
    case_identity,
)
from batocera_gow.host.native.reports.retired import admit_retired_report
from batocera_gow.host.native.reports.review_admission import validate_retained_review
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.validation.captures import png_identity
from batocera_gow.host.qualification.signatures import CaseIdentity
from batocera_gow.runtime.emulators.media.catalog import emulator_case

_NATIVE_REPORT_SCHEMA = 3


def qualified_case_row(
    coordinator: CoordinationState, path: Path, identity: CaseIdentity
) -> tuple[dict[str, object], dict[str, object]]:
    """Verify immutable historical success and the exact selected row."""
    report_bytes = read_private_artifact(path.parent / "report.json")
    report = record(json.loads(report_bytes))
    if (
        report.get("schema") != _NATIVE_REPORT_SCHEMA
        or report.get("status") not in ("passed", "failed", "visual review pending")
        or report.get("cleanup_complete") is not True
        or report.get("image") != coordinator.config.image
        or report.get("build_id") != coordinator.config.build_id
        or report.get("publication_error")
        or report.get("interruption")
        or report.get("errors")
    ):
        msg = "Qualified run evidence is nonpassing"
        raise NativeError(msg)
    rows = [
        record(row)
        for row in sequence(report.get("cases"))
        if record(row).get("legacy_name", record(row).get("name")) == identity.case
    ]
    if len(rows) != 1:
        msg = "Qualified case is missing or duplicated"
        raise NativeError(msg)
    row = rows[0]
    summary = record(row.get("report"))
    if (
        row.get("status") != "passed"
        or record(row.get("cleanup")).get("status") != "passed"
    ):
        msg = "Qualified case behavior or cleanup is nonpassing"
        raise NativeError(msg)
    if identity.case in visual_cases(coordinator.config.image_selection) and (
        report.get("acceptance_complete") is not True
        or record(report.get("visual_acceptance")).get("status") != "accepted"
        or row.get("visual_acceptance") != "accepted"
        or record(row.get("visual_review")).get("status") != "accepted"
    ):
        msg = "Qualification lacks independent reviewed capture acceptance"
        raise NativeError(msg)
    return row, summary


def qualified_probe(
    path: Path,
    identity: CaseIdentity,
    row: dict[str, object],
    summary: dict[str, object],
) -> tuple[dict[str, object], dict[str, str]]:
    """Read retained artifacts and recover complete native proof."""
    captures = record(row.get("captures"))
    relative = Path(text(row.get("artifact_directory")))
    if relative.is_absolute() or ".." in relative.parts:
        message = "Qualified artifacts escape their original case"
        raise NativeError(message)
    directory = path.parent / relative
    probe_name = identity.case + "-emulator-probe.json"
    if probe_name not in captures:
        msg = "Required qualified final emulator-probe capture missing"
        raise NativeError(msg)
    probe: dict[str, object] | None = None
    verified: dict[str, str] = {}
    for name in captures:
        if not re.fullmatch(r"[a-z0-9_-]+\.(json|png|log)", name):
            msg = "Invalid qualified artifact identity"
            raise NativeError(msg)
        data = read_private_artifact(directory / name)
        if name.endswith(".png"):
            png_identity(data)
        verified[name] = name
        if name == probe_name:
            probe = record(json.loads(data))
    if probe is None or probe != summary:
        msg = "Qualified final probe differs from persisted summary"
        raise NativeError(msg)
    if emulator_case(identity.case).backend in (
        "duckstation",
        "xemu",
        "xenia-canary",
    ) and (
        not isinstance(
            record(probe.get("native_device_consumption")).get("environment"), dict
        )
    ):
        msg = (
            "Qualified final probe lacks selected native-consumption environment; "
            "legacy lossy evidence cannot authorize replay"
        )
        raise NativeError(msg)
    return probe, verified


def retired_qualification(
    coordinator: CoordinationState,
    path: Path,
    identity: CaseIdentity,
    original_row: tuple[dict[str, object], dict[str, object]],
    admitted: dict[str, object],
) -> QualifiedInput:
    """Admit only originally approved retired exact-input qualification."""
    row, summary = original_row
    context = record(
        json.loads(read_private_artifact(path.parent / "run-context.json"))
    )
    if (
        admit_retired_report(
            path=path.parent / "report.json", report=admitted, context=context
        )
        is None
    ):
        message = "Qualified retired evidence lacks original approval"
        raise NativeError(message)
    relative = Path(text(row.get("artifact_directory")))
    if relative.is_absolute() or ".." in relative.parts:
        message = "Qualified case escapes original evidence"
        raise NativeError(message)
    selection = read_reproduction_record(
        path.parent / relative / (identity.case + "-selection.json")
    )
    if (
        case_identity(
            name=identity.case,
            probe=summary,
            image=coordinator.config.image,
            selection=coordinator.config.image_selection,
            build_id=coordinator.config.build_id,
        )
        != identity
        or selection.get("identity") != identity.media
        or selection.get("system") != identity.system
    ):
        message = "Retired qualification differs from its original exact input"
        raise NativeError(message)
    return QualifiedInput(identity, selection, summary, str(path))


def load_qualification(coordinator: CoordinationState, path: Path) -> QualifiedInput:
    """Revalidate a selected private proof and every retained evidence artifact.

    The historical report's retained final probe capture
    supplies the complete selected native assertions; the persisted row is
    only a sanitized summary. Both must agree before the unchanged validator
    and exact-input identity derivation can authorize replay.
    """
    proof_bytes = read_private_artifact(path, 1024 * 1024)
    proof = record(json.loads(proof_bytes))
    qualification = record(proof.get("qualification"))
    value = record(qualification.get("identity"))
    identity = CaseIdentity(
        **{key: text(value.get(key)) for key in CaseIdentity.__dataclass_fields__}
    )
    if (
        proof.get("schema") != 1
        or qualification.get("status") != "qualified"
        or identity.image != coordinator.config.image
        or identity.build_id != coordinator.config.build_id
        or identity.catalog != coordinator.config.catalog.catalog_id
        or proof.get("report") != "report.json"
    ):
        msg = "Qualification does not match the selected image and build"
        raise NativeError(msg)
    if any(
        name not in coordinator.config.inventory
        for name in emulator_case(identity.case).inventory_paths(
            coordinator.config.image_selection
        )
    ):
        msg = "Selected stock backend inventory is incomplete"
        raise NativeError(msg)
    report_path = path.parent / "report.json"

    admitted = validate_saved_run(report_path)
    original_row = qualified_case_row(
        coordinator=coordinator, path=path, identity=identity
    )
    row, summary = original_row
    if (path.parent / "retention-completion.json").exists():
        return retired_qualification(
            coordinator=coordinator,
            path=path,
            identity=identity,
            original_row=original_row,
            admitted=admitted,
        )
    probe, verified = qualified_probe(
        path=path, identity=identity, row=row, summary=summary
    )
    if identity.case == XENIA_CASE or (
        identity.case == XEMU_CASE
        and coordinator.config.image_selection.display_backend == "stock-labwc"
    ):
        validate_retained_review(
            report_path=path.parent / "original-report.json",
            reviewed_path=path.parent / "report.json",
            stock_inventory=coordinator.config.inventory,
            project_root=coordinator.config.project_root,
            read_current=validate_saved_run,
        )
    relative = Path(text(row.get("artifact_directory")))
    if relative.is_absolute() or ".." in relative.parts:
        message = "Qualified case escapes original evidence"
        raise NativeError(message)
    directory = path.parent / relative
    files = record(record(row.get("evidence")).get("files"))
    observed = record(
        json.loads(
            read_private_artifact(
                retained_artifact_path(directory, files.get("case-observations.json"))
            )
        )
    )
    historical = NativeCase(
        name=identity.case,
        case_id=text(observed.get("resource_case_id")),
        token=text(observed.get("token")),
        payload=record(observed.get("payload")),
        runner=record(observed.get("runner")),
        container_id=text(observed.get("container_id")),
    )
    historical.report, historical.captures = probe, verified
    historical.evidence_directory = directory
    if (
        coordinator.config.image_selection.display_backend == "stock-labwc"
        and identity.case
        in (
            "mrboom-mrboom",
            "psx-duckstation",
            "psx-duckstation-vulkan",
            "xbox-xemu",
            XENIA_CASE,
        )
    ):
        historical.stock_game_stop_receipt = record(
            json.loads(
                read_private_artifact(
                    directory / (identity.case + "-stock-game-stop-receipt.json")
                )
            )
        )
    admit_report(
        case=historical,
        directory=coordinator.artifacts.path,
        settings=coordinator.config,
    )
    if (
        case_identity(
            identity.case,
            probe,
            coordinator.config.image,
            selection=coordinator.config.image_selection,
            build_id=coordinator.config.build_id,
        )
        != identity
    ):
        msg = "Qualification identity differs from observed inputs"
        raise NativeError(msg)
    selection = read_reproduction_record(
        directory / (identity.case + "-selection.json")
    )
    if (
        selection.get("identity") != identity.media
        or selection.get("system") != identity.system
    ):
        msg = "Qualified replay identity differs"
        raise NativeError(msg)
    return QualifiedInput(identity, selection, probe, str(path))
