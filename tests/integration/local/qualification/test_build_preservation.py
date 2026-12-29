"""Require original selected-image preservation without worktree fingerprints."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.host.qualification.workflow import preservation_evidence


@pytest.mark.parametrize(
    "damage",
    [
        "legacy",
        "image",
        "build-id",
        "result",
        "report",
        "stock-path",
        "diagnostic",
        "escape",
    ],
)
def test_preservation_requires_actual_normal_image_bound_bytes(
    checkout: tuple[BuildSnapshot, Path, Path],
    damage: str,
) -> None:
    """A success flag, stale report or diagnostic result cannot become reuse proof."""
    snapshot, manifest, stock = checkout
    document = json.loads(manifest.read_bytes())
    if damage == "legacy":
        del document["preservation"]
    elif damage == "image":
        document["preservation"]["image"] = "sha256:" + "e" * 64
    elif damage == "build-id":
        document["preservation"]["build_id"] = "0" * 32
    elif damage == "result":
        document["preservation"]["result"]["added_paths"] = -1
    elif damage == "report":
        (
            manifest.parent / "verification-fixture/inventory-verification.json"
        ).write_bytes(b"{}")
    elif damage == "stock-path":
        document["preservation"]["stock"] = "../stock-manifest.json"
    elif damage == "diagnostic":
        document["diagnostic_only"] = True
    else:
        document["preservation"]["report"] = "../inventory.json"
    manifest.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises((NativeError, OSError)):
        preservation_evidence(snapshot, manifest, stock)


def test_preservation_reuses_selected_build_after_worktree_edits(
    checkout: tuple[BuildSnapshot, Path, Path],
) -> None:
    """Later source edits and JSON formatting do not invalidate build results."""
    snapshot, manifest, stock = checkout
    retained = preservation_evidence(snapshot, manifest, stock)
    (snapshot.root / "uv.lock").write_text("later source edit", encoding="utf-8")
    report = manifest.parent / "verification-fixture/inventory-verification.json"
    report.write_text(
        json.dumps(json.loads(report.read_bytes()), indent=2), encoding="utf-8"
    )
    stock.write_text(
        json.dumps(json.loads(stock.read_bytes()), indent=2), encoding="utf-8"
    )
    assert preservation_evidence(snapshot, manifest, stock) == retained
    assert retained["build_id"] == snapshot.build_id
