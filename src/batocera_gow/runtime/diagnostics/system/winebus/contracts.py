"""Fixed installed Winebus controls and refusal boundaries."""

from pathlib import Path

ROOT = Path("/userdata/system/.system-winebus")
SERVICE = r"HKLM\System\CurrentControlSet\Services\winebus"
DEVICE = r"HKLM\System\CurrentControlSet\Enum\ROOT\WINE\WINEBUS"
CLASS = r"HKLM\System\CurrentControlSet\Control\Class"
GUID = "{4D36E97D-E325-11CE-BFC1-08002BE10318}"
PENDING = ".gow-winebus-initializing"
DRIVER = "drive_c/windows/system32/drivers/winebus.sys"
FILES = ("system.reg", "user.reg", "userdef.reg", DRIVER, ".update-timestamp", PENDING)
MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_RECEIPT_BYTES = 8 * 1024 * 1024
MAX_COMMAND_EVENTS = 32
COMMAND_SECONDS = 60
MAX_STREAM_BYTES = 65536
VALUE_FIELDS = 2
CLI_FIELDS = 2
STRUCTURAL = (
    "empty-prefix",
    "partial-prefix",
    "missing-system-registry",
    "missing-user-registry",
    "missing-default-registry",
    "missing-driver",
    "pending-initialization",
)
UPDATE = (
    "missing-timestamp",
    "stale-timestamp",
    "malformed-timestamp",
    "oversized-timestamp",
)
LIVE = (
    "disabled-service",
    "wrong-service-type",
    "wrong-service-image",
    "wrong-root-service",
    "wrong-root-class",
    "missing-root-driver",
    "wrong-root-driver",
    "wrong-class-inf",
)
LIFECYCLE = (
    "fresh",
    "warm",
    "independent-cold-boundary",
    "cold",
    "current-lf",
    "current-crlf",
)
LEAVES = {
    "system/winebus-lifecycle": LIFECYCLE,
    "system/winebus/refusal/incomplete-prefix": (
        "healthy-settled-baseline",
        *STRUCTURAL,
    ),
    "system/winebus/refusal/update-state": ("healthy-settled-baseline", *UPDATE),
    "system/winebus/refusal/live-service": ("healthy-settled-baseline", *LIVE),
}


def expected_refusal(name: str) -> tuple[str, str]:  # noqa: PLR0911 - fixed discriminating production refusal boundaries.
    """Return the exact production refusal stage and message for a fixed control."""
    if name == "pending-initialization":
        return (
            "prefix",
            (
                "Xbox360 prefix has an unfinished first-use setup; "
                "operator inspection is required and no repair was attempted"
            ),
        )
    if name in STRUCTURAL:
        return (
            "files",
            "Xbox360 prefix registry or Winebus driver is missing or unreadable",
        )
    if name == "missing-timestamp":
        return (
            "update",
            "Cannot establish Wine update compatibility; no query or repair attempted",
        )
    if name in UPDATE:
        return (
            "update",
            (
                "Xbox360 prefix has missing or incompatible Wine update state; "
                "operator-managed setup is required, not automatic repair"
            ),
        )
    if name == "disabled-service":
        return "root", "Winebus service is disabled or has an invalid startup policy"
    if name in ("missing-root-driver", "wrong-root-driver"):
        return (
            "root",
            "Winebus root device is not associated with the System class driver",
        )
    if name == "wrong-class-inf":
        return (
            "registration",
            "Winebus root device has no matching installed driver association",
        )
    return "root", "Winebus live service or root-device registration is incomplete"
