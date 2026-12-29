"""Read and bind original packaged run context without changing retained inputs."""

import json
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.saved_contracts import (
    CONTEXT_SCHEMA,
    REPORT_SCHEMA,
    same_facts,
)
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION, resolve_selectors
from batocera_gow.runtime.selection import ImageSelection


def saved_selection(report: Mapping[str, object]) -> ImageSelection:
    """Require the current packaged report contract and immutable image identity."""
    if (
        type(report.get("schema")) is not int
        or report.get("schema") != REPORT_SCHEMA
        or type(report.get("manifest_version")) is not int
        or report.get("manifest_version") != MANIFEST_VERSION
        or report.get("mode") != "packaged"
    ):
        message = "Unsupported current integration report contract"
        raise NativeError(message)
    selection = ImageSelection.from_record(report)
    if (
        not isinstance(report.get("image"), str)
        or re.fullmatch(r"sha256:[a-f0-9]{64}", text(report.get("image"))) is None
        or not isinstance(report.get("build_id"), str)
        or re.fullmatch(r"[a-f0-9]{32}", text(report.get("build_id"))) is None
    ):
        message = "Saved integration image/build origin is absent"
        raise NativeError(message)
    return selection


def validate_saved_context(
    context: Mapping[str, object],
    report: Mapping[str, object],
    selection: ImageSelection,
) -> dict[str, object]:
    """Require settled original execution and unchanged packaged configuration."""
    if (
        context.get("status") in (None, "running")
        or context.get("status") != report.get("status")
        or context.get("image") != report.get("image")
        or context.get("build_id") != report.get("build_id")
        or context.get("cleanup_complete") is not True
        or report.get("cleanup_complete") is not True
        or report.get("experimental_overlay")
        or report.get("session_error")
        or type(context.get("schema")) is not int
        or context.get("schema") != CONTEXT_SCHEMA
        or type(context.get("manifest_version")) is not int
        or context.get("manifest_version") != MANIFEST_VERSION
        or not same_facts(context.get("selection"), selection.record())
    ):
        message = "Foreground integration context is incomplete or contradictory"
        raise NativeError(message)
    configuration = record(context.get("configuration"))
    if (
        context.get("mode") != "packaged"
        or configuration.get("execution_mode") != "packaged"
        or configuration.get("development_snapshot") is not None
        or configuration.get("development_mounts") != []
        or report.get("development_snapshot") is not None
        or configuration.get("image") != report.get("image")
        or configuration.get("build_id") != report.get("build_id")
        or ImageSelection.from_record(configuration) != selection
    ):
        message = "Saved integration packaged context or overrides differ"
        raise NativeError(message)
    return configuration


def validate_saved_target(
    context: Mapping[str, object], configuration: Mapping[str, object]
) -> None:
    """Bind target identity to its original local machine or explicit SSH target."""
    kind, target = context.get("target_kind"), context.get("target")
    if any(
        key not in context or key not in configuration
        for key in ("target_kind", "target", "target_identity")
    ):
        message = "Saved target-complete identity fields are absent"
        raise NativeError(message)
    target_identity = context.get("target_identity")
    if (
        kind not in ("ssh", "local")
        or not isinstance(target, str)
        or not target
        or (kind == "ssh" and target_identity is not None)
        or (
            kind == "local"
            and (
                target != "local"
                or not isinstance(target_identity, dict)
                or set(target_identity) != {"machine_id"}
                or not isinstance(target_identity.get("machine_id"), str)
                or re.fullmatch(
                    r"[a-f0-9]{32}", text(target_identity.get("machine_id"))
                )
                is None
            )
        )
        or configuration.get("target_kind") != kind
        or configuration.get("target") != target
        or not same_facts(configuration.get("target_identity"), target_identity)
        or "local_namespace" not in configuration
    ):
        message = "Saved target-complete context is absent or contradictory"
        raise NativeError(message)


def saved_context(path: Path) -> dict[str, object]:
    """Read the context belonging to this original or copied original report."""
    name = (
        "original-run-context.json"
        if path.name == "original-report.json"
        else "run-context.json"
    )
    return record(json.loads(read_private_artifact(path.parent / name)))


def compatible_context(
    context: Mapping[str, object], *, session: bool = False
) -> dict[str, object]:
    """Compare complete declared dependency/target/media inputs, not run IDs."""
    configuration = record(context.get("configuration"))
    selection = ImageSelection.from_record(configuration)
    selectors = tuple(text(value) for value in sequence(context.get("selectors")))
    prepared = tuple(text(value) for value in sequence(configuration.get("selectors")))
    prepared_cases = {
        case.id: case
        for case in resolve_selectors(prepared)
        if case.applicable(selection)
    }
    session_required = any(
        case.adapter != "device-free-system" for case in prepared_cases.values()
    )
    if configuration.get("session_required") is not session_required:
        message = "Saved session requirement differs from its selected adapters"
        raise NativeError(message)
    if session:
        selected_cases = {
            case.id
            for case in resolve_selectors(selectors)
            if case.applicable(selection)
        }
        matched = selected_cases <= prepared_cases.keys()
    else:
        matched = same_facts(configuration.get("selectors"), list(selectors))
    if not matched:
        message = "Saved selection differs from its prepared scope"
        raise NativeError(message)
    return {
        "target": text(context.get("target")),
        "host_root": text(context.get("host_root")),
        "configuration": {
            key: value
            for key, value in configuration.items()
            if key not in ("selectors", "local_namespace", "session_required")
        },
    }
