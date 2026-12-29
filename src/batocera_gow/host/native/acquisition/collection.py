"""Acquire finite selected files while preserving independently safe evidence."""

import base64
import binascii
import json
from collections.abc import Sequence

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.acquisition.root import (
    retain_keyboard_observation,
    retain_stock_game_receipt,
    retain_transport_observation,
)
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.case_setup import selection_for
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.reports.matrix_contracts import (
    MRBOOM_CAPTURES,
    XENIA_CASE,
)
from batocera_gow.host.native.reports.projection import private_probe_evidence
from batocera_gow.host.native.request_evidence import publish_artifact
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.validation.captures import validate_capture_geometry
from batocera_gow.host.native.validation.emulator import emulator_identity_matches
from batocera_gow.host.remote_payload.native.observations.evidence import (
    EMULATOR_BOUNDARY_FILES,
    MAX_TRANSPORT_STDERR_BYTES,
    TRANSPORT_STDERR_FILES,
    XENIA_WINEBUS_EVIDENCE,
)
from batocera_gow.host.remote_payload.native.observations.startup import (
    startup_observation,
)
from batocera_gow.runtime.emulators.media.catalog import EMULATOR_CASES
from batocera_gow.runtime.integration_cases import (
    RECEIVER_CASES,
    admit_manifest_case,
    get_case,
)

MAX_STARTUP_OBSERVATIONS = 16


def retain_startup_observation(
    coordinator: CoordinationState, case: NativeCase, response: dict[str, object]
) -> None:
    """Retain bounded safe startup observations and reject fatal codes."""
    observation = startup_observation(response["startup_observation"])
    previous = case.startup_observations
    if not previous or previous[-1]["observation"] != observation:
        row: dict[str, object] = {
            "phase": coordinator.phase,
            "observed": coordinator.clock.now(),
            "observation": observation,
        }
        if len(previous) == MAX_STARTUP_OBSERVATIONS:
            previous[-1] = row
            case.startup_observations_truncated = True
        else:
            previous.append(row)
    if (
        coordinator.phase == case.name + ":startup"
        and observation["container"] == "present"
    ):
        codes = sequence(record(observation["logs"])["failure_codes"])
        if codes:
            raise NativeError(
                "Native startup failed: " + ", ".join(text(code) for code in codes)
            )


def retain_replay_media_failure(
    coordinator: CoordinationState, case: NativeCase, probe: dict[str, object]
) -> None:
    """Prefer attributable consuming-context refusal over host follow-on errors."""
    if (
        case.canonical_id is None
        or selection_for(coordinator=coordinator, identifier=case.canonical_id) is None
        or probe.get("status") != "failed"
        or "media" in probe
        or "media_consumption" in probe
    ):
        return
    selected_case = next(
        (item for item in EMULATOR_CASES if item.identifier == case.name), None
    )
    if selected_case is None or not emulator_identity_matches(
        report=probe,
        selected_case=selected_case,
        control=coordinator.config.negative_control,
        settings=coordinator.config,
    ):
        return
    failure = probe.get("original_failure")
    observation = probe.get("failure_observation")
    if (
        not isinstance(failure, dict)
        or failure.get("class") != "MediaError"
        or failure.get("operation") != "media-selection"
        or not isinstance(observation, dict)
        or observation.get("boundary") != "media-selection"
        or observation.get("category") != "media"
    ):
        return
    if case.original_failure is not None and case.original_failure != failure:
        case.diagnostic_failures.append(case.original_failure)
    case.original_failure = failure


def retained_json_bytes(
    coordinator: CoordinationState,
    case: NativeCase,
    name: str,
    report_name: str,
    data: bytes,
) -> bytes:
    """Project structured reports privately without dumping raw configuration."""
    value = record(json.loads(data))
    if name == report_name:
        case.report = value
        if name == "emulator-probe.json":
            retain_replay_media_failure(coordinator=coordinator, case=case, probe=value)
            return (
                json.dumps(private_probe_evidence(value), sort_keys=True).encode()
                + b"\n"
            )
    if name == "native-transport-consumers.json":
        case.transport_consumers = value
    # Separate required child/transport bytes retain their original encoding.
    if name == "integration-manifest.json":
        admit_manifest_case(
            value,
            get_case(text(case.canonical_id)),
            coordinator.config.image_selection,
        )
    return data


