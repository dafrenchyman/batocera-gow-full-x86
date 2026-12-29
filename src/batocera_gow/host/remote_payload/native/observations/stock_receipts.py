"""Bounded native stock receipts observation."""

import json
import os
from collections.abc import Mapping
from contextlib import ExitStack, suppress

from batocera_gow.common.files import identity, open_directory, read_at
from batocera_gow.common.records import (
    NativeError,
    record,
    text,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
)
from batocera_gow.runtime.integration_cases import (
    CaseDefinition,
    get_case,
)
from batocera_gow.runtime.selection import ImageSelection

STOCK_GAME_RECEIPT_CASES = (
    "mrboom-mrboom",
    "psx-duckstation",
    "psx-duckstation-vulkan",
    "xbox360-xenia-canary",
    "xbox-xemu",
)


def required_stock_game_receipt_phases(
    definition: CaseDefinition, probe: Mapping[str, object]
) -> tuple[str, ...]:
    """Require callbacks only for successful or actually reached normal exits."""
    phases = (
        ("fresh", "cold")
        if definition.legacy_name == "xbox360-xenia-canary"
        else ("fresh",)
    )
    if probe.get("status") not in ("failed", "skipped-no-media"):
        return phases
    sessions = probe.get("xenia_sessions")
    completed = tuple(
        phase
        for phase in phases
        if len(phases) > 1
        and isinstance(sessions, list)
        and any(
            isinstance(session, dict)
            and session.get("phase") == phase
            and session.get("cold_after_exit") is True
            for session in sessions[:2]
        )
    )
    # A refusal can kill an emulator or even send the chord early. Neither
    # demonstrates normal exit, but keep any completed earlier Canary phase.
    chord = probe.get("chord")
    termination = probe.get("termination_observation")
    if not (
        definition.control == "none"
        and isinstance(chord, dict)
        and chord.get("pressed") is True
        and chord.get("released") is True
        and isinstance(termination, dict)
    ):
        return completed
    launcher, emulator = termination.get("launcher"), termination.get("emulator")
    if not (
        isinstance(launcher, dict)
        and type(launcher.get("code")) is int
        and launcher["code"] == 0
        and isinstance(emulator, dict)
        and emulator.get("live") is False
    ):
        return completed
    if not completed:
        return phases[:1]
    # A failed cold phase can still carry the previous phase's termination.
    active_launcher = probe.get("launcher_operation")
    if isinstance(active_launcher, dict) and all(
        type(launcher.get(key)) is int and active_launcher.get(key) == launcher[key]
        for key in ("pid", "start")
    ):
        return phases
    return completed


def _stock_game_receipt_failure(error: Exception) -> dict[str, object]:
    """Retain the original read or identity refusal separately from behavior."""
    return {
        "operation": "read-stock-game-stop-receipt",
        "class": type(error).__name__,
        "message": str(error),
        "errno": error.errno if isinstance(error, OSError) else None,
    }


def _stock_game_receipt(
    *,
    state: OwnedState,
    pin: dict[str, object],
    paired: bool,
    required: tuple[str, ...],
    result: dict[str, object],
) -> None:
    """Read each original; only a missing file can be excused by stage."""
    with ExitStack() as handles:
        home = state.checked(pin)
        handles.callback(os.close, home)
        control = open_directory(state.path / ".native-control")
        handles.callback(os.close, control)
        info = os.fstat(control)
        if (
            identity(info) != pin.get("control")
            or (info.st_uid, info.st_gid) != (0, 0)
            or info.st_mode & 0o022
        ):
            msg = "Stock receipt control directory identity changed"
            raise NativeError(msg)
        receipts: dict[str, object] = {}
        names = [("fresh", "stock-game-stop.json")]
        if paired:
            names.append(("cold", "stock-game-stop-cold.json"))
        for phase, name in names:
            try:
                if phase not in required:
                    try:
                        os.stat(name, dir_fd=control, follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                receipts[phase] = record(
                    json.loads(read_at(control, name, 65536, owner=(0, 0)))
                )
            except (NativeError, OSError, ValueError) as error:
                result.setdefault(
                    "stock_game_stop_receipt_failure",
                    _stock_game_receipt_failure(error),
                )
        if identity(
            os.stat(".native-control", dir_fd=home, follow_symlinks=False)
        ) != identity(info):
            msg = "Stock receipt control directory changed during collection"
            raise NativeError(msg)
        if receipts:
            result["stock_game_stop_receipt"] = (
                receipts if paired else receipts["fresh"]
            )


def _stock_game_receipt_definition(
    context: ObservationContext, state: OwnedState
) -> CaseDefinition:
    """Require the callback recipe to match the owned state and selection."""
    definition = get_case(text(context.request.get("canonical_id")))
    if (
        definition.probe != "emulator"
        or definition.legacy_name not in STOCK_GAME_RECEIPT_CASES
        or not state.run_id.endswith("-" + definition.legacy_name)
        or not definition.applicable(ImageSelection.from_record(context.request))
    ):
        message = "Stock gameStop receipt does not match the owned case"
        raise NativeError(message)
    return definition


def collect_stock_game_receipt(
    context: ObservationContext,
    *,
    state: OwnedState,
    pin: dict[str, object],
    probe: bytes,
    result: dict[str, object],
) -> None:
    """Join receipt obligations to the owned canonical emulator recipe."""
    try:
        definition = _stock_game_receipt_definition(context, state)
        # A malformed app report must not excuse a missing root receipt
        # or stop acquisition of one that is present.
        report: dict[str, object] = {}
        with suppress(NativeError, ValueError):
            report = record(json.loads(probe))
        _stock_game_receipt(
            state=state,
            pin=pin,
            paired=definition.legacy_name == "xbox360-xenia-canary",
            required=required_stock_game_receipt_phases(definition, report),
            result=result,
        )
    except (NativeError, OSError, ValueError) as error:
        result.setdefault(
            "stock_game_stop_receipt_failure", _stock_game_receipt_failure(error)
        )
