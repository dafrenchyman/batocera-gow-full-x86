"""Native report dispositions and required original capture identities."""

from batocera_gow.runtime.selection import ImageSelection

OUTCOMES = (
    "passed",
    "failed",
    "skipped-no-media",
    "blocked",
    "interrupted",
    "not-run",
    "inapplicable",
    "visual review pending",
)
NO_MEDIA = "Skipped: no compatible mounted media"
MRBOOM_CAPTURES = (
    "mrboom-title.png",
    "mrboom-menu-open-1.png",
    "mrboom-menu-open-2.png",
    "mrboom-menu-closed.png",
)
XENIA_CASE = "xbox360-xenia-canary"
XENIA_CAPTURES = (
    "xenia-fresh-before-input.png",
    "xenia-fresh-after-input.png",
    "xenia-cold-before-input.png",
    "xenia-cold-after-input.png",
)
XEMU_CASE = "xbox-xemu"
XEMU_CAPTURES = ("emulator-before-exit.png",)
LEGACY_VISUAL_CASES = ("mrboom-mrboom", XENIA_CASE)
VISUAL_CASES = (*LEGACY_VISUAL_CASES, XEMU_CASE)
CURRENT_NATIVE_REPORT_SCHEMA = 3


def visual_cases(selection: ImageSelection) -> tuple[str, ...]:
    """Require selected-guest review for native44 xemu, not the legacy route."""
    return (
        VISUAL_CASES
        if selection.display_backend == "stock-labwc"
        else LEGACY_VISUAL_CASES
    )