def retain_evidence_file(
    coordinator: CoordinationState,
    case: NativeCase,
    name: str,
    encoded: object,
    inventory: tuple[str, Sequence[str]],
) -> None:
    """Verify selected file identity before private exclusive publication."""
    report_name, selected = inventory
    if name not in selected:
        msg = "Unrequested remote evidence was returned"
        raise NativeError(msg)
    data = base64.b64decode(text(encoded), validate=True)
    if name in TRANSPORT_STDERR_FILES and len(data) > MAX_TRANSPORT_STDERR_BYTES:
        msg = "Private transport stderr exceeds its byte bound"
        raise NativeError(msg)
    key = case.name + "-" + name
    if key in case.source_bytes and case.source_bytes[key] != data:
        msg = "Published source evidence identity changed"
        raise NativeError(msg)
    case.source_bytes[key] = data
    # Structured producer reports pass the privacy projection before disk.
    # Required raw child streams and independent root receipts stay exact.
    retained = (
        retained_json_bytes(
            coordinator=coordinator,
            case=case,
            name=name,
            report_name=report_name,
            data=data,
        )
        if name == report_name
        else data
    )
    if key not in case.captures:
        publish_artifact(coordinator=coordinator, name=key, data=retained)
        case.captures[key] = key
    if name == "native-transport-consumers.json":
        raw_key = case.name + "-native-transport-consumers-raw.json"
        if raw_key not in case.captures:
            coordinator.artifacts.put(raw_key, data)
            case.captures[raw_key] = raw_key
    if name.endswith(".json") and name != report_name:
        retained_json_bytes(
            coordinator=coordinator,
            case=case,
            name=name,
            report_name=report_name,
            data=data,
        )
    if name.endswith(".png"):
        validate_capture_geometry(data, settings=coordinator.config)


def append_frontend_collection_files(
    coordinator: CoordinationState,
    case: NativeCase,
    captures: list[str],
) -> None:
    """Append declared frontend and full receiver diagnostic artifacts."""
    if (
        case.name == "frontend"
        and coordinator.config.image_selection.display_backend == "stock-labwc"
    ):
        captures.append("frontend-returned.png")
        if coordinator.config.frontend_scope == "full":
            captures.extend(
                (
                    "frontend-keyboard-before.png",
                    "frontend-keyboard-after-1.png",
                    "frontend-keyboard-after-2.png",
                )
            )
        captures.extend(
            name + suffix
            for name in ("retroarch-wayland", "retroarch-x11")
            for suffix in (".png", ".log")
        )
    if case.name == "receivers" and coordinator.config.receiver_case is None:
        captures.append("native-transport-consumers.json")
        captures.extend(TRANSPORT_STDERR_FILES)


def append_emulator_collection_files(
    coordinator: CoordinationState,
    case: NativeCase,
    captures: list[str],
) -> None:
    """Append bounded emulator, source-log and stock receipts."""
    if (
        coordinator.active_definition is not None
        and coordinator.active_definition.source_log_directories
    ):
        captures.append("source-log-containment.json")
        captures.append("duckstation-source-log-private.json")
    if case.name in ("psx-duckstation", "psx-duckstation-vulkan"):
        captures.append("duckstation-provider-actor.json")
    if any(item.identifier == case.name for item in EMULATOR_CASES):
        captures.append("launcher-output-private.json")
        captures.extend(
            (
                "retroarch-metadata-private.json",
                "duckstation-metadata-private.json",
                "xemu-metadata-private.json",
            )
        )
    if case.name == "xbox360-xenia-canary":
        captures.extend(
            [
                *(
                    "xenia-" + phase + "-" + name
                    for phase in ("fresh", "cold")
                    for name in EMULATOR_BOUNDARY_FILES
                ),
                "xenia-fresh-before-input.png",
                "xenia-fresh-after-input.png",
                "xenia-cold-before-input.png",
                "xenia-cold-after-input.png",
                "xenia-cold-emulator-before-exit.png",
                "xenia-fresh-windows-observer.json",
                "xenia-cold-windows-observer.json",
                "xenia-fresh-launcher-private.json",
                "xenia-cold-launcher-private.json",
                "xenia-first-use-private.json",
                "xenia-first-use-operation.json",
            ]
        )
        captures.extend(
            [
                "emulator-failure-selected.png",
                "xenia-failure-captures.json",
                "xenia-failure-log-private.json",
                "xenia-failure-setup-leaf-private.json",
            ]
            if coordinator.config.image_selection.display_backend == "xwayland-openbox"
            else []
        )
    if case.name == "mrboom-mrboom":
        captures.extend([*MRBOOM_CAPTURES, "mrboom-launcher-private.json"])


