"""Exact generated payload names admitted for guarded output retirement."""

import re
import stat
from pathlib import Path

ASSEMBLY_PAYLOADS = (
    "stock-root.tar",
    "stock-share.tar",
    "release.img",
    "fat",
    "root",
    "batocera",
    "rufomaculata",
    "share-inventory-root",
    "guestfs-cache",
    "tmp",
)
PACKAGE_PAYLOADS = (
    "final-root.tar",
    "dependency.tar",
    "compiled.tar",
    "project.tar",
    "root",
    "tmp",
    "staging",
)
VERIFICATION_PAYLOADS = ("image-save.tar", "filesystem-layer.tar", "unpacked", "tmp")
PAYLOAD_CONTRACTS = (
    ("assembly-", ASSEMBLY_PAYLOADS, "assembly-manifest.json", "stock_paths"),
    ("packaging-", PACKAGE_PAYLOADS, "package-manifest.json", "verified_stock_paths"),
    (
        "verification-",
        VERIFICATION_PAYLOADS,
        "inventory-verification.json",
        "verified_stock_paths",
    ),
)
WORKING_PROFILES = (("43.1", "generic"), ("44", "v3"))
PIN_PARTS = 5
RETIREMENT_INTENT = "payload-retirement-intent.json"
RETIREMENT_OUTCOME = "payload-retirement-outcome.json"
_PUBLIC_GENERATION = re.compile(
    r"assembly-[0-9a-f]{32}|verification-[a-z0-9_]{8}|"
    r"packaging-batocera-v(?:43\.1-generic|44-v3)-build-[0-9a-f]{32}"
)


def public_payload_name(value: object) -> str | None:
    """Name only canonical generated relative paths in a public cleanup report."""
    if not isinstance(value, str):
        return None
    parts = value.split("/")
    has_attempt = re.fullmatch(r"attempt-[0-9a-f]{32}", parts[0]) is not None
    if has_attempt:
        parts = parts[1:]
    if len(parts) == 1 and has_attempt and standalone_mode(parts[0]) is not None:
        return value
    if len(parts) not in (1, 2) or not _PUBLIC_GENERATION.fullmatch(parts[0]):
        return None
    if len(parts) == 1 or any(
        parts[0].startswith(prefix) and parts[1] in names
        for prefix, names, _record, _key in PAYLOAD_CONTRACTS
    ):
        return value
    return None


def standalone_mode(name: str) -> int | None:
    """Return the generated standalone type without granting ownership."""
    if name == "bridge.tar":
        return stat.S_IFREG
    if re.fullmatch(r"(?:windows-support|parent-support)-[0-9a-f]{32}", name):
        return stat.S_IFDIR
    return None


def standalone_disposition(path: Path) -> str:
    """Observe generated payload presence and type without following symlinks."""
    try:
        mode = stat.S_IFMT(path.lstat().st_mode)
    except FileNotFoundError:
        return "absent"
    if mode == stat.S_IFLNK:
        return "symlink-preserved"
    return "intermediate" if mode == standalone_mode(path.name) else "unexpected-type"


def available(path: Path) -> bool:
    """Count dangling symlinks as present; only a missing entry is absent."""
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True
