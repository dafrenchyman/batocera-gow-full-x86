"""Installed parent-input execution and retained original-case publication."""

import json
import uuid
from dataclasses import replace

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.preparation.contracts import SessionState
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native.reports.session_summary import PARENT_CASE_REPORT
from batocera_gow.host.qualification.parent_evidence import bound_parent_root
from batocera_gow.runtime.integration_cases import (
    CaseDefinition,
    admit_manifest_case,
    get_case,
)
from batocera_gow.runtime.selection import ImageSelection

_MAX_PARENT_RETENTION_ROOTS = 1024


def admit_parent_startup(
    *,
    owned: Artifacts,
    definition: CaseDefinition,
    selection: ImageSelection,
    diagnostics: list[dict[str, object]],
    reached: list[str],
) -> bool:
    """Admit the original parent startup receipt and declared private evidence."""
    candidates = sorted((owned.path / "cases").rglob("candidate.json"))
    if not candidates:
        return False
    try:
        manifest_bytes = read_private_artifact(
            candidates[0].parent / "stock-evidence/integration-manifest.json",
        )
        owned.put("integration-manifest.json", manifest_bytes)
        admit_manifest_case(
            record(json.loads(manifest_bytes)),
            definition,
            selection,
        )
        reached.append("startup")
    except (NativeError, OSError, ValueError) as error:
        diagnostics.append(failure_record("admit-installed-parent", error))
    return True


def remember_parent_root(session: SessionState, pin: dict[str, object]) -> None:
    """Retain the bound original capability before reducing its result."""
    pins = sequence(session.context.state.get("retention_parent_roots", []))
    if len(pins) >= _MAX_PARENT_RETENTION_ROOTS:
        message = "Original parent resource inventory exceeds its bound"
        raise NativeError(message)
    pins.append(pin)
    session.context.state["retention_parent_roots"] = pins
    session.context.commit()


def run_parent_input(session: SessionState, identifier: str) -> dict[str, object]:
    """Bind one real installed parent body to the common retained contract."""
    definition = get_case(identifier)
    selection = session.config.image_selection
    if not definition.applicable(selection):
        msg = "Parent-input requires stock LabWC"
        raise NativeError(msg)
    run_id = uuid.uuid4().hex
    parent_cases = sequence(session.context.state.get("parent_case_directories", []))
    parent_cases.append(run_id)
    session.context.state["parent_case_directories"] = parent_cases
    session.context.commit()
    session.context.entered(
        "case",
        stage="preparation",
        case_id=identifier,
        facts={"artifact_directory": run_id},
    )
    with Artifacts(
        session.artifacts.path, run_id, parent=session.artifacts, case_id=identifier
    ) as owned:
        captured = {
            "schema": 1,
            "case_id": identifier,
            "contract_version": definition.contract_version,
            "declaration": definition.record(selection),
            "image": session.config.image,
            "build_id": session.config.build_id,
            "mode": session.config.execution_mode,
            "development_snapshot": session.config.development_snapshot,
            "selection": selection.record(),
            "debug": session.config.debug,
        }
        owned.put(
            "case-context.json",
            json.dumps(captured, sort_keys=True).encode() + b"\n",
        )
        session.running = True
        diagnostics: list[dict[str, object]] = []
        original: dict[str, object]
        try:
            checks = replace(
                session.parent_input,
                required_cases=(definition.legacy_name,),
                host_deadline=session.invocation_deadline,
            )
            original = checks.run(owned)
            if (
                session.config.target_kind == "ssh"
                and original.get("cleanup_complete") is True
            ):
                remember_parent_root(
                    session,
                    bound_parent_root(
                        owned.path,
                        owned.published_binding("parent-input-report.json"),
                    ),
                )
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            original = {
                "status": "failed",
                "cleanup_complete": False,
                "evidence_complete": False,
                "failure": failure_record("parent-input", error),
            }
            session.context.failed("case", error)
        finally:
            session.running = False
        if original.get("cleanup_complete") is not True:
            session.retain_reservation = True
            session.blocked = "Parent-input cleanup unresolved"
        reached = ["preparation"]
        child_candidate_present = admit_parent_startup(
            owned=owned,
            definition=definition,
            selection=selection,
            diagnostics=diagnostics,
            reached=reached,
        )
        if (owned.path / "parent-input.xml").is_file():
            reached.append("scenario")
        if original.get("cleanup_complete") is True:
            reached.append("cleanup")
        owned.put(
            "case-observations.json",
            json.dumps(
                {
                    "schema": 1,
                    "case_id": identifier,
                    "configuration": session.config.context_record(),
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        files = {
            name: name
            for name in (
                "case-context.json",
                "integration-manifest.json",
                "case-observations.json",
                "parent-input-report.json",
            )
            if (owned.path / name).is_file()
        }
        settlement: dict[str, object] | None = None
        settlement_path = owned.path / "parent-driver-settlement.json"
        if settlement_path.is_file():
            settlement = record(json.loads(read_private_artifact(settlement_path)))
            # XML presence is not proof that the inner driver exited or that
            # its pipes reached EOF. Preserve its own independent receipt.
            settlement = dict(settlement)
        row = reduce_case(
            definition,
            {
                **captured,
                "name": identifier,
                "behavior": original.get("status"),
                "reached_stages": reached,
                "cleanup": {
                    "status": "passed"
                    if original.get("cleanup_complete") is True
                    else "incomplete"
                },
                "diagnostic_failures": diagnostics,
                "original_failure": original.get("failure"),
                "process_settlement": settlement,
                "child_action_attempted": child_candidate_present
                or settlement is not None,
                "artifact_directory": run_id,
                "evidence": {"files": files},
            },
            selection=selection,
            directory=owned.path,
        )
        publish_parent_case(
            session,
            owned,
            identifier,
            row,
            raw_present="parent-input-report.json" in files,
        )
        session.context.completed("case")
        if row["status"] != "passed":
            session.blocked = "Required parent-input prerequisite did not pass"
        return {
            **original,
            "status": row["status"],
            "cases": [row],
            "evidence_complete": row["diagnostics"] == "passed",
            "acceptance_complete": row["status"] == "passed",
        }


def publish_parent_case(
    session: SessionState,
    owned: Artifacts,
    identifier: str,
    row: dict[str, object],
    *,
    raw_present: bool,
) -> None:
    """Publish the parent reduction and bind its original private evidence."""
    owned.put(
        PARENT_CASE_REPORT,
        json.dumps(
            {
                "cases": [row],
                "parent_origin": owned.published_binding("parent-input-report.json")
                if raw_present
                else None,
            },
            sort_keys=True,
        ).encode()
        + b"\n",
    )
    session.report_evidence[identifier] = session.artifacts.published_binding(
        (owned.path / PARENT_CASE_REPORT).relative_to(session.artifacts.path).as_posix()
    )
