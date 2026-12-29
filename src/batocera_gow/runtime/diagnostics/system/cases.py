"""Finite named system steps selected by the installed dispatcher."""

from batocera_gow.runtime.selection import ImageSelection

from .state import CONFIGURATION, REFUSALS
from .timing.contracts import timing_steps
from .windows_sdl.contracts import LEAVES as WINDOWS_SDL_LEAVES
from .windows_sdl.contracts import STEPS as WINDOWS_SDL_STEPS
from .winebus.contracts import LEAVES as WINEBUS_LEAVES

PACKAGED_STEPS = (
    "installed-runtime-imports",
    "stock-dependencies",
    "protected-assets",
    "runtime-help",
    "runtime-check",
    "stock-api",
    "stock-catalog-shortcuts",
)


def expected_steps(identifier: str, selection: ImageSelection) -> tuple[str, ...]:
    """Return finite required substeps, not caller-generated parameter grids."""
    if identifier == "system/packaged-runtime":
        return PACKAGED_STEPS
    if identifier == "system/userdata-lifecycle":
        return (
            "fresh-stock-population",
            "repeat-user-preservation",
            "preexisting-libraries",
        )
    if identifier == "system/userdata-refusals":
        return REFUSALS
    if identifier == "system/configuration-refusals":
        return (
            *CONFIGURATION,
            *(("legacy-session-backend",) if selection.release == "44" else ()),
        )
    if identifier in WINEBUS_LEAVES or identifier in WINDOWS_SDL_LEAVES:
        return WINEBUS_LEAVES.get(identifier, WINDOWS_SDL_STEPS)
    if identifier.startswith("system/timing/"):
        return timing_steps(identifier)
    message = "Unknown installed system probe"
    raise ValueError(message)
