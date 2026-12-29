"""Read original case artifacts and sequence their shared effect-free checks."""

import json
from pathlib import Path

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.reports.launcher_refusal import admit_launcher_refusal
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.reports.provider import admit_provider
from batocera_gow.host.native.reports.qualification_identity import case_identity
from batocera_gow.host.native.validation.captures import validate_captures
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.emulator import (
    emulator_identity_matches,
    validate_backend_image,
    validate_media_absence,
    validate_native_input,
    validate_pad_discovery,
    validate_suite_inputs,
)
from batocera_gow.host.native.validation.exit import validate_native_exit
from batocera_gow.host.native.validation.frontend import (
    validate_frontend,
    validate_native_frontend,
)
from batocera_gow.host.native.validation.input import DEVICE_ID_FIELDS
from batocera_gow.host.native.validation.mrboom_evidence import validate_mrboom_evidence
from batocera_gow.host.native.validation.refusal import validate_refusal_report
from batocera_gow.host.native.validation.stock_completion import (
    CONTEXT_FIELDS,
    validate_legacy_stock_completion,
    validate_stock_game_stop,
)
from batocera_gow.host.native.validation.transport import (
    validate_transport_consumer,
    validate_transport_root,
)
from batocera_gow.host.native.validation.xenia import (
    validate_legacy_wine_process,
    validate_windows_observer,
    validate_xenia_session,
)
from batocera_gow.runtime.emulators.media.catalog import (
    EMULATOR_CASES,
    EmulatorCase,
    emulator_case,
)
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.stock_contract import StockContract


def admit_standalone_completion(
    case: NativeCase,
    report: dict[str, object],
    selected_case: EmulatorCase,
    *,
    directory: Path,
    settings: ValidationSettings,
) -> None:
    """Reopen the original selection after independent completion is established."""
    if selected_case.backend in ("duckstation", "xemu") and (
        settings.image_selection.display_backend == "stock-labwc"
    ):
        completion = record(report.get("stock_completion"))
        receipt = case.stock_game_stop_receipt
        if (
            completion.get("window_absent") is not True
            or completion.get("default_context_reset") is not True
            or receipt is None
            or receipt != completion.get("hook_receipt")
        ):
            msg = "Standalone independent stock completion evidence incomplete"
            raise NativeError(msg)
        selected = read_reproduction_record(
            (case.evidence_directory or directory) / (case.name + "-selection.json")
        )
        validate_stock_game_stop(
            report,
            receipt,
            arguments=[
                "gameStop",
                selected_case.system,
                selected_case.backend,
                selected_case.core,
                "/userdata/roms/" + text(selected.get("entry")),
            ],
        )
        if selected_case.backend == "xemu":
            return
        chord = record(record(report.get("chord")).get("ordinary_forwarding"))
        context = sequence(chord.get("context"))
        if (
            len(context) != CONTEXT_FIELDS
            or context[0] != "duckstation"
            or record(context[1]).get("exit") != [56, 62]
            or sequence(chord.get("expected_keys")) != [56, 62]
            or chord.get("events")
            != [[1, key, value] for value in (1, 0) for key in (56, 62)]
            or chord.get("neutral") is not True
            or chord.get("shortcut_api_used") is not False
        ):
            msg = "DuckStation ordinary Alt+F4 forwarding proof incomplete"
            raise NativeError(msg)


def read_windows_observer(
    case: NativeCase, session: dict[str, object], *, directory: Path
) -> dict[str, object]:
    """Reopen the original bounded Windows stream after guest checks."""
    phase = text(session.get("phase"))
    observer_name = case.name + "-xenia-" + phase + "-windows-observer.json"
    return record(
        json.loads(
            read_private_artifact(
                (case.evidence_directory or directory) / observer_name,
                2 * 1024 * 1024,
            )
        )
    )


