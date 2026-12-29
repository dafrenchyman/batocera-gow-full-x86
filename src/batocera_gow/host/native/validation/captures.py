"""Effect-free captures evidence validation shared by live and retained readers."""

import struct
import zlib

from batocera_gow.common.records import NativeError, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings

UINT32_MAX = (1 << 32) - 1

PNG_SIGNATURE_SIZE = 8

PNG_HEADER_SIZE = 13

MAX_CAPTURE_DIMENSION = 8192


def _png_dimensions(chunk: bytes) -> tuple[int, int]:
    """Validate the exact supported RGB PNG header and bounded dimensions."""
    width, height, depth, colour, compression, filtering, interlace = struct.unpack(
        ">IIBBBBB", chunk
    )
    if (
        not 0 < width <= MAX_CAPTURE_DIMENSION
        or not 0 < height <= MAX_CAPTURE_DIMENSION
        or (depth, colour, compression, filtering, interlace) != (8, 2, 0, 0, 0)
    ):
        msg = "Unsupported capture PNG encoding"
        raise NativeError(msg)
    return width, height


def _png_pixels(compressed: bytearray, width: int, height: int) -> None:
    """Require one complete RGB pixel stream within its declared dimensions."""
    try:
        decoder = zlib.decompressobj()
        pixels = decoder.decompress(compressed, height * (width * 3 + 1) + 1)
    except zlib.error as error:
        msg = "Capture PNG has invalid compressed data"
        raise NativeError(msg) from error
    if len(pixels) != height * (width * 3 + 1) or not decoder.eof:
        msg = "Capture PNG has invalid pixel data"
        raise NativeError(msg)


def png_identity(data: bytes) -> tuple[int, int]:
    """Validate actual PNG structure/CRCs rather than accepting a named file."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        msg = "Capture is not PNG"
        raise NativeError(msg)
    offset, width, height, compressed, ended = 8, 0, 0, bytearray(), False
    while offset + 12 <= len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        kind = data[offset + 4 : offset + 8]
        chunk = data[offset + 8 : offset + 8 + length]
        if (
            offset + length + 12 > len(data)
            or zlib.crc32(kind + chunk) & UINT32_MAX
            != struct.unpack(">I", data[offset + 8 + length : offset + 12 + length])[0]
        ):
            msg = "Malformed capture PNG chunk"
            raise NativeError(msg)
        if kind == b"IHDR":
            if offset != PNG_SIGNATURE_SIZE or length != PNG_HEADER_SIZE:
                msg = "Malformed capture PNG header"
                raise NativeError(msg)
            width, height = _png_dimensions(chunk)
        elif kind == b"IDAT":
            compressed.extend(chunk)
        elif kind == b"IEND":
            ended = length == 0 and offset + 12 == len(data)
            break
        offset += length + 12
    if not width or not height or not ended or not compressed:
        msg = "Incomplete capture PNG"
        raise NativeError(msg)
    _png_pixels(compressed=compressed, width=width, height=height)
    return width, height


def validate_captures(
    case: NativeCase, expected: list[dict[str, object]], *, settings: ValidationSettings
) -> None:
    """Require retained authenticated captures at their declared paths."""
    if not expected:
        msg = "Required captures missing"
        raise NativeError(msg)
    for capture in expected:
        path = text(capture.get("path"))
        key = case.name + "-" + path
        mechanism = (
            "stock grim/wlr-screencopy"
            if settings.image_selection.display_backend == "stock-labwc"
            else "authenticated-libX11-XGetImage-stock-Pillow"
        )
        if capture.get("mechanism") != mechanism or key not in case.captures:
            msg = "Authenticated probe capture missing"
            raise NativeError(msg)


def validate_capture_geometry(data: bytes, *, settings: ValidationSettings) -> None:
    """Keep native capture dimensions tied to the immutable producer mode."""
    dimensions = png_identity(data)
    if settings.image_selection.display_backend == "stock-labwc" and dimensions != (
        settings.requested_mode.width,
        settings.requested_mode.height,
    ):
        msg = "Native capture differs from the requested producer geometry"
        raise NativeError(msg)
