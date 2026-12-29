"""Finite timing controls and original installed fixture operands."""

from pathlib import Path

OWNERSHIP_STEPS = (
    "ownership-lf",
    "ownership-crlf",
    "equal-user",
    "edited-user",
    "deleted-user",
)
PRECEDENCE_STEPS = (
    "global",
    "system",
    "folder",
    "game",
    "reused-generated",
    "explicit-main-ordered-appends",
    "scoped-system-reuse",
    "scoped-folder-reuse",
    "scoped-game-reuse",
)
REFUSAL_BOUNDARIES = {
    "pending-journal": "interrupted timing ownership",
    "invalid-journal": "interrupted timing ownership",
    "duplicate-global": "duplicate timing keys",
    "symlink-policy": "Unsafe timing file",
    "symlink-journal": "Unsafe timing file",
    "symlink-generated": "Unsafe timing file",
    "symlink-generated-parent": "unsafe-parent",
    "unmanaged-generated": "generated timing",
    "edited-generated": "generated timing",
    "missing-stock-copy": "generated timing",
    "tampered-stock-copy": "generated timing",
    "removed-scoped-policy": "generated timing",
    "invalid-producer": "positive integer",
}
READER_BOUNDARIES = {
    "reader-unreadable": "Cannot read selected config",
    "reader-include": "Unsupported config include",
    "reader-ambiguous": "exactly one explicit main config",
    "reader-missing-value": "No explicit video_refresh_rate",
    "reader-invalid-number": "not numeric",
    "reader-route-mismatch": "stock-resolved configfile route",
}
REFUSAL_STEPS = (*REFUSAL_BOUNDARIES, *READER_BOUNDARIES)
SAME_RATE_STARTUPS = 2
ACTION_ARGV_COUNT = 2
SCOPED_RESTARTS = (120, 144)
BASE_POLICY = b"# protected operator settings\nsystem.language=fr_FR\n"
STOCK_POLICY = b"global.gfxbackend=gl\nmrboom.bezel=none\nmrboom.shaderset=none\n"
STOCK_ROM = Path("/usr/share/batocera/datainit/roms/mrboom/MrBoom.libretro")
GENERATED = Path("/userdata/system/configs/retroarch/retroarchcustom.cfg")
STOCK_COPY = GENERATED.parent / "config/remaps/common/common.rmp"
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


def timing_steps(identifier: str) -> tuple[str, ...]:
    """Return the finite named controls owned by one selectable timing leaf."""
    try:
        return {
            "system/timing/ownership": OWNERSHIP_STEPS,
            "system/timing/precedence": PRECEDENCE_STEPS,
            "system/timing/refusals": REFUSAL_STEPS,
        }[identifier]
    except KeyError as error:
        message = "Unknown timing system leaf"
        raise ValueError(message) from error
