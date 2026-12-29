"""Prechord publication fixtures."""

import base64
import json
from pathlib import (
    Path,
)

from batocera_gow.common.records import (
    record,
)
from batocera_gow.host.native.case import (
    NativeCase,
)
from batocera_gow.host.native.configuration import (
    NativeConfig,
)
from batocera_gow.runtime.integration_cases import (
    CaseDefinition,
)
from batocera_gow.runtime.resources import (
    publish_json,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)
from tests.integration.local.native.validation.evidence_fixtures import (
    MISSING_OBSERVATION,
    alter_observations,
)


def publish_pre_chord_fixture(
    producer: Path, definition: CaseDefinition, selection: ImageSelection
) -> None:
    """Model the exact retained refuse-before-chord route with private source bytes."""
    producer.mkdir(mode=0o700)
    actor = {"pid": 19, "start": 200}
    pre_chord = definition.control == "pre-chord-death"
    boundary = "before-chord" if pre_chord else "readiness"
    condition = (
        "Launcher exited before native chord"
        if pre_chord
        else "Emulator transition deadline expired"
    )
    mount: dict[str, object] = {
        "filesystem": "tmpfs",
        "capacity_bytes": 64 * 1024**2,
        "available_bytes": 64 * 1024**2,
        "mount_id": "50",
        "uid": 1000,
        "gid": 1000,
        "writer_directory": "/userdata/system/configs/duckstation",
        "resolved_directory": "/home/retro/.native-source-logs/duckstation",
        "rotated_logs": "same-filesystem",
    }
    rechecked = {**mount, "available_bytes": 64 * 1024**2 - 4096}
    sample = b"Original private DuckStation bytes\xff\n"
    source_settlement = {
        "status": "failed",
        "writer_settled": False,
        "read_eof": False,
        "exit_deadline": None,
        "initial_supervision": None,
        "partial_containment": rechecked,
    }
    probe: dict[str, object] = {
        "case": definition.legacy_name,
        "image_selection": selection.record(),
        "backend": "duckstation",
        "status": "failed",
        "negative_control": definition.control,
        "intentional_fault": {
            "boundary": boundary,
            "control": definition.control,
            "applied": True,
            **actor,
        },
        "expected_refusal": {
            "boundary": boundary,
            "control": definition.control,
            "status": "observed",
            "condition": condition,
        },
        "original_failure": {
            "class": "TransitionError",
            "message": condition,
            "operation": "emulator-startup",
        },
        "readiness_observation": {
            "emulator": actor,
            "core_loaded": True,
            "forced_teardown": pre_chord,
        },
        "source_log_containment": mount,
        "source_log_settlement": source_settlement,
        "cleanup": {"status": "passed", "forced_emulator_teardown": True, "errors": []},
        "stock_integrity": {"unchanged": True},
    }
    source: dict[str, object] = {
        "schema": 1,
        **actor,
        "sample_bytes": len(sample),
        "sample_truncated": False,
        "stdout_base64": base64.b64encode(sample).decode(),
        "settlement": source_settlement,
    }
    publish_json(producer / "emulator-probe.json", probe)
    publish_json(producer / "duckstation-source-log-private.json", source)
    publish_json(producer / "source-log-containment.json", mount)
    publish_json(producer / "duckstation-provider-actor.json", {"actor": actor})
    publish_json(producer / "stock-launcher-operation.json", {"status": "entered"})
    (producer / "selected.log").write_bytes(b"Expected pre-chord refusal\n")


def pre_chord_case_row(
    directory: Path,
    case: NativeCase,
    native_config: NativeConfig,
    definition: CaseDefinition,
) -> dict[str, object]:
    """Bind the transferred originals to the common reducer's owned case context."""
    selection = native_config.image_selection
    declaration = definition.record(selection)
    origin = {
        "case_id": definition.id,
        "image": native_config.image,
        "build_id": native_config.build_id,
    }
    declared_context: dict[str, object] = {
        **origin,
        "contract_version": definition.contract_version,
        "selection": selection.record(),
        "declaration": declaration,
        "debug": native_config.debug,
    }
    publish_json(directory / "case-context.json", declared_context)
    publish_json(
        directory / "case-observations.json",
        {
            **origin,
            "schema": 1,
            "resource_case_id": case.case_id,
            "token": case.token,
            "configuration": native_config.context_record(),
            "payload": {},
            "runner": {},
            "pin": {},
            "container_id": "fixture",
            "lobby_id": "fixture",
        },
    )
    publish_json(
        directory / "integration-manifest.json",
        {"version": 1, "selection": selection.record(), "cases": [declaration]},
    )
    files = {
        key.removeprefix(case.name + "-"): filename
        for key, filename in case.captures.items()
    }
    files.update(
        {
            "case-context.json": "case-context.json",
            "case-observations.json": "case-observations.json",
            "integration-manifest.json": "integration-manifest.json",
        }
    )
    return {
        **declared_context,
        "behavior": "passed",
        "cleanup": {
            "status": "passed",
            "errors": [],
            "state_removed": True,
            "container_absent": True,
            "lobby_absent": True,
            "startup_resolved": True,
        },
        "reached_stages": list(definition.successful_stages()),
        "process_settlement": dict.fromkeys(
            (
                "payload_received",
                "exit_observed",
                "stdout_eof",
                "stderr_eof",
                "settled",
            ),
            True,
        ),
        "evidence": {"files": files},
    }


def damage_pre_chord_receipts(private: Path, probe: Path, damage: str) -> None:
    """Change the selected observation without changing unrelated prerequisites."""
    mount_changes: dict[str, tuple[tuple[str, ...], object]] = {
        "missing-recheck": (("partial_containment",), MISSING_OBSERVATION),
        "different-mount": (("partial_containment", "mount_id"), "51"),
        "exhausted": (("partial_containment", "available_bytes"), 0),
    }
    mount_change = mount_changes.get(damage)
    if mount_change is not None:
        path, value = mount_change
        for receipt, log in ((private, "settlement"), (probe, "source_log_settlement")):
            facts = record(json.loads(receipt.read_bytes()))
            alter_observations(facts, {(log, *path): value})
            receipt.write_bytes(json.dumps(facts).encode())
        return
    receipt_changes: dict[str, tuple[Path, str, object]] = {
        "wrong-actor": (private, "pid", 20),
        "bad-sample": (private, "stdout_base64", "AAAA"),
        "unobserved": (probe, "expected_refusal", MISSING_OBSERVATION),
        "terminal": (probe, "transition", {"same_emulator_exited": True}),
    }
    receipt, name, value = receipt_changes[damage]
    facts = record(json.loads(receipt.read_bytes()))
    alter_observations(facts, {(name,): value})
    receipt.write_bytes(json.dumps(facts).encode())