def admit_emulator(
    case: NativeCase,
    report: dict[str, object],
    selected_case: EmulatorCase,
    *,
    directory: Path,
    settings: ValidationSettings,
) -> list[dict[str, object]]:
    """Validate the stock native launch, causal exit and backend observations."""
    validate_pad_discovery(report, settings=settings)
    validate_native_exit(
        case=case, report=report, selected_case=selected_case, settings=settings
    )
    admit_standalone_completion(
        case=case,
        report=report,
        selected_case=selected_case,
        directory=directory,
        settings=settings,
    )
    validate_native_input(report=report, selected_case=selected_case, settings=settings)
    validate_suite_inputs(report, settings=settings)
    validate_backend_image(
        report=report, selected_case=selected_case, settings=settings
    )
    if selected_case.backend == "xenia-canary":
        sessions = [record(value) for value in sequence(report.get("xenia_sessions"))]
        legacy = StockContract(settings.image_selection).legacy
        receipts = record(case.stock_game_stop_receipt or {})
        if legacy and case.stock_game_stop_receipt is not None:
            msg = "Legacy Xenia cannot claim a native callback artifact"
            raise NativeError(msg)
        selected = read_reproduction_record(
            (case.evidence_directory or directory) / (case.name + "-selection.json")
        )
        if (
            [session.get("phase") for session in sessions] != ["fresh", "cold"]
            or sessions[0].get("prefix_identity") != sessions[1].get("prefix_identity")
            or len(sequence(sessions[0].get("prefix_identity"))) != DEVICE_ID_FIELDS
            or record(record(sessions[0].get("transition")).get("emulator"))
            == record(record(sessions[1].get("transition")).get("emulator"))
            or record(
                record(sessions[0].get("termination_observation")).get("launcher")
            )
            == record(
                record(sessions[1].get("termination_observation")).get("launcher")
            )
            or any(
                type(value) is not int or number(value) < 0
                for value in sequence(sessions[0].get("prefix_identity"))
            )
        ):
            msg = "Xenia same-prefix fresh/cold sessions incomplete"
            raise NativeError(msg)
        for session in sessions:
            phase = text(session.get("phase"))
            combined = {**report, **session}
            receipt = record(receipts.get(phase, {}))
            completion = record(session.get("stock_completion"))
            if session.get("cold_after_exit") is not True or (
                completion.get("hook_receipt") is not None
                if legacy
                else receipt != completion.get("hook_receipt")
            ):
                msg = "Xenia selected callback or cold boundary differs"
                raise NativeError(msg)
            validate_xenia_session(
                case=case, combined=combined, session=session, settings=settings
            )
            validate_windows_observer(
                read_windows_observer(case=case, session=session, directory=directory),
                session,
            )
            validate_native_exit(
                case=case,
                report=combined,
                selected_case=selected_case,
                settings=settings,
            )
            admit_standalone_completion(
                case=case,
                report=combined,
                selected_case=selected_case,
                directory=directory,
                settings=settings,
            )
            validate_native_input(
                report=combined, selected_case=selected_case, settings=settings
            )
            if legacy:
                validate_legacy_stock_completion(combined)
                validate_legacy_wine_process(
                    report=combined, selected=selected, settings=settings
                )
            else:
                validate_stock_game_stop(
                    combined,
                    receipt,
                    arguments=[
                        "gameStop",
                        "xbox360",
                        "xenia-canary",
                        "xenia-canary",
                        "/userdata/roms/" + text(selected.get("entry")),
                    ],
                )
        return [record(value) for value in sequence(report.get("captures"))]
    if selected_case.system == "mrboom":
        return validate_mrboom_evidence(
            report,
            record(case.stock_game_stop_receipt or {}),
            stock_inventory=settings.inventory,
            geometry=(
                settings.requested_mode.width,
                settings.requested_mode.height,
            ),
            refresh=settings.requested_mode.refresh,
            display=settings.mrboom_display,
            selection=settings.image_selection,
        )
    transition = record(report.get("transition"))
    expected = [record(v) for v in sequence(transition.get("captures"))]
    if [capture.get("path") for capture in expected] != [
        "emulator-before-exit.png",
    ]:
        msg = "Emulator transition captures missing"
        raise NativeError(msg)
    return expected


def admit_transport(
    case: NativeCase,
    report: dict[str, object],
    *,
    directory: Path,
    settings: ValidationSettings,
) -> None:
    """Join independent root bytes and the exact transferred SDL consumer proof."""
    reference = record(report.get("native_transport"))
    raw_key = case.name + "-native-transport-consumers-raw.json"
    raw = (
        read_private_artifact(directory / raw_key) if raw_key in case.captures else None
    )
    root_key = validate_transport_consumer(
        case=case, reference=reference, raw=raw, settings=settings
    )
    root_raw = read_private_artifact(directory / root_key)
    validate_transport_root(case=case, root_raw=root_raw, settings=settings)


