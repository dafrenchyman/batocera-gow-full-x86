"""Bind original case observations and reduce their complete evidence."""

import json

from batocera_gow.common.records import NativeError, record, text_number
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.case_setup import selection_for
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.case_reduction import reduce_case
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native_request import Exchange
from batocera_gow.runtime.integration_cases import CaseDefinition


def admit_launcher_stage(case: NativeCase, owned: Artifacts) -> None:
    """Record only a retained positively identified original launcher role."""
    for filename in case.captures:
        if not filename.endswith(
            ("launcher-private.json", "launcher-output-private.json")
        ):
            continue
        try:
            launcher = record(
                record(json.loads(read_private_artifact(owned.path / filename))).get(
                    "launcher"
                )
            )
            if (
                type(launcher.get("pid")) is int
                and text_number(launcher["pid"]) > 0
                and type(launcher.get("start")) is int
                and text_number(launcher["start"]) > 0
            ):
                case.reached_stages.append("launcher")
                break
        except (NativeError, OSError, ValueError) as error:
            case.diagnostic_failures.append(
                failure_record("admit-launcher-role", error)
            )


def reduce_session_case(
    coordinator: CoordinationState,
    case: NativeCase,
    definition: CaseDefinition,
    owned: Artifacts,
    row: dict[str, object],
) -> dict[str, object]:
    """Reduce the whole original case and preserve its paired renderer request."""
    name = definition.legacy_name
    observed_exchange = getattr(coordinator.transport, "last_exchange", None)
    if isinstance(observed_exchange, Exchange):
        row["process_settlement"] = {
            **observed_exchange.facts,
            "payload_received": case.report is not None,
            "source_role": "owned-maintained-control-helper",
        }
    row["evidence"] = {
        "files": {
            "case-context.json": "case-context.json",
            "case-observations.json": "case-observations.json",
            **{
                key.removeprefix(name + "-"): value
                for key, value in case.captures.items()
            },
        }
    }
    if (
        name in ("psx-duckstation", "psx-duckstation-vulkan")
        and name + "-selection.json" in case.captures
    ):
        prepared = read_reproduction_record(owned.path / (name + "-selection.json"))
        intended = selection_for(coordinator=coordinator, identifier=definition.id)
        if intended is not None and prepared != intended:
            message = "DuckStation renderers used different selected media"
            row["diagnostic_failures"] = [
                *case.diagnostic_failures,
                failure_record("retain-selected-media", NativeError(message)),
            ]
            coordinator.interrupted = coordinator.interrupted or message
        else:
            coordinator.replay_selections[definition.id] = prepared
    return reduce_case(
        definition,
        row,
        selection=coordinator.config.image_selection,
        directory=owned.path,
    )
