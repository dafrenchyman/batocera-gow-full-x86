"""Bounded pixels observations for owned emulator diagnostics."""

from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    MIN_RENDER_COLORS,
    MIN_RENDER_HEIGHT,
    MIN_RENDER_WIDTH,
)


def rendered_content(path: Path) -> bool:
    """Reject blank/uninitialized output, never use pixel changes as an oracle.

    This predicate is used only with a live active emulator and loaded exact
    core. It does not identify gameplay, title screens or client video.
    """
    # Pillow is a stock runtime dependency, not required by media-only consumers.
    from PIL import Image  # noqa: PLC0415

    with Image.open(path) as image:
        image.load()
        width, height = image.size
        if width < MIN_RENDER_WIDTH or height < MIN_RENDER_HEIGHT:
            return False
        # Ignore side bezels and outer borders without cutting off a dark
        # game's HUD or terrain merely because its vertical center is black.
        center = image.crop((width // 4, height // 8, width * 3 // 4, height * 7 // 8))
        colors = center.convert("RGB").getcolors(maxcolors=16)
        return colors is None or len(colors) >= MIN_RENDER_COLORS
