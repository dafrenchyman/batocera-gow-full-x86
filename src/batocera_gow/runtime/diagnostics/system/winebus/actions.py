"""Fixed app-user Winebus lifecycle and no-repair controls."""

import base64
import os
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.observations import failure
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .commands import checked_readiness
from .contracts import LIVE, ROOT, STRUCTURAL, UPDATE, expected_refusal
from .prefix import (
    baseline_copy,
    damage,
    load_receipt,
    prefix_identity,
    require_unchanged,
    snapshot,
)


def app_action(  # noqa: C901, PLR0912, PLR0915 - finite independent controls share the same no-repair comparison boundary.
    name: str, selection: ImageSelection
) -> dict[str, object]:
    """Run one app-user control and retain exact readiness or refusal facts."""
    action = name
    validating = name.startswith("validate-")
    name = name.removeprefix("validate-")
    wine = Path(StockContract(selection).wine)
    epoch = (
        wine.parent.parent / "share/wine/wine.inf"
    ).stat().st_mtime_ns // 1_000_000_000
    directory = ROOT / (action + "-evidence")
    directory.mkdir(mode=0o700)
    if name in ("baseline", "fresh"):
        prefix = ROOT / ("baseline" if name == "baseline" else "lifecycle")
    elif name in ("warm", "cold", "current-lf", "current-crlf"):
        prefix = ROOT / "lifecycle"
    elif validating and name in LIVE:
        prefix = ROOT / name
    elif name in (*STRUCTURAL, *UPDATE):
        prefix = baseline_copy(name)
        damage(prefix, name, epoch)
    else:
        message = "Unknown installed Wine action"
        raise ValueError(message)
    if name in ("current-lf", "current-crlf"):
        ending = b"\n" if name == "current-lf" else b"\r\n"
        (prefix / ".update-timestamp").write_bytes(str(epoch).encode() + ending)
    before_identity = prefix_identity(prefix) if prefix.exists() else None
    before = snapshot(prefix) if name in (*STRUCTURAL, *UPDATE) else None
    result: dict[str, object] = {
        "status": "passed",
        "epoch": epoch,
        "wine": str(wine),
        "prefix": str(prefix),
    }
    timestamp = prefix / ".update-timestamp"
    stamp_before = timestamp.read_bytes() if timestamp.exists() else None
    try:
        ready = checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=os.environ,
            directory=directory,
            label=name,
        )
    except ReadinessError as error:
        if name not in (*STRUCTURAL, *UPDATE, *LIVE):
            raise
        receipt = load_receipt(directory / f"winebus-{name}-private.json")
        stage, message = expected_refusal(name)
        stages = receipt.get("stages")
        if (
            str(error) != message
            or not isinstance(stages, list)
            or stages[-1:] != [stage]
        ):
            raise
        result.update(refusal={"stage": stage, **failure(error)}, readiness=receipt)
    else:
        if name in (*STRUCTURAL, *UPDATE, *LIVE):
            message = "Damaged actual Wine prefix unexpectedly passed readiness"
            raise RuntimeError(message)
        expected = "initialized" if name in ("baseline", "fresh") else "ready"
        if ready != expected:
            message = "Wine initialization/reuse disposition differs"
            raise RuntimeError(message)
        result["readiness"] = load_receipt(directory / f"winebus-{name}-private.json")
    after_identity = prefix_identity(prefix)
    if before_identity is not None and before_identity != after_identity:
        message = "Wine guard replaced or relabeled its prefix"
        raise RuntimeError(message)
    result["prefix_identity"] = after_identity
    result["timestamp_before_base64"] = (
        base64.b64encode(stamp_before).decode("ascii")
        if stamp_before is not None
        else None
    )
    result["timestamp_after_base64"] = (
        base64.b64encode(timestamp.read_bytes()).decode("ascii")
        if timestamp.exists()
        else None
    )
    if before is not None:
        result["protected"] = require_unchanged(prefix, before)
        if object_record(result["readiness"]).get("commands") != []:
            message = "Structural/update refusal launched a Wine query actor"
            raise RuntimeError(message)
    return result
