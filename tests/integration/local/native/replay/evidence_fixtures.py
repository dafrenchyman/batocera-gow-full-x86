"""Evidence fixtures."""

import json
from pathlib import Path

from batocera_gow.common.records import record
from tests.integration.local.native.validation.evidence_fixtures import (
    MISSING_OBSERVATION,
    alter_observations,
)


def damage_replay_evidence(
    row: dict[str, object],
    capture_path: Path,
    proof_path: Path,
    damage: str,
) -> None:
    """Damage retained proof while keeping each independent failure observable.

    Args:
        row: Mutable case summary from a real modeled coordinator run.
        capture_path: Persisted complete probe artifact for that case.
        proof_path: Committed selected-input identity.
        damage: Selected absence, corruption or inconsistent observation scenario.
    """
    captures = record(row["captures"])
    probe = record(json.loads(capture_path.read_bytes()))
    if damage == "unlisted":
        del captures[capture_path.name]
    elif damage == "missing":
        capture_path.unlink()
    elif damage == "corrupt":
        capture_path.with_name(
            capture_path.name.replace("emulator-probe.json", "emulator-before-exit.png")
        ).write_bytes(b"changed after publication")
    elif damage == "stale-identity":
        proof = record(json.loads(proof_path.read_bytes()))
        qualification = record(proof["qualification"])
        identity = record(qualification["identity"])
        identity["profile"] = "stale-profile"
        qualification["identity"] = identity
        proof["qualification"] = qualification
        proof_path.write_text(json.dumps(proof), encoding="utf-8")
    else:
        changes: dict[str, dict[tuple[str, ...], object]] = {
            "wrong-case": {("case",): "nes-fceumm"},
            "lossy-environment": {
                ("native_device_consumption", "environment"): MISSING_OBSERVATION,
            },
            "invalid-environment": {
                (
                    "native_device_consumption",
                    "environment",
                    "suite_mapping_consumed",
                ): False,
            },
        }
        alter_observations(probe, changes.get(damage, {}))
        if damage == "summary-mismatch":
            alter_observations(
                row,
                {("report", "negative_control"): "withheld-chord"},
            )
        data = b"{incomplete" if damage == "malformed" else json.dumps(probe).encode()
        capture_path.write_bytes(data)
        captures[capture_path.name] = capture_path.name
    row["captures"] = captures
