"""Model external X11 and EGL handles with fixed native callback contracts."""

import ctypes
import os
from collections.abc import Callable
from typing import TYPE_CHECKING

from batocera_gow.runtime.emulators.duckstation.visual import VisualInfo

if TYPE_CHECKING:
    # ctypes exposes no public generic type for native callback pointers.
    from _ctypes import CFuncPtr as _CFuncPtr
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]


class TerminationFunction:
    """Allow signature assignment on a callable that can raise a Python error."""

    def __init__(self, operation: Callable[[int | None], int]) -> None:
        """Keep the external operation and its configured C signature together."""
        self.operation: Callable[[int | None], int] = operation
        self.argtypes: list[object] = []
        self.restype: object = None

    def __call__(self, display: int | None) -> int:
        """Invoke EGL termination without swallowing its exception."""
        return self.operation(display)


class DisplayLibraries(ctypes.CDLL):
    """Own synthetic native handles and expose fixed Xlib/EGL C entry points."""

    # Controlled C callbacks deliberately bypass CDLL's shared-library loading.
    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Allocate independent driver responses without loading a host library."""
        self.events: list[tuple[object, ...]] = []
        self.loads: list[str] = []
        self.versioned_only: bool = False
        self.authenticated: bool = True
        self.extensions: ctypes.Array[ctypes.c_char] = ctypes.create_string_buffer(
            b"EGL_EXT_platform_x11"
        )
        self.extensions_present: bool = True
        self.platform_available: bool = True
        self.platform_display: int = 0x202
        self.legacy_display: int = 0x203
        self.initialize_ok: bool = True
        self.terminate_error: bool = False
        self.config_values: list[int | None] = [0x301, None, 0x302]
        self.config_count: int = 3
        self.returned_count: int = 3
        self.query_ok: bool = True
        self.fetch_ok: bool = True
        self.unavailable_attribute: int | None = None
        self.bind_ok: bool = True
        self.context_ok: bool = True
        self.destroy_ok: bool = True
        self.visual_id: int = 0x125
        self.visual_count: int = 1
        self.visual_present: bool = True
        self.visual: VisualInfo = VisualInfo(visual_class=4, depth=24)
        self.connections: set[int] = set()
        self.displays: set[int] = set()
        self.contexts: set[int] = set()
        self.allocations: set[int] = set()
        self._configure_x11()
        self._configure_egl()

    def _configure_x11(self) -> None:
        integer = ctypes.c_int
        pointer = ctypes.c_void_p
        ints = ctypes.POINTER(integer)
        self.XOpenDisplay: _CFuncPtr = ctypes.CFUNCTYPE(pointer, ctypes.c_char_p)(
            self.open
        )
        self.XDefaultScreen: _CFuncPtr = ctypes.CFUNCTYPE(integer, pointer)(self.screen)
        self.XGetVisualInfo: _CFuncPtr = ctypes.CFUNCTYPE(
            pointer, pointer, ctypes.c_long, ctypes.POINTER(VisualInfo), ints
        )(self.visual_info)
        self.XFree: _CFuncPtr = ctypes.CFUNCTYPE(integer, pointer)(self.free)
        self.XCloseDisplay: _CFuncPtr = ctypes.CFUNCTYPE(integer, pointer)(self.close)

    def _configure_egl(self) -> None:
        integer = ctypes.c_int
        pointer = ctypes.c_void_p
        ints = ctypes.POINTER(integer)
        self.eglGetDisplay: _CFuncPtr = ctypes.CFUNCTYPE(pointer, pointer)(
            self.get_display
        )
        # Return stable owned storage, avoiding c_char_p callback allocations.
        self.eglQueryString: _CFuncPtr = ctypes.CFUNCTYPE(pointer, pointer, integer)(
            self.query
        )
        self.platform: _CFuncPtr = ctypes.CFUNCTYPE(
            pointer, ctypes.c_uint, pointer, ints
        )(self.get_platform_display)
        self.eglGetProcAddress: _CFuncPtr = ctypes.CFUNCTYPE(pointer, ctypes.c_char_p)(
            self.proc
        )
        self.eglInitialize: _CFuncPtr = ctypes.CFUNCTYPE(integer, pointer, ints, ints)(
            self.initialize
        )
        self.eglTerminate: TerminationFunction = TerminationFunction(self.terminate)
        self.eglChooseConfig: _CFuncPtr = ctypes.CFUNCTYPE(
            integer, pointer, ints, ctypes.POINTER(pointer), integer, ints
        )(self.choose)
        self.eglGetConfigAttrib: _CFuncPtr = ctypes.CFUNCTYPE(
            integer, pointer, pointer, integer, ints
        )(self.attribute)
        self.eglBindAPI: _CFuncPtr = ctypes.CFUNCTYPE(integer, ctypes.c_uint)(self.bind)
        self.eglCreateContext: _CFuncPtr = ctypes.CFUNCTYPE(
            pointer, pointer, pointer, pointer, ints
        )(self.create)
        self.eglDestroyContext: _CFuncPtr = ctypes.CFUNCTYPE(integer, pointer, pointer)(
            self.destroy
        )

    def load(self, name: str) -> ctypes.CDLL:
        """Resolve only the documented client sonames, optionally requiring .1."""
        self.loads.append(name)
        if name == "libEGL.so" and self.versioned_only:
            message = "unversioned EGL client absent"
            raise OSError(message)
        assert name in {"libX11.so.6", "libEGL.so", "libEGL.so.1"}
        return self

    def open(self, name: bytes | None) -> int | None:
        """Record authentication inputs and allocate only authenticated handles."""
        self.events.append(
            ("open", name, os.environ.get("DISPLAY"), os.environ.get("XAUTHORITY"))
        )
        if not self.authenticated:
            return None
        self.connections.add(0x101)
        return 0x101

    def close(self, connection: int) -> int:
        """Release the connection without altering any other client's state."""
        self.events.append(("close", connection))
        self.connections.discard(connection)
        return 0

    def screen(self, connection: int) -> int:
        """Use a nondefault screen to detect hard-coded screen-zero lookups."""
        self.events.append(("screen", connection))
        return 2

    def visual_info(
        self,
        connection: int,
        mask: int,
        template: "_Pointer[VisualInfo]",
        count: "_Pointer[ctypes.c_int]",
    ) -> int | None:
        """Supply an allocated match or null while reporting the server's count."""
        self.events.append(
            ("visual", connection, mask, template[0].visualid, template[0].screen)
        )
        count[0] = self.visual_count
        if not self.visual_present:
            return None
        address = ctypes.addressof(self.visual)
        self.allocations.add(address)
        return address

    def free(self, address: int) -> int:
        """Release only the allocated visual match returned to this transaction."""
        self.events.append(("free", address))
        self.allocations.discard(address)
        return 0

    def query(self, display: int | None, key: int) -> int | None:
        """Return process-wide EGL client extensions from owned byte storage."""
        self.events.append(("extensions", display, key))
        return ctypes.addressof(self.extensions) if self.extensions_present else None

    def proc(self, name: bytes) -> int | None:
        """Publish the real callable address for the platform-X11 extension."""
        self.events.append(("proc", name))
        if not self.platform_available:
            return None
        return ctypes.cast(self.platform, ctypes.c_void_p).value

    def get_platform_display(
        self,
        platform: int,
        connection: int,
        attributes: "_Pointer[ctypes.c_int]",
    ) -> int:
        """Acquire an X11 display only through the extension's fixed ABI."""
        self.events.append(("platform", platform, connection, bool(attributes)))
        return self.platform_display

    def get_display(self, connection: int) -> int:
        """Expose legacy display acquisition separately from the EXT path."""
        self.events.append(("legacy", connection))
        return self.legacy_display

    def initialize(
        self,
        display: int,
        major: "_Pointer[ctypes.c_int]",
        minor: "_Pointer[ctypes.c_int]",
    ) -> int:
        """Transfer display ownership only after successful initialization."""
        self.events.append(("initialize", display))
        major[0], minor[0] = 1, 5
        if self.initialize_ok:
            self.displays.add(display)
        return int(self.initialize_ok)

    def terminate(self, display: int | None) -> int:
        """End initialized display ownership, optionally reporting a teardown error."""
        self.events.append(("terminate", display))
        assert display is not None
        self.displays.discard(display)
        if self.terminate_error:
            message = "EGL termination transport failed"
            raise OSError(message)
        return 1

    # eglChooseConfig fixes five arguments after self; do not reshape its ABI.
    def choose(
        self,
        display: int,
        attributes: "_Pointer[ctypes.c_int]",
        values: "_Pointer[ctypes.c_void_p]",
        capacity: int,
        count: "_Pointer[ctypes.c_int]",
    ) -> int:
        """Return bounded config storage independently from the driver's count."""
        self.events.append(("choose", display, tuple(attributes[:15]), capacity))
        if not values:
            count[0] = self.config_count
            return int(self.query_ok)
        for index, value in enumerate(self.config_values[:capacity]):
            values[index] = value
        count[0] = self.returned_count
        return int(self.fetch_ok)

    def attribute(
        self,
        display: int,
        config: int,
        key: int,
        value: "_Pointer[ctypes.c_int]",
    ) -> int:
        """Report RGBA8 evidence and a config-specific native visual identity."""
        self.events.append(("attribute", display, config, key))
        value[0] = self.visual_id if key == 0x302E else 8
        return int(key != self.unavailable_attribute)

    def bind(self, api: int) -> int:
        """Record desktop versus embedded API selection independently."""
        self.events.append(("bind", api))
        return int(self.bind_ok)

    def create(
        self,
        display: int,
        config: int,
        shared: int | None,
        attributes: "_Pointer[ctypes.c_int]",
    ) -> int | None:
        """Allocate an unshared temporary context with explicit version attributes."""
        self.events.append(("create", display, config, shared, tuple(attributes[:6])))
        if not self.context_ok:
            return None
        self.contexts.add(0x401)
        return 0x401

    def destroy(self, display: int, context: int) -> int:
        """Release only successfully created discovery contexts."""
        self.events.append(("destroy", display, context))
        if self.destroy_ok:
            self.contexts.discard(context)
        return int(self.destroy_ok)
