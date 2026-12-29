"""Reopen and admit original private receipts of a stock launcher refusal."""

import base64
import binascii
import json
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, number, record
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import ExitBudgets
from batocera_gow.runtime.emulators.media.catalog import EmulatorCase
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import (
    STOCK_LOOKUP_MAX_BYTES,
    STOCK_LOOKUP_REFUSAL,
    STOCK_UNKNOWN_EMULATOR,
    StockContract,
)


def _launcher_lookup_attempt(
    probe: Mapping[str, object],
    selected: EmulatorCase,
    stock: StockContract,
    entered: Mapping[str, object],
    media: Mapping[str, object],
) -> dict[str, object]:
    """Bind the entered stock request and the returned creator-owned child role."""
    operation = record(probe.get("launcher_operation"))
    fault = record(probe.get("intentional_fault"))
    original = record(probe.get("original_failure"))
    identity = {key: operation.get(key) for key in ("pid", "start")}
    refusal = record(probe.get("expected_refusal"))
    msg = "Stock launcher refusal lacks the original selected launch"
    if (
        probe.get("case") != selected.identifier
        or probe.get("system") != selected.system
        or probe.get("backend") != "libretro"
        or selected.backend != "libretro"
        or probe.get("core") != selected.core
        or probe.get("negative_control") != "launcher-error"
        or probe.get("image_selection") != stock.selection.record()
        or original.get("operation") != "launcher-exit"
        or original.get("message") != STOCK_LOOKUP_REFUSAL
        or refusal.get("condition") != STOCK_LOOKUP_REFUSAL
        or refusal.get("boundary") != "stock-launcher"
        or any(key in probe for key in ("transition", "chord", "readiness_observation"))
        or record(probe.get("cleanup")).get("forced_emulator_teardown") is not False
    ):
        raise NativeError(msg)
    if (
        any(type(value) is not int or value <= 0 for value in identity.values())
        or fault
        != {
            "control": "launcher-error",
            "boundary": "stock-launcher",
            "applied": True,
            "emulator": STOCK_UNKNOWN_EMULATOR,
            "core": selected.core,
            "launcher": identity,
        }
        or entered.get("status") != "entered"
        or any(key in entered for key in ("pid", "start", "process_coverage"))
        or operation
        != {
            **entered,
            **identity,
            "status": "returned",
            "process_coverage": "observed",
        }
        or entered.get("role") != "stock-launcher"
        or entered.get("output_observation") != "ready-before-creation"
        or media.get("system") != selected.system
        or re.fullmatch(r"[a-f0-9]{32}", str(media.get("identity"))) is None
        or record(probe.get("media")).get("identity") != media["identity"]
        or entered.get("request")
        != {
            "path": stock.launcher,
            "system": selected.system,
            "emulator": STOCK_UNKNOWN_EMULATOR,
            "core": selected.core,
            "selection_identity": media["identity"],
        }
    ):
        raise NativeError(msg)
    return identity


def _launcher_lookup_output(
    output: Mapping[str, object], stock: StockContract
) -> tuple[object, dict[str, object]]:
    """Decode the bounded original merged stream, not the later settlement."""
    encoded = output.get("stdout_base64")
    message = "Stock launcher refusal lacks complete original output"
    if (
        not isinstance(encoded, str)
        or len(encoded) > ((STOCK_LOOKUP_MAX_BYTES + 2) // 3) * 4
    ):
        raise NativeError(message)
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise NativeError(message) from error
    size = len(payload)
    state = record(output.get("output_state"))
    code = record(output.get("launcher")).get("returncode")
    if (
        output.get("schema") != 1
        or output.get("settlement_observation") is not False
        or output.get("truncated") is not False
        or any(
            output.get(field) is not True
            for field in ("exit_observed", "stdout_eof", "stderr_eof", "stderr_merged")
        )
        or type(output.get("bytes")) is not int
        or output["bytes"] != size
        or any(
            type(state.get(field)) is not int or state[field] != size
            for field in ("retained_bytes", "observed_bytes", "snapshot_bytes")
        )
        or state.get("eof") is not True
        or type(state.get("omitted_bytes")) is not int
        or state["omitted_bytes"] != 0
        or any(
            state.get(field) is not False
            for field in (
                "overflow",
                "read_failed",
                "cancelled",
                "draining",
                "truncated",
                "original_total_unknown",
            )
        )
        or not stock.rejects_unknown_emulator(payload, code)
    ):
        raise NativeError(message)
    return code, state


def admit_launcher_refusal(
    *,
    probe: Mapping[str, object],
    selected: EmulatorCase,
    selection: ImageSelection,
    directory: Path,
    files: Mapping[str, str],
) -> None:
    """Reopen the original stock request, wait identity and pre-cleanup bytes."""

    def read(name: str) -> dict[str, object]:
        path = retained_artifact_path(
            directory, files.get(selected.identifier + "-" + name)
        )
        return record(json.loads(read_private_artifact(path)))

    stock = StockContract(selection)
    entered = read("stock-launcher-operation.json")
    output = read("launcher-output-private.json")
    ended = read("emulator-launcher-exit.json")
    cleanup = read("emulator-cleanup-start.json")
    identity = _launcher_lookup_attempt(
        probe=probe,
        selected=selected,
        stock=stock,
        entered=entered,
        media=read("selection.json"),
    )
    code, state = _launcher_lookup_output(output, stock)
    ended_state = record(ended.get("private_output"))
    shared_state = {
        key: state.get(key)
        for key in (
            "retained_bytes",
            "observed_bytes",
            "reader_started_monotonic",
            "overflow",
            "eof",
            "read_failed",
            "cancelled",
            "draining",
        )
    }
    clock = record(entered.get("clock"))
    started = number(entered.get("started_monotonic"))
    observed = number(ended.get("observed"))
    if (
        output.get("launcher") != {**identity, "returncode": code}
        or ended.get("launcher") != {**identity, "code": code}
        or cleanup.get("launcher") != ended["launcher"]
        or any(type(record(output["launcher"]).get(key)) is not int for key in identity)
        or ended.get("emulator", False) is not None
        or cleanup.get("emulator", False) is not None
        or ended.get("boundary") != "launcher-exit"
        or ended.get("previous_boundary") != "stock-launcher"
        or cleanup.get("boundary") != "cleanup-start"
        or cleanup.get("previous_boundary") != "failure"
        or ended.get("case") != selected.identifier
        or cleanup.get("case") != selected.identifier
        or not isinstance(ended.get("probe"), dict)
        or ended.get("probe") != cleanup.get("probe")
        or clock.get("name") != "CLOCK_MONOTONIC"
        or ended.get("clock") != clock
        or cleanup.get("clock") != clock
        or ended_state != shared_state
        or not number(ended_state.get("reader_started_monotonic"))
        <= started
        <= observed
        < started + ExitBudgets().startup
        or observed >= number(cleanup.get("observed"))
    ):
        message = "Stock launcher refusal lacks an original pre-cleanup exit"
        raise NativeError(message)
