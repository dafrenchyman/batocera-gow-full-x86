"""Native-width Xlib image, window and error callback declarations."""

import ctypes
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from collections.abc import Sequence

    # ctypes exposes no public generic pointer annotation for its ABI pointers.
    from ctypes import _CDataType  # pyright: ignore[reportPrivateUsage]


class XWindowAttributes(ctypes.Structure):
    """Native-width XGetWindowAttributes result, including its viewability state."""

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = [
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("border_width", ctypes.c_int),
        ("depth", ctypes.c_int),
        ("visual", ctypes.c_void_p),
        ("root", ctypes.c_ulong),
        ("window_class", ctypes.c_int),
        ("bit_gravity", ctypes.c_int),
        ("win_gravity", ctypes.c_int),
        ("backing_store", ctypes.c_int),
        ("backing_planes", ctypes.c_ulong),
        ("backing_pixel", ctypes.c_ulong),
        ("save_under", ctypes.c_int),
        ("colormap", ctypes.c_ulong),
        ("map_installed", ctypes.c_int),
        ("map_state", ctypes.c_int),
        ("all_event_masks", ctypes.c_long),
        ("your_event_mask", ctypes.c_long),
        ("do_not_propagate_mask", ctypes.c_long),
        ("override_redirect", ctypes.c_int),
        ("screen", ctypes.c_void_p),
    ]


class XImage(ctypes.Structure):
    """The stable libX11 image prefix needed for explicit pixel validation."""

    # ctypes' metaclass creates and initializes these native field descriptors.
    width: int  # pyright: ignore[reportUninitializedInstanceVariable]
    height: int  # pyright: ignore[reportUninitializedInstanceVariable]
    xoffset: int  # pyright: ignore[reportUninitializedInstanceVariable]
    image_format: int  # pyright: ignore[reportUninitializedInstanceVariable]
    data: int | None  # pyright: ignore[reportUninitializedInstanceVariable]
    byte_order: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bitmap_unit: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bitmap_bit_order: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bitmap_pad: int  # pyright: ignore[reportUninitializedInstanceVariable]
    depth: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bytes_per_line: int  # pyright: ignore[reportUninitializedInstanceVariable]
    bits_per_pixel: int  # pyright: ignore[reportUninitializedInstanceVariable]
    red_mask: int  # pyright: ignore[reportUninitializedInstanceVariable]
    green_mask: int  # pyright: ignore[reportUninitializedInstanceVariable]
    blue_mask: int  # pyright: ignore[reportUninitializedInstanceVariable]

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = (
        ("width", ctypes.c_int),
        ("height", ctypes.c_int),
        ("xoffset", ctypes.c_int),
        ("image_format", ctypes.c_int),
        ("data", ctypes.c_void_p),
        ("byte_order", ctypes.c_int),
        ("bitmap_unit", ctypes.c_int),
        ("bitmap_bit_order", ctypes.c_int),
        ("bitmap_pad", ctypes.c_int),
        ("depth", ctypes.c_int),
        ("bytes_per_line", ctypes.c_int),
        ("bits_per_pixel", ctypes.c_int),
        ("red_mask", ctypes.c_ulong),
        ("green_mask", ctypes.c_ulong),
        ("blue_mask", ctypes.c_ulong),
    )


class XErrorEvent(ctypes.Structure):
    """Public Xlib error-event ABI, including native-width resource and serial."""

    # ctypes' metaclass creates and initializes these native field descriptors.
    event_type: int  # pyright: ignore[reportUninitializedInstanceVariable]
    display: int | None  # pyright: ignore[reportUninitializedInstanceVariable]
    resourceid: int  # pyright: ignore[reportUninitializedInstanceVariable]
    serial: int  # pyright: ignore[reportUninitializedInstanceVariable]
    error_code: int  # pyright: ignore[reportUninitializedInstanceVariable]
    request_code: int  # pyright: ignore[reportUninitializedInstanceVariable]
    minor_code: int  # pyright: ignore[reportUninitializedInstanceVariable]

    _fields_: ClassVar[
        "Sequence[tuple[str, type[_CDataType]] | tuple[str, type[_CDataType], int]]"
    ] = (
        ("event_type", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("resourceid", ctypes.c_ulong),
        ("serial", ctypes.c_ulong),
        ("error_code", ctypes.c_ubyte),
        ("request_code", ctypes.c_ubyte),
        ("minor_code", ctypes.c_ubyte),
    )


X_ERROR_HANDLER = ctypes.CFUNCTYPE(
    ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(XErrorEvent)
)
