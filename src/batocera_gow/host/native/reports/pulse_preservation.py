"""Reopen original case-local Pulse observations and their ordered shared proof."""

import json
from collections.abc import Mapping
from itertools import groupby, pairwise
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.paths import retained_artifact_path
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.saved_contracts import same_facts
from batocera_gow.host.native.validation.audio_contracts import (
    AudioObservationError,
    PulseSample,
)
from batocera_gow.host.native.validation.pulse_preservation import (
    require_pulse_case_preservation,
)
from batocera_gow.runtime.integration_cases import get_case

_MIN_HEALTH_OBSERVATIONS = 2


def _pulse_case_scope(
    directory: Path, row: dict[str, object]
) -> dict[str, object] | None:
    """Join report ownership to the original case-local observation record."""
    owner = record(row.get("ownership"))
    if (
        row.get("status") not in ("passed", "visual review pending")
        and owner.get("create_dispatched") is False
    ):
        return None
    original = record(
        json.loads(read_private_artifact(directory / "case-observations.json"))
    )
    configuration = record(original.get("configuration"))
    if (
        not same_facts(original.get("schema"), 1)
        or original.get("case_id") != row.get("case_id")
        or configuration.get("image") != row.get("image")
        or configuration.get("build_id") != row.get("build_id")
        or any(
            not same_facts(owner.get(key), original.get(source))
            for key, source in (
                ("case_id", "resource_case_id"),
                ("lobby_id", "lobby_id"),
                ("container_id", "container_id"),
                ("state_identity", "pin"),
            )
        )
    ):
        message = "Original Pulse lobby ownership differs from the case observations"
        raise NativeError(message)
    return original


def _pulse_case_directories(
    root: Path, report: Mapping[str, object]
) -> tuple[dict[Path, tuple[int, dict[str, object], str]], set[Path]]:
    """Index session case directories and identify those that need observations."""
    rows: dict[Path, tuple[int, dict[str, object], str]] = {}
    required = set()
    for ordinal, value in enumerate(sequence(report.get("cases"))):
        row = record(value)
        definition = get_case(text(row.get("case_id")))
        if definition.adapter != "session":
            continue
        owner = row.get("ownership")
        must_observe = row.get("status") in ("passed", "visual review pending") or (
            isinstance(owner, dict) and owner.get("create_dispatched") is True
        )
        if row.get("artifact_directory") is None:
            if must_observe:
                message = "Original Pulse case observation owner is missing"
                raise NativeError(message)
            continue
        directory = retained_artifact_path(root, row["artifact_directory"])
        if directory in rows:
            message = "Original Pulse case ownership is ambiguous"
            raise NativeError(message)
        rows[directory] = (ordinal, row, definition.legacy_name)
        if must_observe:
            required.add(directory)
    return rows, required


def _pulse_case_batches(
    *, path: Path, report: Mapping[str, object], origins: list[str]
) -> list[tuple[dict[str, object], list[tuple[str, str]]]]:
    """Bind ordered health artifacts to their original case directory and phase."""
    rows, required = _pulse_case_directories(path.parent, report)
    phases = [
        text(timing.get("phase"))
        for value in sequence(report.get("timings"))
        if (timing := record(value)).get("operation") == "snapshot"
    ]
    if len(phases) != len(origins):
        message = "Original Pulse observations lack their ordered snapshot phases"
        raise NativeError(message)
    keyed = []
    for phase, origin in zip(phases, origins, strict=True):
        artifact = retained_artifact_path(path.parent, origin)
        keyed.append((artifact.parent, phase, origin))
    batches = []
    last_case = -1
    for directory, entries in groupby(keyed, key=lambda entry: entry[0]):
        if directory not in rows or rows[directory][0] <= last_case:
            message = "Original Pulse observation belongs to a different case or order"
            raise NativeError(message)
        last_case, row, legacy = rows[directory]
        required.discard(directory)
        samples = [
            (phase.removeprefix(legacy + ":"), origin)
            for _, phase, origin in entries
            if phase == "preflight" or phase.startswith(legacy + ":")
        ]
        if not samples:
            message = "Original Pulse case observations or phase bindings are missing"
            raise NativeError(message)
        batches.append((row, samples))
    if required or sum(len(entries) for _, entries in batches) != len(origins):
        message = "Original Pulse case observations or phase bindings are missing"
        raise NativeError(message)
    return batches


def service_preservation(
    path: Path, report: Mapping[str, object]
) -> list[dict[str, object]]:
    """Recompute shared preservation without changing the original observations."""
    origins = [
        text(value) for value in sequence(report.get("service_health_observations"))
    ]
    if len(origins) < _MIN_HEALTH_OBSERVATIONS or len(set(origins)) != len(origins):
        message = (
            "Original before/after shared service health observations "
            "are missing or ambiguous"
        )
        raise NativeError(message)
    assessments: list[dict[str, object]] = []
    previous: PulseSample | None = None
    preflight = record(report.get("preflight"))
    server = "unix:" + str(Path(text(preflight.get("runtime_local"))) / "pulse-socket")
    for row, entries in _pulse_case_batches(path=path, report=report, origins=origins):
        samples = [
            PulseSample(
                phase,
                origin,
                record(
                    json.loads(
                        read_private_artifact(
                            retained_artifact_path(path.parent, origin)
                        )
                    )
                ),
            )
            for phase, origin in entries
        ]
        boundaries = pairwise(
            [previous.origin, *(sample.origin for sample in samples)]
            if previous is not None
            else [sample.origin for sample in samples]
        )
        directory = retained_artifact_path(path.parent, row["artifact_directory"])
        try:
            original = _pulse_case_scope(directory, row)
            derived = require_pulse_case_preservation(
                samples,
                preflight=preflight,
                previous=previous,
                case=row if original is not None else None,
                witnesses=original if original is not None else {},
            )
        except AudioObservationError as error:
            raise NativeError(str(error)) from error
        assessments.extend(
            {
                **assessment,
                "run": str(path),
                "image": report.get("image"),
                "build_id": report.get("build_id"),
                "selected_server": server,
                "before_origin": before,
                "after_origin": after,
            }
            for assessment, (before, after) in zip(derived, boundaries, strict=True)
        )
        previous = samples[-1]
    if previous is None or not same_facts(
        previous.health, report.get("service_health")
    ):
        message = "Saved latest service health differs from its original observation"
        raise NativeError(message)
    return assessments
