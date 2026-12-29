"""Publish modeled MrBoom artifacts for independent saved-review consumers."""

import json
from pathlib import Path

from batocera_gow.common.records import sequence
from batocera_gow.host.native.reports.legacy_review import review_mrboom_artifacts
from batocera_gow.host.native.reports.matrix_contracts import MRBOOM_CAPTURES
from batocera_gow.host.native.reports.projection import selected_probe_evidence
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.reports.mrboom.observation_fixtures import V44
from tests.integration.local.native.validation.evidence_fixtures import fixture_png

from .model_fixtures import (
    STOCK_CONTENT,
    legacy_mrboom_probe,
    mrboom_probe,
    mutable_receipt,
)


def published_mrboom_files(
    tmp_path: Path, *, image: str = "sha256:" + "d" * 64
) -> tuple[Path, Path, Path, bytes]:
    """Publish historical schema1 review component inputs, not native acceptance."""
    root = tmp_path / "native"
    root.mkdir(mode=0o700)
    probe, receipt = mrboom_probe()
    blobs = {
        "mrboom-mrboom-emulator-probe.json": json.dumps(
            selected_probe_evidence(probe)
        ).encode(),
        "mrboom-mrboom-stock-game-stop-receipt.json": json.dumps(receipt).encode(),
        **{"mrboom-mrboom-" + name: fixture_png() for name in MRBOOM_CAPTURES},
    }
    for name, data in blobs.items():
        path = root / name
        path.write_bytes(data)
        path.chmod(0o600)
    stock = tmp_path / "stock.json"
    stock.write_text(
        json.dumps({"entries": {STOCK_CONTENT: {"path": STOCK_CONTENT}}}),
        encoding="utf-8",
    )
    report: dict[str, object] = {
        "schema": 1,
        "status": "passed",
        "evidence_complete": True,
        "cleanup_complete": True,
        "selectors": ["mrboom/wayland"],
        "image": image,
        "source": "e" * 40,
        "build_id": "f" * 32,
        "stock_inventory": {STOCK_CONTENT: {"path": STOCK_CONTENT}},
        **V44.record(),
        "requested_mode": {"width": 1, "height": 1, "refresh": 60},
        "mrboom_display": "wayland",
        "cases": [
            {
                "name": "mrboom-mrboom",
                "status": "passed",
                "report": probe,
                "captures": {name: name for name in blobs},
                "evidence": {"assertions_validated": True},
                "cleanup": {
                    "status": "passed",
                    "lobby_absent": True,
                    "container_absent": True,
                    "state_removed": True,
                },
            }
        ],
    }
    original = json.dumps(report).encode()
    report_path = root / "report.json"
    report_path.write_bytes(original)
    report_path.chmod(0o600)
    reviewed_path = review_mrboom_artifacts(
        report_path,
        stock,
        reviewer="operator",
        accepted=MRBOOM_CAPTURES,
        read_current=validate_saved_run,
    )
    return report_path, stock, reviewed_path / "report.json", original


def mutate_review_proof(path: Path, damage: str) -> None:
    """Change one external proof authority without changing its enclosing review."""
    proof = json.loads(path.read_bytes())
    if damage == "proof-schema":
        proof["schema"] = 2
    elif damage == "proof-report":
        proof["report"] = "original-report.json"
    elif damage == "proof-profile":
        proof["qualification"]["identity"]["profile"] = "different-profile"
    elif damage == "proof-qualifier":
        proof["qualification"]["status"] = "unqualified"
    elif damage == "proof-runtime":
        proof["qualification"]["identity"]["build_id"] = "0" * 32
    elif damage == "proof-identity":
        proof["qualification"]["identity"]["image"] = "sha256:" + "0" * 64
    else:
        proof["observations"]["native_device_consumed"] = False
    path.write_text(json.dumps(proof), encoding="utf-8")


def published_legacy_mrboom_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Publish selected43 evidence through the actual retained review boundary."""
    record = mutable_receipt

    raw, stock, _previous, _original = published_mrboom_files(tmp_path)
    report = record(json.loads(raw.read_bytes()))
    probe = legacy_mrboom_probe()
    report.update(
        **ImageSelection("43.1", "generic", "xwayland-openbox").record(),
        mrboom_display="x11",
    )
    row = record(sequence(report["cases"])[0])
    captures = record(row["captures"])
    captures.pop("mrboom-mrboom-stock-game-stop-receipt.json")
    row["report"] = probe
    raw.write_bytes(json.dumps(report).encode())
    private_probe = raw.parent / "mrboom-mrboom-emulator-probe.json"
    private_probe.write_bytes(json.dumps(selected_probe_evidence(probe)).encode())
    reviewed = (
        review_mrboom_artifacts(
            raw,
            stock,
            reviewer="legacy-operator",
            accepted=MRBOOM_CAPTURES,
            read_current=validate_saved_run,
        )
        / "report.json"
    )
    return raw, stock, reviewed
