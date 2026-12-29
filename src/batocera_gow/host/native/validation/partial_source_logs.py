"""Effect-free admission of partial source logs at observed refusal boundaries."""

import base64
import binascii
import re
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record, text_number
from batocera_gow.host.native.validation.source_logs import admit_source_log_containment
from batocera_gow.host.native.validation.structured_preservation import (
    assess_preservation,
)
from batocera_gow.runtime.integration_cases import CaseDefinition

_SOURCE_LOG_SAMPLE_BYTES = 64 * 1024


def admit_partial_source_sample(
    source: Mapping[str, object], actor: Mapping[str, object]
) -> None:
    """Check the private byte sample without classifying it as complete output."""
    message = "DuckStation pre-chord source-log sample lacks bounded actor output"
    encoded = source.get("stdout_base64")
    size = source.get("sample_bytes")
    truncated = source.get("sample_truncated")
    if (
        type(source.get("schema")) is not int
        or source["schema"] != 1
        or not all(
            type(source.get(key)) is int and source[key] == actor[key] for key in actor
        )
        or type(size) is not int
        or not 0 < size <= _SOURCE_LOG_SAMPLE_BYTES
        or type(truncated) is not bool
        or (truncated and size != _SOURCE_LOG_SAMPLE_BYTES)
        or not isinstance(encoded, str)
        or len(encoded) != ((size + 2) // 3) * 4
    ):
        raise NativeError(message)
    try:
        if len(base64.b64decode(encoded, validate=True)) != size:
            raise NativeError(message)
    except (binascii.Error, ValueError) as error:
        raise NativeError(message) from error


def admit_partial_source_containment(
    definition: CaseDefinition,
    startup: Mapping[str, object],
    probe: Mapping[str, object],
    source: Mapping[str, object],
) -> None:
    """Join the pre-input mount and the recheck of the pinned writer descriptor."""
    log = record(probe.get("source_log_settlement"))
    rechecked = record(log.get("partial_containment"))
    mount_id = startup.get("mount_id")
    admit_source_log_containment(startup, definition)
    admit_source_log_containment(rechecked, definition)
    if (
        log.get("status") != "failed"
        or log.get("writer_settled") is not False
        or log.get("read_eof") is not False
        or any(
            log.get(key, False) is not None
            for key in ("exit_deadline", "initial_supervision")
        )
        or any(
            key in log
            for key in ("supervision", "completed_monotonic", "partial_failure")
        )
        or assess_preservation(log, record(source.get("settlement"))).get("equivalent")
        is not True
        or assess_preservation(
            startup, record(probe.get("source_log_containment"))
        ).get("equivalent")
        is not True
        or not isinstance(mount_id, str)
        or re.fullmatch(r"[1-9][0-9]*", mount_id) is None
        or any(type(startup.get(key)) is not int for key in ("uid", "gid"))
        or any(
            type(value.get("available_bytes")) is not int
            or not (
                0
                < text_number(value["available_bytes"])
                <= text_number(value["capacity_bytes"])
            )
            for value in (startup, rechecked)
        )
        or assess_preservation(
            {key: item for key, item in startup.items() if key != "available_bytes"},
            {key: item for key, item in rechecked.items() if key != "available_bytes"},
        ).get("equivalent")
        is not True
    ):
        message = "DuckStation pre-chord source log lacks its containment recheck"
        raise NativeError(message)


def duckstation_refusal_actor(
    probe: Mapping[str, object], control: str
) -> dict[str, object]:
    """Identify the bounded writer at the observed refusal, not at teardown."""
    boundaries = {
        "withhold-readiness": "readiness",
        "wrong-window": "active-window",
        "withhold-chord": "native-chord",
        "early-native-exit": "before-no-exit-barrier",
    }
    boundary = boundaries.get(control)
    refusal = record(probe.get("expected_refusal"))
    fault = record(probe.get("intentional_fault"))
    original = record(probe.get("original_failure"))
    readiness = record(probe.get("readiness_observation"))
    actor = record(readiness.get("emulator"))
    if (
        boundary is None
        or probe.get("negative_control") != control
        or probe.get("status") != "failed"
        or refusal.get("status") != "observed"
        or refusal.get("boundary") != boundary
        or fault.get("boundary") != boundary
        or refusal.get("condition") != original.get("message")
        or record(probe.get("cleanup")).get("errors") != []
        or set(actor) != {"pid", "start"}
        or not all(type(value) is int and value > 0 for value in actor.values())
        or (
            control != "withhold-chord"
            and any(
                type(fault.get(key)) is not int or fault[key] != actor[key]
                for key in actor
            )
        )
        or any(
            key in probe
            for key in (
                "transition",
                "termination_observation",
                "stock_completion",
                "renderer",
            )
        )
    ):
        message = "DuckStation source log lacks its observed refusal actor"
        raise NativeError(message)
    return actor


def pre_chord_refusal_actor(probe: Mapping[str, object]) -> dict[str, object]:
    """A partial sample is due only for the original observed pre-chord fault."""
    refusal = record(probe.get("expected_refusal"))
    fault = record(probe.get("intentional_fault"))
    original = record(probe.get("original_failure"))
    readiness = record(probe.get("readiness_observation"))
    actor = {key: fault.get(key) for key in ("pid", "start")}
    condition = refusal.get("condition")
    cleanup = record(probe.get("cleanup"))
    if (
        probe.get("status") != "failed"
        or probe.get("negative_control") != "pre-chord-death"
        or refusal.get("status") != "observed"
        or fault.get("applied") is not True
        or any(
            value.get("control") != "pre-chord-death"
            or value.get("boundary") != "before-chord"
            for value in (refusal, fault)
        )
        or condition
        not in (
            "Launcher exited before native chord",
            "Pinned emulator changed or died before chord",
        )
        or original.get("class") != "TransitionError"
        or original.get("message") != condition
        or original.get("operation") != "emulator-startup"
        or readiness.get("core_loaded") is not True
        or readiness.get("forced_teardown") is not True
        or not all(type(value) is int and value > 0 for value in actor.values())
        or assess_preservation(actor, record(readiness.get("emulator"))).get(
            "equivalent"
        )
        is not True
        or any(
            key in probe
            for key in (
                "chord",
                "transition",
                "termination_observation",
                "stock_completion",
                "renderer",
            )
        )
        or cleanup.get("forced_emulator_teardown") is not True
        or cleanup.get("status") != "passed"
        or cleanup.get("errors") != []
    ):
        message = "DuckStation pre-chord source log lacks its observed refusal boundary"
        raise NativeError(message)
    return actor
