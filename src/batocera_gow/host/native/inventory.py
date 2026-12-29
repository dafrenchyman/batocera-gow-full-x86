"""Selected stock inventory admission shared by native preparation and commands."""

import json
import re
import stat
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.qualification.admission import stock_inspection_scope
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA, PRESERVATION_SCHEMA
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract


def _inspection_metadata(value: object) -> dict[str, object]:
    """Project stock entries to the metadata observed by native diagnostics."""
    entry = record(value)
    common = {name: entry.get(name) for name in ("type", "mode", "uid", "gid")}
    kind = common["type"]
    size = entry.get("size", 0) if kind == stat.S_IFREG else 0
    link = entry.get("target", "") if kind == stat.S_IFLNK else ""
    if (
        any(type(item) is not int for item in common.values())
        or kind not in (stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK)
        or type(size) is not int
        or size < 0
        or not isinstance(link, str)
    ):
        message = "Stock diagnostic metadata is incomplete"
        raise NativeError(message)
    return {**common, "size": size, "link": link}


def load_integrity(
    build_path: Path,
    stock_path: Path,
    selectors: Sequence[str] = ("nes/fceumm",),
) -> tuple[str, str, str, dict[str, object]]:
    """Read selected stock inventory without comparing the current worktree."""
    build = record(json.loads(build_path.read_text(encoding="utf-8")))
    selection = ImageSelection.from_record(build)
    contract = StockContract(selection)
    if (
        build.get("schema") != BUILD_MANIFEST_SCHEMA
        or build.get("status") != "success"
        or build.get("inventory_verified") is not True
        or re.fullmatch(r"[a-f0-9]{32}", text(build.get("build_id"))) is None
    ):
        msg = "Successful exact-image stock inventory evidence required"
        raise NativeError(msg)
    preservation = record(build.get("preservation"))
    if (
        preservation.get("schema") != PRESERVATION_SCHEMA
        or preservation.get("image") != build.get("image_id")
        or preservation.get("build_id") != build.get("build_id")
    ):
        msg = "Selected stock/runtime preservation evidence differs"
        raise NativeError(msg)
    stock = record(
        record(json.loads(stock_path.read_text(encoding="utf-8"))).get("entries")
    )
    required, prefixes = stock_inspection_scope(selection, selectors)
    inventory: dict[str, object] = {
        name: _inspection_metadata(value)
        for name, value in stock.items()
        if (
            name in required
            or name.startswith("/etc/hotkeygen/")
            or (name.startswith(prefixes) and name.endswith(".py"))
        )
    }
    if not required.issubset(inventory) or not any(
        name.startswith(contract.package_root + "/evmapy/") and name.endswith(".py")
        for name in inventory
    ):
        msg = "Stock input/catalog inventory is incomplete"
        raise NativeError(msg)
    return (
        text(build.get("image_id")),
        text(build.get("adapter_revision")),
        text(build.get("input_sha256")),
        inventory,
    )
