"""Selection probe fixtures."""

from pathlib import (
    Path,
)

from batocera_gow.runtime.diagnostics.emulators.capture import Capture
from batocera_gow.runtime.diagnostics.emulators.configuration import CATALOG, ROMS
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.integration_cases import NATIVE_REPLAY_RECORD
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection


class SelectionOnlyProbeCapture(Capture):
    """Borrow the original probe while modeling only its fixture boundary."""

    probe: "SelectionOnlyProbe"

    def capture_image(self, path: Path) -> dict[str, object]:  # noqa: ARG002
        """Represent an unavailable external display before native allocation."""
        message = "No authenticated display exists at the selection boundary"
        raise OSError(message)


class SelectionOnlyProbe(EmulatorProbe):
    """Enter the actual media boundary without requesting native allocation."""

    def run(self) -> None:
        """Exercise real catalog/reproduction admission before any guest exists."""
        self.boundary = "media-selection"
        self.media.select()

    # Keep the inherited keyword contract; no destination exists at this boundary.

    def __init__(  # noqa: PLR0913 - Preserve the inherited explicit probe configuration contract.
        self,
        directory: Path,
        control: str = "none",
        *,
        roms_view: Path = ROMS,
        catalog_path: Path = CATALOG,
        reproduction: Path = Path("/home/retro") / NATIVE_REPLAY_RECORD,
        reproduce_required: bool = False,
        case: str = "nes-fceumm",
        image_selection: ImageSelection = LEGACY_SELECTION,
        mrboom_display: str = "wayland",
    ) -> None:
        """Assemble the original probe with its owned fixture capture boundary."""
        super().__init__(
            directory=directory,
            control=control,
            roms_view=roms_view,
            catalog_path=catalog_path,
            reproduction=reproduction,
            reproduce_required=reproduce_required,
            case=case,
            image_selection=image_selection,
            mrboom_display=mrboom_display,
        )
        self.capture = SelectionOnlyProbeCapture(self)


class RendererOnlyProbe(SelectionOnlyProbe):
    """Reach actual final renderer admission without a native emulator launch."""

    def run(self) -> None:
        """Exercise the consumer's source quota gate before renderer acceptance."""
        self.duckstation_logs.finalize_duckstation_renderer()


class MetadataOnlyProbe(SelectionOnlyProbe):
    """Exercise the installed metadata producer without allocating a game."""

    def run(self) -> None:
        """Reach backend classification through the real probe producer."""
        self.boundary = "backend-metadata"
        self.processes.record_backend_identity()