def admit_receivers(
    case: NativeCase,
    report: dict[str, object],
    *,
    directory: Path,
    settings: ValidationSettings,
) -> list[dict[str, object]]:
    """Validate only executed receiver trials without claiming unselected rows."""
    rows = [record(v) for v in sequence(report.get("cases"))]
    if (
        [r.get("name") for r in rows]
        != list((settings.receiver_case,) if settings.receiver_case else RECEIVER_CASES)
        or any(r.get("status") != "passed" for r in rows)
        or report.get("not_run_cases")
        != (
            [name for name in RECEIVER_CASES if name != settings.receiver_case]
            if settings.receiver_case
            else []
        )
        or record(report.get("cleanup")).get("status") != "passed"
        or record(report.get("stock_integrity")).get("unchanged") is not True
    ):
        msg = "Five receiver assertions/integrity/owned probe cleanup incomplete"
        raise NativeError(msg)
    expected = [record(row.get("capture")) for row in rows]
    if any(
        record(row.get("capture")).get("path") != text(row.get("name")) + ".png"
        for row in rows
    ):
        msg = "Receiver checkpoint does not match its assertion"
        raise NativeError(msg)
    if settings.receiver_case is None:
        admit_transport(
            case=case, report=report, directory=directory, settings=settings
        )
    return expected


def admit_report(
    case: NativeCase, *, directory: Path, settings: ValidationSettings
) -> None:
    """Require all independent assertions and their matching real captures."""
    report = case.report
    if case.canonical_id is not None and settings.negative_control != "none":
        admit_refusal_report(case=case, directory=directory, settings=settings)
        return
    selected_case = next(
        (item for item in EMULATOR_CASES if item.identifier == case.name), None
    )
    if (
        selected_case is not None
        and report is not None
        and not emulator_identity_matches(
            report=report,
            selected_case=selected_case,
            control="none",
            settings=settings,
        )
    ):
        msg = "Emulator report differs from selected stock case"
        raise NativeError(msg)
    if (
        selected_case is not None
        and report is not None
        and report.get("status") == "skipped-no-media"
    ):
        validate_media_absence(
            case=case, report=report, selected_case=selected_case, settings=settings
        )
        return
    if report is None or report.get("status") != "passed":
        msg = "Native probe did not pass"
        raise NativeError(msg)
    if case.name == "frontend":
        expected = (
            validate_native_frontend(case=case, report=report, settings=settings)
            if settings.image_selection.display_backend == "stock-labwc"
            else validate_frontend(report, settings=settings)
        )
    elif selected_case is not None:
        expected = admit_emulator(
            case=case,
            report=report,
            selected_case=selected_case,
            directory=directory,
            settings=settings,
        )
    else:
        expected = admit_receivers(
            case=case, report=report, directory=directory, settings=settings
        )
    qualified = settings.qualified_inputs.get(case.name)
    if (
        qualified is not None
        and case_identity(
            case.name,
            report,
            settings.image,
            selection=settings.image_selection,
            build_id=settings.build_id,
        )
        != qualified.identity
    ):
        msg = "Expanded native result changed qualified input identity"
        raise NativeError(msg)
    case.behavior_passed = True
    if case.name + "-selected.log" not in case.captures:
        message = "Required selected diagnostic log missing"
        raise NativeError(message)
    validate_captures(case=case, expected=expected, settings=settings)
    if selected_case is not None and selected_case.backend == "duckstation":
        admit_provider(case=case, report=report, settings=settings)


def admit_refusal_report(
    case: NativeCase, *, directory: Path, settings: ValidationSettings
) -> None:
    """Reopen original launcher refusal operands only for its declared control."""
    validate_refusal_report(case, settings=settings)
    if settings.negative_control == "launcher-error":
        admit_launcher_refusal(
            probe=record(case.report),
            selected=emulator_case(case.name),
            selection=settings.image_selection,
            directory=case.evidence_directory or directory,
            files=case.captures,
        )
