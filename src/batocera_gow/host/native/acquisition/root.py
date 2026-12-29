"""Retain independent root keyboard, transport and stock completion receipts."""

import base64
import binascii
import json

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.reports.matrix_contracts import XENIA_CASE
from batocera_gow.host.native.request_evidence import publish_artifact
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.host.native.validation.transport import MAX_TRANSPORT_PROOF_BYTES
from batocera_gow.host.remote_payload.native.observations.stock_receipts import (
    STOCK_GAME_RECEIPT_CASES,
    required_stock_game_receipt_phases,
)
from batocera_gow.runtime.integration_cases import get_case

MAX_TRANSPORT_PUBLICATIONS = 11


def retain_stock_game_receipt(
    coordinator: CoordinationState,
    case: NativeCase,
    response: dict[str, object],
    *,
    report_received: bool,
) -> list[str]:
    """Check fresh required receipts and retain available root observations."""
    failure = response.get("stock_game_stop_receipt_failure")
    if isinstance(failure, dict):
        case.diagnostic_failures.append(record(failure))
    available = "stock_game_stop_receipt" in response
    receipt = record(response["stock_game_stop_receipt"]) if available else {}
    applicable = (
        coordinator.config.image_selection.display_backend == "stock-labwc"
        and case.name in STOCK_GAME_RECEIPT_CASES
    )
    missing = False
    if applicable and report_received and case.report is not None:
        definition = get_case(text(case.canonical_id))
        required = required_stock_game_receipt_phases(definition, case.report)
        missing = bool(required) and (
            any(phase not in receipt for phase in required)
            if case.name == XENIA_CASE
            else not available
        )
    if available:
        if case.name not in STOCK_GAME_RECEIPT_CASES:
            msg = "Unexpected stock gameStop receipt for another case"
            raise NativeError(msg)
        key = case.name + "-stock-game-stop-receipt.json"
        data = json.dumps(receipt, indent=2, sort_keys=True).encode() + b"\n"
        if case.stock_game_stop_receipt is not None and (
            case.stock_game_stop_receipt != receipt
        ):
            msg = "Independent stock gameStop receipt changed after publication"
            raise NativeError(msg)
        if key not in case.captures:
            coordinator.artifacts.put(key, data)
            case.captures[key] = key
        case.stock_game_stop_receipt = receipt
    return (
        ["Independent stock gameStop receipt unavailable"]
        if failure is not None or missing
        else []
    )


def retain_keyboard_observation(
    coordinator: CoordinationState, case: NativeCase, response: dict[str, object]
) -> list[str]:
    """Retain separate root-plane evidence only after ordinary files survive."""
    failures: list[str] = []
    if coordinator.config.frontend_scope == "display" and any(
        key in response for key in ("keyboard_source", "keyboard_inspection_failure")
    ):
        return ["Unexpected keyboard evidence in display frontend scope"]
    if "keyboard_source" in response:
        observed = record(response["keyboard_source"])
        if (
            case.keyboard_observation is not None
            and observed != case.keyboard_observation
        ):
            failures.append("Native keyboard root observation changed after completion")
        elif case.keyboard_observation is None:
            case.keyboard_observation = observed
            key = case.name + "-keyboard-root.json"
            data = json.dumps(observed, sort_keys=True, indent=2).encode() + b"\n"
            coordinator.artifacts.put(key, data)
            case.captures[key] = key
    if "keyboard_inspection_failure" in response:
        failures.append("Native keyboard independent root inspection refused")
        failure = response["keyboard_inspection_failure"]
        if isinstance(failure, dict):
            case.diagnostic_failures.append(failure)
            key = case.name + "-keyboard-inspection-failure.json"
            data = json.dumps(failure, sort_keys=True).encode() + b"\n"
            if key not in case.captures:
                publish_artifact(coordinator=coordinator, name=key, data=data)
                case.captures[key] = key
    return failures


def retain_transport_root_bytes(
    coordinator: CoordinationState, case: NativeCase, data: bytes
) -> str:
    """Retain raw bytes before parsing, with finite bytewise deduplication."""
    prefix = case.name + "-native-transport-root-"
    publications = [name for name in case.captures if name.startswith(prefix)]
    previous = next(
        (name for name in publications if case.source_bytes.get(name) == data),
        None,
    )
    if previous is not None:
        return previous
    if len(publications) >= MAX_TRANSPORT_PUBLICATIONS:
        msg = "Root transport publication count exceeds finite phases"
        raise NativeError(msg)
    key = prefix + str(len(publications)) + "-raw.json"
    coordinator.artifacts.put(key, data)
    case.captures[key] = key
    case.source_bytes[key] = data
    return key


def store_transport_observation(
    coordinator: CoordinationState, case: NativeCase, observed: dict[str, object]
) -> None:
    """Retain bounded root bytes before validating their owner-bound receipt."""
    data = base64.b64decode(text(observed.get("bytes_base64")), validate=True)
    if len(data) > MAX_TRANSPORT_PROOF_BYTES:
        msg = "Independent root transport bytes exceed their bound"
        raise NativeError(msg)
    key = retain_transport_root_bytes(coordinator=coordinator, case=case, data=data)
    receipt = record(json.loads(data))
    if (
        receipt != observed.get("receipt")
        or case.transport_binding is None
        or observed.get("binding") != case.transport_binding
        or receipt.get("binding") != case.transport_binding
    ):
        msg = "Independent root transport bytes or owner binding differ"
        raise NativeError(msg)
    previous = case.transport_observation
    if previous is not None:
        old = record(previous.get("receipt"))
        if old != receipt:
            before = sequence(old.get("cases"))
            after = sequence(receipt.get("cases"))
            if old.get("status") in ("passed", "failed", "aborted") or (
                before != after[: len(before)]
            ):
                msg = "Independent root transport proof changed after completion"
                raise NativeError(msg)
    observed.pop("bytes_base64")
    observed["raw_path"] = key
    case.transport_observation = observed


def retain_transport_observation(
    coordinator: CoordinationState, case: NativeCase, response: dict[str, object]
) -> list[str]:
    """Keep independently read root bytes, including a truthful failed prefix."""
    present = any(
        key in response for key in ("transport_root", "transport_inspection_failure")
    )
    if not present:
        return []
    if case.name != "receivers":
        return ["Unexpected root transport diagnostic evidence"]
    failures: list[str] = []
    if "transport_root" in response:
        observed = record(response["transport_root"])
        try:
            store_transport_observation(
                coordinator=coordinator, case=case, observed=observed
            )
        except (NativeError, OSError, ValueError, binascii.Error) as error:
            failures.append(
                str(error)
                if isinstance(error, NativeError)
                else "Malformed independent root transport proof"
            )
    if "transport_inspection_failure" in response:
        failures.append("Independent root transport proof unavailable")
        failure = response["transport_inspection_failure"]
        if isinstance(failure, dict):
            case.diagnostic_failures.append(failure)
            prefix = case.name + "-transport-inspection-failure-"
            data = json.dumps(failure, sort_keys=True).encode() + b"\n"
            existing = [name for name in case.captures if name.startswith(prefix)]
            if not any(case.source_bytes.get(name) == data for name in existing):
                key = prefix + str(len(existing)) + ".json"
                publish_artifact(coordinator=coordinator, name=key, data=data)
                case.source_bytes[key] = data
                case.captures[key] = key
    return failures
