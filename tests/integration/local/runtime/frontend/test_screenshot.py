"""Exercise display geometry and private screenshot publication."""

import ctypes
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from PIL import Image

from batocera_gow.runtime.display import x11, x11_protocol
from batocera_gow.runtime.input.admission import DiagnosticError

if TYPE_CHECKING:
    from collections.abc import Callable
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]


class PixelLibrary(ctypes.CDLL):
    """Own a small padded BGRX allocation supplied at the external XImage seam."""

    # CDLL initialization loads a library; this fixture owns only its pixel buffer.
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Use two known colors and poisoned stride padding, not derived pixels."""
        self.pixels: ctypes.Array[ctypes.c_char] = ctypes.create_string_buffer(
            b"\x00\x00\xff\x00\x00\xff\x00\x00PAD!"
        )
        self.image: x11_protocol.XImage = x11_protocol.XImage()
        self.image.data = ctypes.addressof(self.pixels)
        self.image.bits_per_pixel = 32
        self.image.byte_order = 0
        self.image.bytes_per_line = 12
        self.image.red_mask = 0xFF0000
        self.image.green_mask = 0xFF00
        self.image.blue_mask = 0xFF
        self.dimensions: tuple[int, int] = (2, 1)
        self.destroyed: int = 0
        self.closed: int = 0
        self.XDisplayWidth: Callable[[int, int], int] = self.width
        self.XDisplayHeight: Callable[[int, int], int] = self.height
        self.XGetImage: Callable[
            [int, int, int, int, int, int, int, int], _Pointer[x11_protocol.XImage]
        ] = self.get_image
        self.XDestroyImage: Callable[[_Pointer[x11_protocol.XImage]], int] = (
            self.destroy_image
        )
        self.XCloseDisplay: Callable[[int], int] = self.close_display

    def width(self, display: int, screen: int) -> int:
        """Return the externally reported display width."""
        del display, screen
        return self.dimensions[0]

    def height(self, display: int, screen: int) -> int:
        """Return the externally reported display height."""
        del display, screen
        return self.dimensions[1]

    # XGetImage's C ABI fixes all eight arguments; retain their explicit types.
    def get_image(  # noqa: PLR0913, PLR0917
        self,
        display: int,
        root: int,
        x: int,
        y: int,
        width: int,
        height: int,
        mask: int,
        image_format: int,
    ) -> "_Pointer[x11_protocol.XImage]":
        """Borrow the allocated image until the caller destroys it."""
        del display, root, x, y, width, height, mask, image_format
        return ctypes.pointer(self.image)

    def destroy_image(self, image: "_Pointer[x11_protocol.XImage]") -> int:
        """Record release even on format or publication failure."""
        del image
        self.destroyed += 1
        return 0

    def close_display(self, display: int) -> int:
        """Record the separate connection lifetime."""
        del display
        self.closed += 1
        return 0


class PixelDesktop(x11.Desktop):
    """Use real screenshot/publication rules on a typed external pixel buffer."""

    # Desktop initialization connects to X11; this fixture borrows local pixels.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, library: PixelLibrary
    ) -> None:
        """Borrow fixture pixels while owning the synthetic connection handle."""
        self.x: ctypes.CDLL = library
        self.display: int | None = 123
        self.screen: int = 0
        self.root: int = 456


@pytest.mark.parametrize(
    "dimensions",
    [(1920, 1080), (1280, 720), (0, 720), (1280, -1), (100000, 720)],
)
def test_authenticated_display_dimensions_refuse_invalid_server_geometry(
    dimensions: tuple[int, int],
) -> None:
    """Producer metadata cannot replace independently read bounded X11 geometry."""
    library = PixelLibrary()
    library.dimensions = dimensions
    desktop = PixelDesktop(library)
    try:
        if dimensions in ((1920, 1080), (1280, 720)):
            assert desktop.dimensions() == dimensions
        else:
            with pytest.raises(DiagnosticError, match="display dimensions"):
                desktop.dimensions()
        assert library.destroyed == 0
    finally:
        desktop.close()


def test_screenshot_decodes_stride_and_publishes_private_exclusive_png(
    tmp_path: Path,
) -> None:
    """Capture actual PNG bytes and exclude poisoned padding from image content."""
    library = PixelLibrary()
    desktop = PixelDesktop(library)
    path = tmp_path / "capture.png"
    try:
        metadata = desktop.screenshot(path)
        with Image.open(path) as image:
            assert image.size == (2, 1)
            assert image.getpixel((0, 0)) == (255, 0, 0)
            assert image.getpixel((1, 0)) == (0, 255, 0)
        assert metadata["path"] == "capture.png"
        assert path.stat().st_mode & 0o777 == 0o600
        original = path.read_bytes()
        with pytest.raises(FileExistsError):
            desktop.screenshot(path)
        assert path.read_bytes() == original
        assert not path.with_name("capture.png.partial").exists()
        assert library.destroyed == 2
        assert library.closed == 0
    finally:
        desktop.close()
    desktop.close()
    assert library.closed == 1


@pytest.mark.parametrize(
    "fault", ["dimensions", "depth", "byte-order", "mask", "stride", "data"]
)
def test_screenshot_rejects_untrusted_pixel_layout_and_releases_image(
    tmp_path: Path, fault: str
) -> None:
    """Unsafe pixel memory cannot become apparently valid capture evidence."""
    library = PixelLibrary()
    if fault == "dimensions":
        library.dimensions = (8193, 1)
    elif fault == "depth":
        library.image.bits_per_pixel = 24
    elif fault == "byte-order":
        library.image.byte_order = 1
    elif fault == "mask":
        library.image.red_mask = 0xFF
    elif fault == "stride":
        library.image.bytes_per_line = 7
    else:
        library.image.data = None
    desktop = PixelDesktop(library)
    try:
        with pytest.raises(DiagnosticError):
            desktop.screenshot(tmp_path / "rejected.png")
        assert list(tmp_path.iterdir()) == []
        assert library.destroyed == (0 if fault == "dimensions" else 1)
        assert library.closed == 0
    finally:
        desktop.close()