def collection_files(
    coordinator: CoordinationState, case: NativeCase
) -> tuple[str, list[str]]:
    """Declare the finite artifact inventory for this selected case and image."""
    report_name = (
        "frontend-probe.json"
        if case.name == "frontend"
        else "emulator-probe.json"
        if any(item.identifier == case.name for item in EMULATOR_CASES)
        else "transport-probe.json"
    )
    captures = (
        ["frontend-ready.png", "frontend-failure.png"]
        if case.name == "frontend"
        else [
            "emulator-before-exit.png",
            "emulator-failure.png",
            "selection.json",
            *(("observed-selection.json",) if case.name == XENIA_CASE else ()),
            *(() if case.name == XENIA_CASE else EMULATOR_BOUNDARY_FILES),
        ]
        if any(item.identifier == case.name for item in EMULATOR_CASES)
        else [*[name + ".png" for name in RECEIVER_CASES], "receiver-failure.png"]
    )
    append_emulator_collection_files(
        coordinator=coordinator, case=case, captures=captures
    )
    append_frontend_collection_files(
        coordinator=coordinator, case=case, captures=captures
    )
    if case.canonical_id is not None:
        captures.extend(
            requirement.name
            for requirement in get_case(case.canonical_id).evidence(
                coordinator.config.image_selection
            )
            if requirement.name == "resolution-contract.json"
            or requirement.name in XENIA_WINEBUS_EVIDENCE
        )
    selected = [
        "startup.json",
        "selected.log",
        "integration-manifest.json",
        report_name,
        *captures,
    ]
    return report_name, selected


def collect(
    coordinator: CoordinationState,
    case: NativeCase,
    deadline: float,
    *,
    diagnose_missing: bool = False,
) -> bool:
    """Transfer sanitized diagnostics and complete selected proof before removal."""
    inventory = collection_files(coordinator=coordinator, case=case)
    _report_name, selected = inventory
    response = coordinator.call(
        "collect",
        deadline,
        case,
        files=selected,
        observe_incomplete=diagnose_missing,
        inventory=coordinator.config.inventory,
    )
    if "startup_observation" in response:
        retain_startup_observation(
            coordinator=coordinator, case=case, response=response
        )
    files = record(response.get("files"))
    failures: list[str] = []
    acquisition_failures = sequence(response.get("collection_failures", []))
    if len(acquisition_failures) > len(selected):
        message = "Unbounded remote acquisition failure response"
        raise NativeError(message)
    for value in acquisition_failures:
        acquisition = record(value)
        if acquisition.get("name") not in selected:
            message = "Unrequested remote acquisition failure returned"
            raise NativeError(message)
        case.diagnostic_failures.append(acquisition)
    for unavailable in sequence(response.get("unavailable", [])):
        if unavailable not in selected:
            msg = "Unrequested remote evidence failure was returned"
            raise NativeError(msg)
        failures.append("Selected evidence unavailable: " + text(unavailable))
    # Validate and retain independent files even if the report is malformed.
    # Neither retention nor a structurally valid PNG asserts capture identity.
    for name, encoded in files.items():
        try:
            retain_evidence_file(
                coordinator=coordinator,
                case=case,
                name=name,
                encoded=encoded,
                inventory=inventory,
            )
        except (NativeError, OSError, ValueError, binascii.Error) as error:
            case.diagnostic_failures.append(
                failure_record("retain-selected-evidence", error, {"name": name})
            )
            # Keep arbitrary JSON/decoder payloads out of the public report.
            failures.append(
                str(error)
                if isinstance(error, NativeError)
                else "Malformed or unavailable selected evidence: " + name
            )
    failures.extend(
        retain_keyboard_observation(
            coordinator=coordinator, case=case, response=response
        )
    )
    failures.extend(
        retain_transport_observation(
            coordinator=coordinator, case=case, response=response
        )
    )
    failures.extend(
        retain_stock_game_receipt(
            coordinator=coordinator,
            case=case,
            response=response,
            report_received="emulator-probe.json" in files,
        )
    )
    if failures:
        raise NativeError("; ".join(failures))
    return "startup.json" in files


def collect_final(coordinator: CoordinationState, case: NativeCase) -> None:
    """Retain final independent evidence after startup or scenario failure."""
    evidence_deadline = coordinator.clock.now() + coordinator.config.budgets.evidence
    if coordinator.recovery_deadline is not None:
        # A crashed producer may never publish a report. Preserve the
        # saved teardown window inside the same absolute recovery limit.
        evidence_deadline = min(
            evidence_deadline,
            coordinator.recovery_deadline.expires_at
            - coordinator.config.budgets.cleanup,
        )
    try:
        while True:
            collect(
                coordinator=coordinator,
                case=case,
                deadline=evidence_deadline,
                diagnose_missing=True,
            )
            if case.report is not None:
                break
            coordinator.pause(evidence_deadline)
    except (NativeError, OSError, ValueError, InterruptedError) as error:
        case.errors.append("Evidence collection: " + str(error))
