"""Exercise installed dispatch and SDL/process evidence without native acceptance."""

import base64
import copy
import ctypes
import json
import os
import signal
import socket
import stat
import struct
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from types import FrameType, ModuleType, SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from batocera_gow.host.native_integration import sanitize
from batocera_gow.host.native_matrix import native_transport_complete
from batocera_gow.host.native_preparation import validate_retained_transport
from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.native_transport import validate_native_transport
from batocera_gow.runtime import (
    native_gamepad,
    native_transport_diagnostic,
    resources,
    stock_shortcut_service,
)
from batocera_gow.runtime import native_transport_consumer as consumer
from batocera_gow.runtime.diagnostics import native_transport_probe as native
from batocera_gow.runtime.diagnostics import transport_probe as transport
from batocera_gow.runtime.diagnostics import transport_probe_entrypoint
from batocera_gow.runtime.input_transport import process_stat
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.native_diagnostics import DiagnosticError
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import ImageSelection, profile_selection

from .native_executable_fixtures.transport_platform import Display, Platform
from .test_native_integration import (
    fixture_record,
    fixture_rows,
    legacy_receiver_row,
    legacy_transport_receipts,
    transport_consumers_fixture,
    transport_pin,
    transport_root_fixture,
)

if TYPE_CHECKING:
    from _ctypes import CFuncPtr

    # Native callback pointers have no public generic ctypes annotation.
    from ctypes import _Pointer  # pyright: ignore[reportPrivateUsage]

FIXTURE = (
    Path(__file__).with_name("native_executable_fixtures") / "transport_consumer.py"
)


class SDLLibrary(ctypes.CDLL):
    """Feed typed external SDL events and independently controlled kernel-held bits."""

    def __init__(self, backend: str = "wayland") -> None:  # pyright: ignore[reportMissingSuperCall]
        """Load no graphics library and create no window or input device."""
        self.events: deque[consumer.Event] = deque()
        self.bits = (ctypes.c_uint8 * 128)()
        self.focused = True
        self.backend = backend
        self.window_dimensions = [320, 240]
        self.drawable_dimensions = [320, 240]
        self.geometry_queries = 0
        self.swaps = 0
        self.reads: list[tuple[int, ...]] = []
        self.timeline: list[str] = []
        self.last_color: tuple[float, ...] = ()
        self.gl_error = 0
        self.pixel = [26, 179, 51, 255] if backend == "wayland" else [179, 26, 153, 255]
        self.driver = ctypes.create_string_buffer(backend.encode("ascii"))
        self.gl_strings = {
            0x1F00: ctypes.create_string_buffer(b"Fixture GPU vendor"),
            0x1F01: ctypes.create_string_buffer(b"Fixture hardware renderer"),
            0x1F02: ctypes.create_string_buffer(b"OpenGL ES 2 fixture"),
        }
        self.SDL_Init = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_uint32)(
            lambda _flags: 0
        )
        self.SDL_Quit = ctypes.CFUNCTYPE(None)(lambda: self.timeline.append("quit"))
        self.SDL_GetCurrentVideoDriver = ctypes.CFUNCTYPE(ctypes.c_void_p)(
            lambda: ctypes.addressof(self.driver)
        )
        self.SDL_GL_SetAttribute = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_int, ctypes.c_int
        )(lambda _key, _value: 0)
        self.SDL_CreateWindow = ctypes.CFUNCTYPE(
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint32,
        )(lambda *_arguments: 1)
        self.SDL_DestroyWindow = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(
            lambda _window: self.timeline.append("destroy")
        )
        self.SDL_GetWindowID = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(
            lambda _window: 37
        )
        size_function = ctypes.CFUNCTYPE(
            None,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        )
        self.SDL_GetWindowSize = size_function(self.window_size)
        self.SDL_GL_GetDrawableSize = size_function(self.drawable_size)
        self.SDL_GL_CreateContext = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(
            lambda _window: 2
        )
        self.SDL_GL_DeleteContext = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(
            lambda _context: self.timeline.append("delete-context")
        )
        self.SDL_GL_SwapWindow = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(self.swap)
        self.gl_functions = {
            b"glGetString": ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_uint)(
                lambda code: ctypes.addressof(self.gl_strings[code])
            ),
            b"glClearColor": ctypes.CFUNCTYPE(None, *([ctypes.c_float] * 4))(
                self.clear_color
            ),
            b"glClear": ctypes.CFUNCTYPE(None, ctypes.c_uint)(
                lambda _mask: self.timeline.append("clear")
            ),
            b"glFinish": ctypes.CFUNCTYPE(None)(lambda: self.timeline.append("finish")),
            b"glReadPixels": ctypes.CFUNCTYPE(
                None,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.POINTER(ctypes.c_uint8),
            )(self.read_pixels),
            b"glGetError": ctypes.CFUNCTYPE(ctypes.c_uint)(lambda: self.gl_error),
        }
        self.SDL_GL_GetProcAddress = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_char_p)(
            lambda name: ctypes.cast(self.gl_functions[name], ctypes.c_void_p).value,
        )
        self.SDL_PollEvent: CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.POINTER(consumer.Event)
        )(self.poll)
        self.SDL_GetWindowFlags: CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_uint32, ctypes.c_void_p
        )(self.flags)
        self.SDL_GetKeyboardState: CFuncPtr = ctypes.CFUNCTYPE(
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)
        )(self.keyboard)
        self.SDL_GetKeyboardState.restype = ctypes.POINTER(ctypes.c_uint8)

    def poll(self, destination: "_Pointer[consumer.Event]") -> int:
        """Copy a real SDL ABI packet rather than a production-shaped event dict."""
        if not self.events:
            return 0
        row = self.events.popleft()
        ctypes.memmove(destination, ctypes.byref(row), ctypes.sizeof(row))
        return 1

    def flags(self, _window: int) -> int:
        """Return the external window's actual focus flag independently of events."""
        return 0x200 if self.focused else 0

    def keyboard(self, count: "_Pointer[ctypes.c_int]") -> int:
        """Expose a real C keyboard-state pointer which does not count event pairs."""
        count[0] = 128
        return ctypes.addressof(self.bits)

    def window_size(
        self,
        _window: int,
        width: "_Pointer[ctypes.c_int]",
        height: "_Pointer[ctypes.c_int]",
    ) -> None:
        """Sample controlled external window dimensions through real C pointers."""
        self.geometry_queries += 1
        width[0], height[0] = self.window_dimensions

    def drawable_size(
        self,
        _window: int,
        width: "_Pointer[ctypes.c_int]",
        height: "_Pointer[ctypes.c_int]",
    ) -> None:
        """Keep drawable geometry independently mutable from the window size."""
        self.geometry_queries += 1
        width[0], height[0] = self.drawable_dimensions

    def clear_color(self, *channels: float) -> None:
        """Retain the real float ABI arguments independently of readback bytes."""
        self.last_color = channels
        self.timeline.append("clear-color")

    def swap(self, _window: int) -> None:
        """Observe the actual external swap call before ready/frame publication."""
        self.swaps += 1
        self.timeline.append("swap")

    def read_pixels(  # noqa: PLR0913, PLR0917 - exact GLES callback ABI
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        format_: int,
        type_: int,
        destination: "_Pointer[ctypes.c_uint8]",
    ) -> None:
        """Write actual byte-buffer ABI data with independently controlled faults."""
        self.reads.append((x, y, width, height, format_, type_))
        self.timeline.append("read")
        for index, value in enumerate(self.pixel):
            destination[index] = value


def sdl_key(action: int, *, window: int = 37, repeat: int = 0) -> consumer.Event:
    """Use SDL2's published numeric SPACE scancode/symbol, not production constants."""
    event = consumer.Event()
    event.type = action
    event.key.window = window
    event.key.keysym.scancode = 44
    event.key.keysym.sym = 32
    event.key.repeat = repeat
    event.key.timestamp = 1234
    return event


@pytest.fixture(params=["wayland", "x11"])
def graphics_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> Iterator[tuple[SDLLibrary, consumer.Consumer]]:
    """Keep real SDL/GLES C ABI, immutable bytes and fd enumeration at fake kernels."""
    mode = tmp_path / "producer.json"
    mode.write_text('{"width":320,"height":240,"refresh":60}', encoding="ascii")
    mode.chmod(0o644)
    mode_identity = mode.stat()
    render = tmp_path / "configured-render"
    render.write_bytes(b"external GPU fd fixture")
    descriptor = os.open(render, os.O_RDONLY)
    opened = Path("/proc/self/fd") / str(descriptor)
    original_stat, original_fstat = Path.stat, os.fstat

    def root_mode(fd: int) -> os.stat_result:
        info = original_fstat(fd)
        if (info.st_dev, info.st_ino) == (mode_identity.st_dev, mode_identity.st_ino):
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    def gpu_stat(
        path: Path, *, follow_symlinks: bool = True
    ) -> os.stat_result | SimpleNamespace:
        if path in (render, opened):
            return SimpleNamespace(
                st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(226, 144)
            )
        return original_stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(mode))
    monkeypatch.setenv("WLR_RENDER_DRM_DEVICE", str(render))
    monkeypatch.setattr(os, "fstat", root_mode)
    monkeypatch.setattr(Path, "stat", gpu_stat)
    library = SDLLibrary(str(request.param))
    observed = consumer.Consumer(backend=str(request.param), library=library)
    try:
        yield library, observed
    finally:
        os.close(descriptor)


def test_unopened_consumer_cannot_publish_ready_or_submit_a_frame(
    graphics_runtime: tuple[SDLLibrary, consumer.Consumer],
) -> None:
    """Reject drawing before context resolution without touching the SDL driver."""
    library, observed = graphics_runtime
    with pytest.raises(DiagnosticError, match="SDL GLES context functions missing"):
        observed.draw_frame()
    assert library.timeline == []
    assert observed.state["status"] == "starting"
    assert observed.state["frames_submitted"] == 0


def test_original_one_readback_precedes_ready_and_swap_without_snapshot_draws(
    graphics_runtime: tuple[SDLLibrary, consumer.Consumer],
) -> None:
    """RGB tolerance is three inclusive; the actual alpha byte need not equal255."""
    library, observed = graphics_runtime
    color = [26, 179, 51, 255] if library.backend == "wayland" else [179, 26, 153, 255]
    library.pixel = [color[0] + 3, color[1] - 3, color[2] + 3, 17]
    observed.open()
    assert observed.state["status"] == "starting"
    assert observed.state["frames_submitted"] == 0
    observed.observe()
    assert library.swaps == 0
    assert library.reads == []
    observed.draw_frame()
    assert observed.state.get("status") == "ready"
    assert observed.state["color_rgba"] == color
    assert library.last_color == pytest.approx([channel / 255 for channel in color])
    assert observed.state["readback_rgba"] == library.pixel
    assert observed.state["readback_gl_error"] == 0
    assert observed.state["frames_submitted"] == library.swaps == 1
    assert library.reads == [(160, 120, 1, 1, 0x1908, 0x1401)]
    assert (
        library.timeline.index("finish")
        < library.timeline.index("read")
        < library.timeline.index("swap")
    )
    initial = list(library.pixel)
    library.pixel = [0, 0, 0, 0]
    library.gl_error = 1282
    observed.observe()
    observed.observe()
    assert library.geometry_queries == 6
    assert library.swaps == 1
    assert len(library.reads) == 1
    observed.draw_frame()
    assert observed.state["frames_submitted"] == library.swaps == 2
    assert len(library.reads) == 1
    assert observed.state["readback_rgba"] == initial
    assert observed.state["readback_gl_error"] == 0


@pytest.mark.parametrize("field", ["window_dimensions", "drawable_dimensions"])
def test_geometry_is_resampled_after_the_initial_valid_frame(
    graphics_runtime: tuple[SDLLibrary, consumer.Consumer],
    field: str,
) -> None:
    """Cached startup geometry cannot qualify a later resized actual window."""
    library, observed = graphics_runtime
    observed.open()
    observed.observe()
    observed.draw_frame()
    getattr(library, field)[0] = 321
    with pytest.raises(DiagnosticError, match="immutable producer geometry"):
        observed.observe()
    assert observed.state[field] == [321, 240]
    assert library.geometry_queries > 2
    assert library.swaps == 1


@pytest.mark.parametrize("fault", ["gl-error", "bad-readback", "software"])
def test_failed_frame_or_software_preserves_raw_evidence_before_ready(
    graphics_runtime: tuple[SDLLibrary, consumer.Consumer],
    fault: str,
) -> None:
    """Refused real ABI observations never publish a manufactured ready/frame."""
    library, observed = graphics_runtime
    if fault == "gl-error":
        library.gl_error = 1282
    elif fault == "bad-readback":
        library.pixel[0] += 4
    else:
        library.gl_strings[0x1F01] = ctypes.create_string_buffer(b"SwiftShader")
    parent, channel = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, channel:
        assert observed.run(channel) == 1
        receipt = stock_shortcut_service.packet(parent)
    assert receipt["status"] == "failed"
    assert receipt["frames_submitted"] == library.swaps == 0
    if fault == "software":
        assert transport.object_record(receipt["gl"])["renderer"] == "SwiftShader"
        assert library.reads == []
    else:
        assert receipt["readback_gl_error"] == library.gl_error
        assert receipt["readback_rgba"] == library.pixel
        assert len(library.reads) == 1


def test_first_snapshot_requires_an_actual_frame_and_no_extra_draw(
    graphics_runtime: tuple[SDLLibrary, consumer.Consumer],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run the real consumer loop over its socket; ready follows exactly one swap."""
    library, observed = graphics_runtime
    send = stock_shortcut_service.send_packet

    def publish(channel: socket.socket, value: Mapping[str, object]) -> None:
        assert value["status"] == "ready"
        assert value["frames_submitted"] == library.swaps == 1
        send(channel, value)
        observed.stop(15, None)

    monkeypatch.setattr(consumer, "send_packet", publish)
    parent, channel = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, channel:
        stock_shortcut_service.send_packet(parent, {"command": "snapshot"})
        assert observed.run(channel) == 0
        receipt = stock_shortcut_service.packet(parent)
    assert receipt["frames_submitted"] == 1
    assert library.geometry_queries == 4
    assert library.swaps == 1
    assert len(library.reads) == 1


def test_static_consumer_remains_responsive_when_another_swap_would_occlude(
    graphics_runtime: tuple[SDLLibrary, consumer.Consumer],
) -> None:
    """A covered static window must still sample focus and stop without rendering."""
    library, observed = graphics_runtime
    release = threading.Event()

    def swap(window: int) -> None:
        library.swap(window)
        if library.swaps > 1:
            release.wait(timeout=2)

    library.SDL_GL_SwapWindow = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(swap)
    parent, channel = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    parent.settimeout(0.5)
    with parent, channel, ThreadPoolExecutor(max_workers=1) as executor:
        stock_shortcut_service.send_packet(parent, {"command": "snapshot"})
        running = executor.submit(observed.run, channel)
        try:
            first = stock_shortcut_service.packet(parent)
            assert first["status"] == "ready"
            assert first["frames_submitted"] == 1
            library.focused = False
            stock_shortcut_service.send_packet(parent, {"command": "snapshot"})
            second = stock_shortcut_service.packet(parent)
            assert second["focused"] is False
            assert second["frames_submitted"] == library.swaps == 1
        finally:
            observed.stop(15, None)
            release.set()
        assert running.result(timeout=1) == 0
    assert "quit" in library.timeline


def test_consumer_finite_lifetime_uses_original_seventy_second_boundary(
    graphics_runtime: tuple[SDLLibrary, consumer.Consumer],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Model the clock only: frame just before70, refusal at70, not parsermax90."""
    library, observed = graphics_runtime
    ticks = iter([0.0, 69.999999, 70.0])
    monkeypatch.setattr(
        consumer,
        "time",
        SimpleNamespace(
            monotonic=lambda: next(ticks),
            monotonic_ns=time.monotonic_ns,
        ),
    )
    parent, channel = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, channel:
        assert observed.run(channel) == 1
        receipt = stock_shortcut_service.packet(parent)
    assert receipt["status"] == "failed"
    assert "deadline expired" in str(receipt["error"])
    assert receipt["frames_submitted"] == library.swaps == 1
    assert len(library.reads) == 1


def test_sdl_observation_retains_repeat_focus_and_independent_held_state() -> None:
    """A complete event pair cannot manufacture a neutral SDL keyboard state."""
    library = SDLLibrary()
    observed = consumer.Consumer(backend="wayland", library=library)
    observed.window = 1
    observed.mode = ProducerMode(width=320, height=240, refresh=60)
    observed.state["window_id"] = 37
    library.events.extend([sdl_key(0x300), sdl_key(0x301, repeat=1)])
    library.bits[44] = 1
    state = observed.observe()
    events = transport.object_rows(state["events"])
    assert [(row["action"], row["repeat"]) for row in events] == [
        ("press", False),
        ("release", True),
    ]
    assert state["space_held"] is True
    assert state["focused"] is True
    library.focused = False
    library.bits[44] = 0
    state = observed.observe()
    assert state["focused"] is False
    assert state["space_held"] is False
    assert len(transport.object_rows(state["events"])) == 2


@pytest.mark.parametrize("fault", ["window", "key"])
def test_sdl_observation_refuses_foreign_window_and_other_key_identity(
    fault: str,
) -> None:
    """Unselected input cannot be silently reduced into plausible SPACE proof."""
    library = SDLLibrary()
    observed = consumer.Consumer(backend="wayland", library=library)
    observed.window = 1
    observed.mode = ProducerMode(width=320, height=240, refresh=60)
    observed.state["window_id"] = 37
    event = sdl_key(0x300, window=99 if fault == "window" else 37)
    if fault == "key":
        event.key.keysym.scancode = 66
    library.events.append(event)
    with pytest.raises(DiagnosticError):
        observed.observe()
    assert observed.events == []


@pytest.fixture
def external_consumer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[native.ConsumerProcess, Path]]:
    """Exercise installed module discovery; replace only the external SDL actor."""
    marker = tmp_path / "phase"
    monkeypatch.setenv("TRANSPORT_FIXTURE_PHASE", str(marker))
    original_read = Path.read_text

    def confined_status(
        path: Path, encoding: str = "utf-8", errors: str | None = None
    ) -> str:
        text = original_read(path, encoding=encoding, errors=errors)
        if str(path).startswith("/proc/") and path.name == "status":
            return "\n".join(
                line.split(":", 1)[0]
                + (": 1" if line.startswith("NoNewPrivs:") else ": 0000000000000000")
                if line.startswith(
                    (
                        "CapInh:",
                        "CapPrm:",
                        "CapEff:",
                        "CapBnd:",
                        "CapAmb:",
                        "NoNewPrivs:",
                    )
                )
                else line
                for line in text.splitlines()
            )
        return text

    monkeypatch.setattr(Path, "read_text", confined_status)
    monkeypatch.delenv("GOW_NATIVE_LEASE", raising=False)
    installed = tmp_path / "installed"
    package = installed / "batocera_gow"
    runtime = package / "runtime"
    runtime.mkdir(parents=True)
    (package / "__init__.py").write_text(
        f"__path__.append({str(Path(native.__file__).parents[2])!r})\n",
        encoding="utf-8",
    )
    (runtime / "__init__.py").write_text(
        f"__path__.append({str(Path(native.__file__).parents[1])!r})\n",
        encoding="utf-8",
    )
    (runtime / "native_transport_consumer.py").symlink_to(FIXTURE.resolve())
    unrelated = tmp_path / "application-home"
    unrelated.mkdir()
    monkeypatch.chdir(unrelated)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.setattr(resources, "RUNTIME_ROOT", installed)
    process = native.ConsumerProcess(
        backend="wayland",
        mode=ProducerMode(width=320, height=240, refresh=60),
        selection=profile_selection("batocera-v44-v3"),
    )
    try:
        yield process, marker
    finally:
        process.close()


def observe_credential_operands(
    monkeypatch: pytest.MonkeyPatch, operands: Mapping[str, str]
) -> None:
    """Replace only kernel privilege operands; retain real identity and lifetimes."""
    original_read = Path.read_text

    def observed_status(
        path: Path, encoding: str = "utf-8", errors: str | None = None
    ) -> str:
        text = original_read(path, encoding=encoding, errors=errors)
        if str(path).startswith("/proc/") and path.name == "status":
            return "\n".join(
                f"{key}: {operands[key]}" if key in operands else line
                for line in text.splitlines()
                for key in [line.split(":", 1)[0]]
            )
        return text

    monkeypatch.setattr(Path, "read_text", observed_status)


@pytest.mark.parametrize(
    ("profile", "role"),
    [
        ("batocera-v43.1-generic", "foreground"),
        ("batocera-v43.1-generic", "cover"),
        ("batocera-v44-v3", "x11"),
    ],
)
@pytest.mark.parametrize(
    "fault",
    ["none", "bounding-zero", "CapInh", "CapPrm", "CapEff", "CapAmb", "NoNewPrivs"],
)
def test_x11_consumer_privileges_follow_image_selection_not_window_backend(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    profile: str,
    role: str,
    fault: str,
) -> None:
    """Both43 roles admit only a ceiling;44 X11 still requires all capability sets0."""
    initial, _marker = external_consumer
    initial.close()
    operands = {"CapBnd": "00000000a80425fb"}
    if fault == "bounding-zero":
        operands["CapBnd"] = "0000000000000000"
    elif fault != "none":
        operands[fault] = "0" if fault == "NoNewPrivs" else "0000000000000001"
    observe_credential_operands(monkeypatch, operands)
    driver = native.ConsumerDiagnostic(
        owner=transport.Probe(),
        mode=initial.mode,
        backend="x11" if profile == "batocera-v43.1-generic" else "wayland",
        selection=profile_selection(profile),
    )
    child = driver.new_consumer(role)
    try:
        if fault == "bounding-zero" or (
            fault == "none" and profile == "batocera-v43.1-generic"
        ):
            state = child.snapshot()
            process = transport.object_record(state["process"])
            capabilities = transport.object_record(process["capabilities"])
            assert capabilities["CapBnd"] == operands["CapBnd"]
            assert capabilities["CapInh"] == "0000000000000000"
            assert capabilities["CapPrm"] == "0000000000000000"
            assert capabilities["CapEff"] == "0000000000000000"
            assert capabilities["CapAmb"] == "0000000000000000"
            assert capabilities["NoNewPrivs"] == "1"
            assert process["ancestor"] == os.getpid()
            assert child.pin is not None
            assert process["start"] == child.pin.start
        else:
            with pytest.raises(DiagnosticError, match="ancestry not observed"):
                child.snapshot()
    finally:
        child.close()


@pytest.mark.parametrize("fault", ["none", "repeat", "unfocused", "stuck"])
def test_native_phase_uses_real_child_transcript_and_reaps_normally(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """An app pass needs exact consumer events, not the root phase's passed bit."""
    process, marker = external_consumer
    # The child reads this file as external input; changing the parent environment
    # after spawn would not change the child's independent observations.
    probe = native.NativeProbe()
    probe.mode = process.mode
    probe.consumer_diagnostic.mode = process.mode

    def launched(
        backend: str, *, mode: ProducerMode, selection: ImageSelection
    ) -> native.ConsumerProcess:
        assert (backend, mode, selection) == (
            "wayland",
            process.mode,
            probe.consumer_diagnostic.selection,
        )
        return process

    monkeypatch.setattr(native, "ConsumerProcess", launched)
    prepared: dict[str, object] = {
        "final": {"devt": 123},
        "compositor": {"pid": 41, "start": 99},
        "admission": [{"fd": 17}],
    }
    probe.consumer_diagnostic.consumer_result["prepare"] = prepared
    root_record: dict[str, object] = {}

    def root_phase(value: Mapping[str, object]) -> dict[str, object]:
        assert value == {
            "command": "transport-diagnostic",
            "operation": "normal-native-initial",
        }
        root_record.update(
            name="normal-native-initial",
            status="passed",
            begin_monotonic_ns=time.monotonic_ns(),
            final=prepared["final"],
            compositor=prepared["compositor"],
            admission=prepared["admission"],
            events={
                "shortcut": [[1, 139, 1], [1, 139, 0]],
                "final": [[1, 57, 1], [1, 57, 0]],
            },
            active_keys={"shortcut": [], "final": []},
            device_removed={"shortcut": False, "final": False},
        )
        marker.with_name("fault").write_text(fault, encoding="ascii")
        marker.write_bytes(b"ready")
        root_record["end_monotonic_ns"] = time.monotonic_ns()
        return {
            "phase": "normal-native-initial",
            "name": "normal-native-initial",
            "status": "passed",
            "record": root_record,
        }

    monkeypatch.setattr(native, "request", root_phase)
    if fault == "none":
        probe.consumer_diagnostic.consumer_phase("normal-native-initial")
        assert probe.consumer_diagnostic.consumer_cases[0]["status"] == "passed"
    else:
        with pytest.raises(transport.ProbeError, match=r"SDL|timeout"):
            probe.consumer_diagnostic.consumer_phase("normal-native-initial")
        assert probe.consumer_diagnostic.consumer_cases[0]["status"] == "failed"
    assert probe.consumer_diagnostic.consumer_cases[0]["root_phase"] == root_record
    stages = transport.object_rows(probe.consumer_diagnostic.consumer_cases[0]["focus"])
    assert len(stages) == 1
    assert stages[0]["status"] == "passed"
    assert stages[0]["before_ns"] == process.launched_ns
    assert int(str(stages[0]["after_ns"])) - process.launched_ns <= 10_000_000_000
    focus_snapshot = transport.object_record(stages[0]["snapshot"])
    assert process.process is not None
    assert focus_snapshot["pid"] == process.process.pid
    assert focus_snapshot["events"] == []
    assert focus_snapshot["sequence_start"] == focus_snapshot["sequence_end"] == 0
    assert probe.consumer_diagnostic.consumer_cases[0]["consumers"]
    probe.consumer_diagnostic.stop_consumer("wayland")
    exit_record = transport.object_record(probe.consumer_diagnostic.exits["wayland"])
    assert exit_record["returncode"] == 0
    assert exit_record["forced_kill"] is False
    probe.output = marker.parent / "transport-probe.json"
    probe.consumer_diagnostic.publish_consumers()
    data = (marker.parent / "native-transport-consumers.json").read_bytes()
    report = transport.object_record(json.loads(data))
    assert report["status"] == "failed"
    assert (
        transport.object_rows(report["cases"])[0]["status"]
        == probe.consumer_diagnostic.consumer_cases[0]["status"]
    )
    reference = transport.object_record(probe.result["native_transport"])
    assert reference["bytes"] == len(data)


def assert_normal_focus_roles(probe: native.NativeProbe) -> None:
    """Check raw stage roles and original deadlines against each case snapshot."""
    expected = [
        [("wayland", True, 10_000_000_000, 0)],
        [("x11", True, 10_000_000_000, 0), ("wayland", False, 3_000_000_000, 2)],
        [("wayland", True, 5_000_000_000, 2)],
    ]
    previous_root_end = 0
    for row, wanted in zip(
        probe.consumer_diagnostic.consumer_cases, expected, strict=True
    ):
        assert row["status"] == "passed"
        stages = transport.object_rows(row["focus"])
        assert len(stages) == len(wanted)
        root = transport.object_record(row["root_phase"])
        consumers = transport.object_record(row["consumers"])
        for stage, (backend, focused, budget, offset) in zip(
            stages, wanted, strict=True
        ):
            assert set(stage) == {
                "backend",
                "focused",
                "status",
                "before_ns",
                "after_ns",
                "snapshot",
            }
            assert (stage["backend"], stage["focused"], stage["status"]) == (
                backend,
                focused,
                "passed",
            )
            before, after = int(str(stage["before_ns"])), int(str(stage["after_ns"]))
            snapshot = transport.object_record(stage["snapshot"])
            case_snapshot = transport.object_record(consumers[backend])
            assert (
                previous_root_end < before <= int(str(snapshot["sampled_ns"])) <= after
            )
            assert after - before <= budget
            assert after <= int(str(root["begin_monotonic_ns"]))
            assert snapshot["events"] == []
            assert snapshot["space_held"] is False
            assert snapshot["focused"] is focused
            assert snapshot["sequence_start"] == snapshot["sequence_end"] == offset
            for key in (
                "pid",
                "start",
                "backend_actual",
                "window_id",
                "credentials",
                "identity",
            ):
                assert snapshot[key] == case_snapshot[key]
            previous_root_end = after
        previous_root_end = int(str(root["end_monotonic_ns"]))
    x11_exit = transport.object_record(probe.consumer_diagnostic.exits["x11"])
    assert x11_exit["returncode"] == 0
    assert x11_exit["forced_kill"] is False
    returned = transport.object_rows(
        probe.consumer_diagnostic.consumer_cases[2]["focus"]
    )[0]
    assert int(str(returned["before_ns"])) >= int(str(x11_exit["end_ns"]))
    with pytest.raises(ChildProcessError):
        os.waitpid(int(str(x11_exit["pid"])), os.WNOHANG)


def test_native_normal_focus_stages_pin_raw_roles_and_original_order(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise actual children/sockets/reaping across all three normal phases."""
    initial, marker = external_consumer
    constructor = native.ConsumerProcess
    children: list[native.ConsumerProcess] = []
    probe = native.NativeProbe()
    probe.mode = initial.mode
    probe.consumer_diagnostic.mode = initial.mode
    prepared: dict[str, object] = {
        "final": {"devt": 123},
        "compositor": {"pid": 41, "start": 99},
        "admission": [{"fd": 17}],
    }
    probe.consumer_diagnostic.consumer_result["prepare"] = prepared

    def launch(
        backend: str, *, mode: ProducerMode, selection: ImageSelection
    ) -> native.ConsumerProcess:
        if backend == "wayland":
            return initial
        assert backend == "x11"
        child = constructor(backend=backend, mode=mode, selection=selection)
        children.append(child)
        assert child.pin is not None
        marker.with_name("wayland-unfocus-while").write_text(
            json.dumps({"pid": child.pin.pid, "start": child.pin.start}),
            encoding="ascii",
        )
        return child

    def root_phase(value: Mapping[str, object]) -> dict[str, object]:
        name = str(value["operation"])
        assert value["command"] == "transport-diagnostic"
        assert name in (
            "normal-native-initial",
            "normal-x11-active",
            "normal-native-return",
        )
        started = time.monotonic_ns()
        backend = "x11" if name == "normal-x11-active" else "wayland"
        marker.write_text(
            json.dumps(
                {
                    "phase": name,
                    "actions": {backend: ["press", "release"]},
                }
            ),
            encoding="ascii",
        )
        return {
            "record": {
                "name": name,
                "status": "passed",
                "begin_monotonic_ns": started,
                "end_monotonic_ns": time.monotonic_ns(),
                "final": prepared["final"],
                "compositor": prepared["compositor"],
                "admission": prepared["admission"],
                "events": {
                    "shortcut": [[1, 139, 1], [1, 139, 0]],
                    "final": [[1, 57, 1], [1, 57, 0]],
                },
                "active_keys": {"shortcut": [], "final": []},
                "device_removed": {"shortcut": False, "final": False},
            }
        }

    monkeypatch.setattr(native, "ConsumerProcess", launch)
    monkeypatch.setattr(native, "request", root_phase)
    try:
        for name in (
            "normal-native-initial",
            "normal-x11-active",
            "normal-native-return",
        ):
            probe.consumer_diagnostic.consumer_phase(name)
        assert_normal_focus_roles(probe)
    finally:
        for backend in list(probe.consumer_diagnostic.consumers):
            probe.consumer_diagnostic.stop_consumer(backend)
        for child in children:
            child.close()


@pytest.mark.parametrize("fault", ["none", "repeat", "stuck"])
def test_focus_wait_keeps_raw_dirty_snapshot_without_advancing_events(
    external_consumer: tuple[native.ConsumerProcess, Path],
    fault: str,
) -> None:
    """Focus readiness cannot discard keys or held state to manufacture neutrality."""
    child, marker = external_consumer
    marker.with_name("fault").write_text(fault, encoding="ascii")
    marker.write_bytes(b"ready")
    probe = native.NativeProbe()
    probe.consumer_diagnostic.consumers["wayland"] = child
    row: dict[str, object] = {"focus": []}
    with pytest.raises(transport.ProbeError, match=r"held SPACE|unconsumed key events"):
        probe.consumer_diagnostic.wait_focus(
            row,
            "wayland",
            focused=True,
            budget_ns=10_000_000_000,
            before_ns=child.launched_ns,
        )
    stage = transport.object_rows(row["focus"])[0]
    assert stage["status"] == "failed"
    assert stage["error"]
    assert stage["snapshot"] is child.latest
    snapshot = transport.object_record(stage["snapshot"])
    assert snapshot["events"]
    assert snapshot["sequence_start"] == child.offset == 0
    assert int(str(snapshot["sequence_end"])) > 0
    assert (
        int(str(stage["before_ns"]))
        <= int(str(snapshot["sampled_ns"]))
        <= int(str(stage["after_ns"]))
    )


@pytest.mark.parametrize("failure", ["already-expired", "positive-reply-too-late"])
def test_focus_wait_uses_one_launch_deadline_and_retains_late_positive(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Model only the clock boundary; successful real RPC cannot reset acquisition."""
    child, _marker = external_consumer
    probe = native.NativeProbe()
    probe.consumer_diagnostic.consumers["wayland"] = child
    budget = 10_000_000_000
    skew = 0
    calls: list[float] = []
    actual_snapshot = child.snapshot

    def snapshot(*, timeout: float = 1) -> dict[str, object]:
        nonlocal skew
        calls.append(timeout)
        value = actual_snapshot(timeout=timeout)
        skew = budget + 1
        return value

    def now() -> int:
        if failure == "already-expired":
            return child.launched_ns + budget
        return time.monotonic_ns() + skew

    row: dict[str, object] = {"focus": []}
    with monkeypatch.context() as clock:
        clock.setattr(
            native, "time", SimpleNamespace(monotonic_ns=now, sleep=time.sleep)
        )
        clock.setattr(child, "snapshot", snapshot)
        with pytest.raises(transport.ProbeError, match="original absolute deadline"):
            probe.consumer_diagnostic.wait_focus(
                row,
                "wayland",
                focused=True,
                budget_ns=budget,
                before_ns=child.launched_ns,
            )
    stage = transport.object_rows(row["focus"])[0]
    assert stage["status"] == "failed"
    assert stage["before_ns"] == child.launched_ns
    assert int(str(stage["after_ns"])) - child.launched_ns >= budget
    assert child.offset == 0
    if failure == "already-expired":
        assert calls == []
        assert stage["snapshot"] is None
    else:
        assert len(calls) == 1
        assert 0 < calls[0] <= 5
        assert stage["snapshot"] is child.latest
        state = transport.object_record(stage["snapshot"])
        assert state["focused"] is True
        assert state["events"] == []
        assert state["sequence_start"] == state["sequence_end"] == 0


def test_focus_acquisition_continues_one_pending_read_without_resending(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A five-second RPC ceiling cannot silently shorten original acquisition10."""
    child, _marker = external_consumer
    probe = native.NativeProbe()
    probe.consumer_diagnostic.consumers["wayland"] = child
    actual_packet, actual_send = (
        stock_shortcut_service.packet,
        stock_shortcut_service.send_packet,
    )
    skew = 0
    sent: list[Mapping[str, object]] = []
    read_timeouts: list[float | None] = []

    def send(channel: socket.socket, value: Mapping[str, object]) -> None:
        sent.append(dict(value))
        actual_send(channel, value)

    def receive(channel: socket.socket) -> dict[str, object]:
        nonlocal skew
        read_timeouts.append(channel.gettimeout())
        if len(read_timeouts) == 1:
            skew = 5_000_000_000
            message = "modeled first bounded receive"
            raise TimeoutError(message)
        return actual_packet(channel)

    row: dict[str, object] = {"focus": []}
    with monkeypatch.context() as boundary:
        boundary.setattr(
            native,
            "time",
            SimpleNamespace(
                monotonic_ns=lambda: time.monotonic_ns() + skew,
                sleep=time.sleep,
            ),
        )
        boundary.setattr(native, "send_packet", send)
        boundary.setattr(native, "packet", receive)
        probe.consumer_diagnostic.wait_focus(
            row,
            "wayland",
            focused=True,
            budget_ns=10_000_000_000,
            before_ns=child.launched_ns,
        )
    assert sent == [{"command": "snapshot"}]
    assert len(read_timeouts) == 2
    assert read_timeouts[0] == 5
    assert read_timeouts[1] is not None
    assert 0 < read_timeouts[1] < 5
    assert child.pending_snapshot_ns is None
    assert child.offset == 0
    stage = transport.object_rows(row["focus"])[0]
    assert stage["status"] == "passed"
    assert stage["snapshot"] is child.latest
    assert stage["before_ns"] == child.launched_ns
    assert (
        5_000_000_000
        <= int(str(stage["after_ns"])) - child.launched_ns
        <= 10_000_000_000
    )


@pytest.mark.parametrize("failure", ["none", "send-exhausted-budget"])
def test_terminal_snapshot_keeps_send_and_receive_in_one_absolute_budget(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """A slow real send leaves only the remaining time for the same reply."""
    child, _marker = external_consumer
    # Child startup is outside this independently budgeted slow-send operation.
    assert child.snapshot()["status"] == "ready"
    started = time.monotonic_ns()
    elapsed = 0
    read_timeouts: list[float | None] = []
    send, receive = stock_shortcut_service.send_packet, stock_shortcut_service.packet

    def send_snapshot(channel: socket.socket, value: Mapping[str, object]) -> None:
        nonlocal elapsed
        send(channel, value)
        elapsed = 1_900_000_000 if failure == "none" else 2_000_000_001

    def read_snapshot(channel: socket.socket) -> dict[str, object]:
        read_timeouts.append(channel.gettimeout())
        return receive(channel)

    monkeypatch.setattr(
        native, "time", SimpleNamespace(monotonic_ns=lambda: started + elapsed)
    )
    monkeypatch.setattr(native, "send_packet", send_snapshot)
    monkeypatch.setattr(native, "packet", read_snapshot)
    if failure == "none":
        state = child.snapshot(timeout=2, deadline_ns=started + 2_000_000_000)
        assert state["status"] == "ready"
        assert read_timeouts == [0.1]
    else:
        with pytest.raises(transport.ProbeError, match="deadline"):
            child.snapshot(timeout=2, deadline_ns=started + 2_000_000_000)
        assert read_timeouts == []


def test_failed_initial_focus_is_published_before_any_root_case(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An actor's real dirty snapshot survives refusal before diagnostic authority."""
    child, marker = external_consumer
    marker.write_bytes(b"ready")
    probe = native.NativeProbe()
    probe.mode = child.mode
    probe.consumer_diagnostic.mode = child.mode

    def launched(
        backend: str, *, mode: ProducerMode, selection: ImageSelection
    ) -> native.ConsumerProcess:
        assert backend == "wayland"
        assert mode == child.mode
        assert selection == probe.consumer_diagnostic.selection
        return child

    monkeypatch.setattr(native, "ConsumerProcess", launched)

    def root_forbidden(_value: Mapping[str, object]) -> dict[str, object]:
        pytest.fail("Root phase must not run after failed focus readiness")

    monkeypatch.setattr(native, "request", root_forbidden)
    with pytest.raises(transport.ProbeError, match="unconsumed key events"):
        probe.consumer_diagnostic.consumer_phase("normal-native-initial")
    assert len(probe.consumer_diagnostic.consumer_cases) == 1
    row = probe.consumer_diagnostic.consumer_cases[0]
    assert row["status"] == "failed"
    assert "root_phase" not in row
    assert "phase_boundary" not in row
    probe.output = marker.parent / "transport-probe.json"
    probe.consumer_diagnostic.publish_consumers()
    receipt = transport.object_record(
        json.loads(
            (marker.parent / "native-transport-consumers.json").read_bytes(),
        )
    )
    stored = transport.object_rows(receipt["cases"])[0]
    stage = transport.object_rows(stored["focus"])[0]
    assert stage["status"] == "failed"
    assert stage["error"]
    snapshot = transport.object_record(stage["snapshot"])
    assert child.pin is not None
    assert snapshot["pid"] == child.pin.pid
    assert snapshot["start"] == child.pin.start
    assert snapshot["events"]
    assert snapshot["sequence_start"] == 0
    assert receipt["status"] == "failed"
    assert child.offset == 0


@pytest.mark.parametrize(
    "fault",
    [
        "bad-window-geometry",
        "bad-drawable-geometry",
        "bad-producer",
        "gl-error",
        "bad-readback",
        "software",
        "no-frame",
        "boolean-frame",
        "frame-regressed",
    ],
)
def test_consumer_snapshot_requires_fresh_geometry_original_frame_and_hardware(
    external_consumer: tuple[native.ConsumerProcess, Path],
    fault: str,
) -> None:
    """An installed child cannot qualify ready using stale geometry or bad frames."""
    child, marker = external_consumer
    initial = child.snapshot()
    assert initial["frames_submitted"] == 2
    marker.with_name("fault").write_text(fault, encoding="ascii")
    with pytest.raises(transport.ProbeError, match="SDL"):
        child.snapshot()
    assert child.latest is not None
    assert child.latest["pid"] == initial["pid"]
    assert child.frames_submitted == 2


@pytest.mark.parametrize("fault", ["rgb-boundary", "alpha-not-255"])
def test_consumer_snapshot_accepts_original_rgb_tolerance_without_alpha_guard(
    external_consumer: tuple[native.ConsumerProcess, Path],
    fault: str,
) -> None:
    """Keep the original RGB-only predicate rather than invent alpha255 acceptance."""
    child, marker = external_consumer
    marker.with_name("fault").write_text(fault, encoding="ascii")
    state = child.snapshot()
    assert state["status"] == "ready"
    assert state["readback_gl_error"] == 0
    assert state["frames_submitted"] == child.frames_submitted == 2
    if fault == "alpha-not-255":
        assert state["readback_rgba"] == [26, 179, 51, 17]
    else:
        assert state["readback_rgba"] == [29, 176, 54, 255]


@pytest.mark.parametrize("fault", ["wrong-backend", "stale-start"])
def test_consumer_snapshot_refuses_backend_echo_and_reused_process_identity(
    external_consumer: tuple[native.ConsumerProcess, Path],
    fault: str,
) -> None:
    """Neither requested backend nor a nearby process start qualifies actual SDL."""
    process, marker = external_consumer
    marker.with_name("fault").write_text(fault, encoding="ascii")
    with pytest.raises(transport.ProbeError, match="SDL snapshot"):
        process.snapshot()
    exit_record = process.close()
    assert exit_record["returncode"] == 0
    assert exit_record["forced_kill"] is False


@pytest.mark.parametrize("backend", ["stock-labwc", "xwayland-openbox"])
def test_installed_probe_dispatch_uses_immutable_selection_and_publishes_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
) -> None:
    """The real entry point never guesses legacy43 from DISPLAY or a missing cookie."""
    selection = tmp_path / "image-selection.json"
    selection.write_text(
        json.dumps(
            {
                "release": "44" if backend == "stock-labwc" else "43.1",
                "cpu_variant": "v3" if backend == "stock-labwc" else "generic",
                "display_backend": backend,
            }
        ),
        encoding="utf-8",
    )
    original_lstat = Path.lstat

    def root_owned(path: Path) -> os.stat_result:
        info = original_lstat(path)
        if path == selection:
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(Path, "lstat", root_owned)
    monkeypatch.setattr(transport_probe_entrypoint, "RUNTIME_ROOT", tmp_path)
    monkeypatch.setattr(os, "getuid", lambda: 0)
    monkeypatch.setenv("GOW_INPUT_TRIAL_RESULTS", str(tmp_path))
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.delenv("XAUTHORITY", raising=False)
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    assert transport_probe_entrypoint.main() == 1
    result = transport.object_record(
        json.loads((tmp_path / "transport-probe.json").read_bytes())
    )
    assert result["status"] == "failed"
    assert result["cases"] == []
    assert result["cleanup"] == {"status": "passed", "errors": []}
    if backend == "stock-labwc":
        assert result["errors"] == ["Native receiver requires stock app identity"]
        reference = transport.object_record(result["native_transport"])
        data = (tmp_path / "native-transport-consumers.json").read_bytes()
        assert reference["bytes"] == len(data)
        assert transport.object_record(json.loads(data))["not_run_cases"] == [
            "normal-native-initial",
            "normal-x11-active",
            "normal-native-return",
            "hold-source",
            "remove-source",
            "hold-final",
            "remove-final",
            "complete",
        ]
        assert (
            tmp_path / "native-transport-consumers.json"
        ).stat().st_mode & 0o777 == 0o600
    else:
        assert result["errors"] == ["probe must run as the non-root application UID"]
        assert "native_transport" not in result


def test_native_context_accepts_stock_state_written_by_the_application(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stock44 writer, root observer and app consumer share actual bytes."""
    state = tmp_path / "hotkeygen.state"
    raw = (
        b'{"context":{"name":"trial","keys":{"menu":"KEY_SPACE"}},'
        b'"include_common":false}\n'
    )
    state.write_bytes(raw)
    state.chmod(0o600)
    monkeypatch.setattr(
        native_transport_diagnostic,
        "CONTEXT_PATH",
        tmp_path / native_transport_diagnostic.CONTEXT_PATH.name,
    )
    observed = native_transport_diagnostic.context_file(os.getuid())
    assert observed is not None
    accepted = native.NativeProbe().context_file({"context_file": observed})
    assert accepted is not None
    assert accepted["identity"] == [state.stat().st_dev, state.stat().st_ino]
    assert accepted["uid"] == os.getuid()
    assert accepted["value"] == {
        "context": {"name": "trial", "keys": {"menu": "KEY_SPACE"}},
        "include_common": False,
    }
    assert state.read_bytes() == raw


def context_observation(private: Path) -> dict[str, object]:
    """Retain independently read private bytes and their actual file identity."""
    content = private.read_bytes()
    info = private.stat()
    return {
        "path": "/var/run/hotkeygen.state",
        "identity": [info.st_dev, info.st_ino],
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "nlink": 1,
        "size": len(content),
        "bytes_base64": base64.b64encode(content).decode("ascii"),
        "value": json.loads(content),
    }


def private_context_reader(
    monkeypatch: pytest.MonkeyPatch, private: Path, endpoint: Path
) -> None:
    """Require root-peer IPC instead of allowing an application private-file read."""
    original_read = Path.read_bytes

    def no_private_read(path: Path) -> bytes:
        assert path not in (private, Path("/var/run/hotkeygen.state"))
        return original_read(path)

    original_credentials = socket.socket.getsockopt

    def root_peer(
        connection: socket.socket, level: int, option: int, length: int = 0
    ) -> bytes | int:
        if (level, option) == (socket.SOL_SOCKET, socket.SO_PEERCRED):
            return struct.pack("3i", 1, 0, 0)
        return original_credentials(connection, level, option, length)

    monkeypatch.setattr(Path, "read_bytes", no_private_read)
    monkeypatch.setattr(socket.socket, "getsockopt", root_peer)
    monkeypatch.setattr(
        native, "native_request", partial(stock_shortcut_service.request, path=endpoint)
    )


def serve_context_observations(
    listener: socket.socket,
    replies: Sequence[dict[str, object]],
    *,
    cancel_second: bool = False,
) -> None:
    """Serve actual context requests, or interrupt the second owned observation."""
    for index, reply in enumerate(replies):
        channel, _address = listener.accept()
        with channel:
            channel.settimeout(3)
            assert stock_shortcut_service.packet(channel) == {"command": "stock-state"}
            if cancel_second and index == 1:
                os.kill(os.getpid(), signal.SIGTERM)
                assert channel.recv(1) == b""
            else:
                stock_shortcut_service.send_packet(
                    channel,
                    {"command": "stock-state", "ok": True, "context_file": reply},
                )


@pytest.mark.parametrize(
    "fault", ["edited", "replaced", "forged-bytes", "foreign-owner", "unchanged"]
)
def test_private_context_ownership_uses_root_socket_bytes_and_inode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Changed private context bytes, identity or ownership cannot admit a command."""
    private = tmp_path / "hotkeygen.state"
    private.write_bytes(b'{"context":{"name":"es","keys":{"menu":"KEY_SPACE"}}}')
    pinned = context_observation(private)
    if fault == "edited":
        private.write_bytes(b'{"context":{"name":"foreign","keys":{}}}')
    elif fault == "replaced":
        replacement = tmp_path / "replacement"
        replacement.write_bytes(private.read_bytes())
        replacement.replace(private)
    current = context_observation(private)
    if fault == "forged-bytes":
        current["bytes_base64"] = base64.b64encode(b"forged").decode("ascii")
    elif fault == "foreign-owner":
        current["uid"] = os.getuid() + 1
    endpoint = tmp_path / "shortcut-control"
    private_context_reader(monkeypatch, private, endpoint)
    probe = native.NativeProbe()
    probe.context_observation = pinned
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(endpoint))
        listener.listen(1)
        listener.settimeout(3)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                server = executor.submit(
                    serve_context_observations, listener, [current]
                )
                try:
                    if fault == "unchanged":
                        probe.require_context_ownership()
                    else:
                        with pytest.raises(transport.ProbeError, match="context"):
                            probe.context("trial", {"exit": "KEY_F12"})
                finally:
                    server.result(timeout=3)
        finally:
            probe.close()
    assert probe.context_changed is False
    assert probe.pad is None


def assert_published_context_failure(
    probe: native.NativeProbe,
    pinned: dict[str, object],
    *,
    cancelled: bool,
) -> None:
    """Check the public durable primary/observation failures after owned cleanup."""
    assert probe.context_changed is True
    assert probe.pad is None
    assert probe.context_observation == pinned
    assert probe.output is not None
    result = transport.object_record(json.loads(probe.output.read_bytes()))
    assert result["cleanup"] == {"status": "passed", "errors": []}
    assert result["errors"] == []
    failures = result["context_failures"]
    assert isinstance(failures, list)
    assert len(failures) == 1
    failure = transport.object_record(failures[0])
    assert failure["name"] == "trial"
    primary = failure["command_error"]
    assert isinstance(primary, str)
    assert primary.startswith("stock command failed: /usr/bin/hotkeygen returned 1")
    assert failure["observation_error"]
    assert failure["observation_error"] != primary
    assert failure["observation_status"] == ("cancelled" if cancelled else "failed")
    rows = result["cases"]
    assert isinstance(rows, list)
    assert len(rows) == 1
    row = transport.object_record(rows[0])
    assert row["status"] == "failed"
    if cancelled:
        assert "error" not in row
    else:
        assert row["error"] == primary


@pytest.mark.parametrize(
    "cancellation", [None, InterruptedError, KeyboardInterrupt, SystemExit]
)
def test_context_command_failure_retains_both_errors_and_fresh_cancellation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancellation: type[BaseException] | None,
) -> None:
    """A real command refusal cannot erase secondary failure or fresh cancellation."""
    private = tmp_path / "hotkeygen.state"
    private.write_bytes(b'{"context":{"name":"es","keys":{"menu":"KEY_SPACE"}}}')
    pinned = context_observation(private)
    blocked = tmp_path / "not-a-directory"
    blocked.write_bytes(b"owned command refusal boundary")
    monkeypatch.setenv("TRANSPORT_CONTEXT_PATH", str(blocked / "state"))
    install_stock_processes(monkeypatch)
    endpoint = tmp_path / "shortcut-control"
    private_context_reader(monkeypatch, private, endpoint)
    probe = native.NativeProbe()
    probe.context_observation = pinned
    probe.receiver = Display()
    probe.output = tmp_path / "report.json"
    previous_handler = signal.getsignal(signal.SIGTERM)

    def interrupt(_signum: int, _frame: FrameType | None) -> None:
        assert cancellation is not None
        message = "owned context observation interrupted"
        raise cancellation(message)

    if cancellation is not None:
        signal.signal(signal.SIGTERM, interrupt)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
        listener.bind(str(endpoint))
        listener.listen(1)
        listener.settimeout(3)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                server = executor.submit(
                    serve_context_observations,
                    listener,
                    [pinned, pinned],
                    cancel_second=cancellation is not None,
                )
                try:
                    operation = partial(probe.context, "trial", {"exit": "KEY_F12"})
                    if cancellation is None:
                        probe.case(
                            name=RECEIVER_CASES[0],
                            expected={},
                            function=lambda _row: operation(),
                        )
                    else:
                        with pytest.raises(cancellation):
                            probe.case(
                                name=RECEIVER_CASES[0],
                                expected={},
                                function=lambda _row: operation(),
                            )
                finally:
                    server.result(timeout=3)
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
            probe.close()
            assert probe.publish()
    assert_published_context_failure(probe, pinned, cancelled=cancellation is not None)


def assert_published_stock_command_output(probe: native.NativeProbe) -> None:
    """Check bounded distinct failure streams in the owned published report."""
    assert probe.output is not None
    result = transport.object_record(json.loads(probe.output.read_bytes()))
    assert result["cleanup"] == {"status": "passed", "errors": []}
    failures = result["context_failures"]
    assert isinstance(failures, list)
    assert len(failures) == 1
    failure = transport.object_record(failures[0])
    primary = failure["command_error"]
    assert isinstance(primary, str)
    assert "/usr/bin/hotkeygen" in primary
    assert "17" in primary
    assert failure["observation_status"] == "failed"
    assert failure["observation_error"] != primary
    assert "stdout:" in primary
    assert "stderr:" in primary
    stdout, stderr = primary.split("stdout:", 1)[1].split("stderr:", 1)
    for stream, observed, tail in (
        (stdout, "1540", "\u03a9" * 1020 + "OUT\n"),
        (stderr, "1104", "E" * 1020 + "ERR\n"),
    ):
        assert "Unicode code points" in stream
        assert observed in stream
        assert "truncated=True" in stream
        assert repr(tail) in stream
    assert "\u03a9" * 1021 not in primary
    assert "E" * 1022 not in primary
    assert len(primary.encode("utf-8")) < 8000
    assert probe.output.stat().st_mode & 0o777 == 0o600


def test_failed_stock_command_publishes_bounded_separate_streams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Retain real CLI output without replacing its failure with an observation."""
    private = tmp_path / "hotkeygen.state"
    private.write_bytes(b'{"context":{"name":"es","keys":{"menu":"KEY_SPACE"}}}')
    pinned = context_observation(private)
    endpoint = tmp_path / "shortcut-control"
    private_context_reader(monkeypatch, private, endpoint)
    monkeypatch.delenv("GOW_NATIVE_RESULTS", raising=False)
    fixture = (
        Path(__file__).with_name("native_executable_fixtures") / "transport_platform.py"
    )
    invocations = 0

    def failing_stock_run(
        _command: Sequence[str],
        *,
        check: bool = False,
        capture_output: bool = False,
        text: bool = False,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str]:
        nonlocal invocations
        invocations += 1
        completed = subprocess.run(  # noqa: S603 - Fixed owned fixture.
            [sys.executable, str(fixture), "hotkeygen-failure"],
            check=check,
            capture_output=capture_output,
            text=text,
            timeout=timeout,
        )
        assert completed.returncode == 17
        assert completed.stdout == "\u03a9" * 1536 + "OUT\n"
        assert completed.stderr == "E" * 1100 + "ERR\n"
        return completed

    monkeypatch.setattr(
        transport,
        "subprocess",
        SimpleNamespace(
            run=failing_stock_run,
            SubprocessError=subprocess.SubprocessError,
            TimeoutExpired=subprocess.TimeoutExpired,
        ),
    )
    probe = native.NativeProbe()
    probe.context_observation = pinned
    probe.receiver = Display()
    probe.output = tmp_path / "report.json"
    probe.selected_case = RECEIVER_CASES[0]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
            listener.bind(str(endpoint))
            listener.listen(1)
            listener.settimeout(3)
            with ThreadPoolExecutor(max_workers=1) as executor:
                server = executor.submit(
                    serve_context_observations,
                    listener=listener,
                    replies=[pinned, pinned],
                )
                try:
                    probe.case(
                        name=RECEIVER_CASES[0],
                        expected={},
                        function=lambda _row: probe.context(
                            "trial", {"exit": "KEY_F12"}
                        ),
                    )
                finally:
                    server.result(timeout=3)
    finally:
        probe.close()
        assert probe.publish()
    assert invocations == 1
    assert_published_stock_command_output(probe)


class NativeCodes:
    """Independent Linux evdev values used by the native receiver loss scenario."""

    EV_KEY = 1
    BTN_MODE = 316
    BTN_START = 315
    BTN_SOUTH = 304
    BTN_EAST = 305
    BTN_NORTH = 307
    KEY_LEFTCTRL = 29
    KEY_F9 = 67
    KEY_F10 = 68
    KEY_F12 = 88
    KEY_SPACE = 57


class NativeEvdev(ModuleType):
    """Provide stock code lookup but forbid an application creator descriptor."""

    def __init__(self) -> None:
        """Expose real code lookup with no application creation implementation."""
        super().__init__("native_fixture_evdev")
        self.ecodes = NativeCodes()

    def UInput(self, **_arguments: object) -> None:  # noqa: N802 - external evdev ABI.
        """Fail if native producer cutover reaches the legacy creation boundary."""
        pytest.fail("native receiver attempted application UInput")


def install_stock_processes(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Run actual fixed fixture CLIs while forbidding app producer children."""
    original_run = subprocess.run
    fixture = (
        Path(__file__).with_name("native_executable_fixtures") / "transport_platform.py"
    )
    commands: list[list[str]] = []

    def stock_run(
        command: Sequence[str],
        *,
        check: bool = False,
        capture_output: bool = False,
        text: bool = False,
        timeout: float | None = None,
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        selected = {
            "/usr/bin/hotkeygen": "hotkeygen",
            "/usr/bin/wlr-randr": "wlr-randr",
            "/usr/bin/grim": "grim",
        }
        assert command[0] in selected, (
            "application attempted a non-stock diagnostic command"
        )
        commands.append(list(command))
        tail = list(command[1:]) if command[0] == "/usr/bin/hotkeygen" else []
        return original_run(
            [sys.executable, str(fixture), selected[command[0]], *tail],
            check=check,
            capture_output=capture_output,
            text=text,
            timeout=timeout,
        )

    class ApplicationProcesses(ModuleType):
        """Keep stock CLI calls real and reject any app-owned producer child."""

        SubprocessError = subprocess.SubprocessError
        TimeoutExpired = subprocess.TimeoutExpired

        def __init__(self) -> None:
            """Keep an explicit application-only subprocess boundary."""
            super().__init__("application_processes")

        def Popen(self, *_arguments: object, **_options: object) -> None:  # noqa: N802 - subprocess boundary.
            """Reject producer launches while stock executable helpers stay real."""
            pytest.fail("native receiver attempted application producer Popen")

        def run(
            self,
            command: Sequence[str],
            *,
            check: bool = False,
            capture_output: bool = False,
            text: bool = False,
            timeout: float | None = None,
        ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
            """Execute the fixed stock CLI at the real subprocess boundary."""
            return stock_run(
                command=command,
                check=check,
                capture_output=capture_output,
                text=text,
                timeout=timeout,
            )

    monkeypatch.setattr(transport, "subprocess", ApplicationProcesses())
    monkeypatch.setattr(native, "subprocess", ApplicationProcesses())
    monkeypatch.setattr(subprocess, "run", stock_run)
    return commands


def install_private_stock_files(
    platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Model root metadata without granting the app direct context-byte access."""
    original_read_text = Path.read_text
    original_read_bytes = Path.read_bytes
    original_fstat = os.fstat
    original_peer = socket.socket.getsockopt
    status_info = platform.status_path.stat()

    def read_stock(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == Path("/usr/share/evmapy/hotkeys.keys"):
            return (
                '{"actions_player1":['
                '{"trigger":["hotkey","start"],"type":"key","target":"KEY_EXIT"},'
                '{"trigger":["hotkey","b"],"type":"key","target":"KEY_MENU"},'
                '{"trigger":["hotkey","y"],"type":"key","target":"KEY_SAVE"}]}'
            )
        if path == Path("/etc/hotkeygen/default_mapping.conf"):
            return '{"KEY_EXIT":"exit","KEY_MENU":"menu","KEY_SAVE":"save_state"}'
        if path == Path("/etc/hotkeygen/default_context.conf"):
            return os.environ["TRANSPORT_DEFAULT_CONTEXT"]
        return original_read_text(path, encoding=encoding, errors=errors)

    def private_context_unreadable(path: Path) -> bytes:
        assert path not in (
            platform.context_path,
            Path("/var/run/hotkeygen.state"),
        ), "application directly read private stock context"
        return original_read_bytes(path)

    def root_status(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) == (status_info.st_dev, status_info.st_ino):
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    def root_peer(
        connection: socket.socket, level: int, option: int, length: int = 0
    ) -> bytes | int:
        if (level, option) == (socket.SOL_SOCKET, socket.SO_PEERCRED):
            return struct.pack("3i", 1, 0, 0)
        return original_peer(connection, level, option, length)

    monkeypatch.setattr(Path, "read_text", read_stock)
    monkeypatch.setattr(Path, "read_bytes", private_context_unreadable)
    monkeypatch.setattr(os, "fstat", root_status)
    monkeypatch.setattr(socket.socket, "getsockopt", root_peer)


def assert_stock_operation_envelopes(platform: Platform) -> None:
    """Keep ordinary stock replies distinct from the fixed-pad extension replies."""
    ordinary = {"start", "stop", "clear"}
    for value, response in zip(platform.requests, platform.responses, strict=True):
        command = value["command"]
        assert response["ok"] is True
        if command in ordinary:
            assert set(response) == {
                "ok",
                "operation",
                "generation",
                "last_stop",
                "output",
            }
            assert response["operation"] == command
            assert response["output"] == (
                "usable" if command == "start" else "inactive"
            )
            assert type(response["generation"]) is int
            assert response["generation"] > 0
        else:
            assert response["command"] == command
            assert "operation" not in response


def assert_loss_cleanup(
    platform: Platform, probe: native.NativeProbe, work: Path
) -> None:
    """Retain private-context, child-reaping and independent route assertions."""
    assert probe.result["cleanup"] == {"status": "passed", "errors": []}
    assert probe.context_changed is False
    assert json.loads(platform.original_read(platform.context_path)) == json.loads(
        platform.original_context
    )
    assert not work.exists()
    assert not list(platform.configuration.glob("*.json"))
    assert platform.display.closed is True
    assert platform.pad is False
    assert platform.pad_exits == [0, 0]
    assert len(platform.stops) == 2
    assert all(
        item["returncode"] == 0 and item["forced_kill"] is False
        for item in platform.stops
    )
    assert all(
        all(transport.object_record(item["cleanup"]).values())
        for item in platform.stops
    )
    assert (
        len([item for item in platform.requests if item.get("command") == "start"]) == 2
    )
    assert any(item.get("command") == "clear" for item in platform.requests)
    assert_stock_operation_envelopes(platform)
    chord_frames = [
        frame
        for frame in platform.frames
        if any(code == 315 for _kind, code, _value in frame)
    ]
    assert chord_frames == [
        [(1, 316, 1), (1, 315, 1)],
        [(1, 315, 0), (1, 316, 0)],
        [(1, 316, 1), (1, 315, 1)],
        [(1, 315, 0), (1, 316, 0)],
    ]


def configure_loss_probe(
    probe: native.NativeProbe, platform: Platform, root: Path
) -> Path:
    """Prepare shared scenario state using only root-observed context bytes."""
    probe.evdev = NativeEvdev()
    probe.receiver = platform.display
    probe.mode = ProducerMode(width=320, height=240, refresh=60)
    probe.output = root / "transport-probe.json"
    work = root / "work"
    work.mkdir()
    probe.work, probe.work_identity = work, transport.file_identity(work)
    probe.save_initial_context(platform.state())
    probe.selected_case = "held_graceful_source_removal_and_recreation"
    return work


def assert_loss_sequence(row: transport.CaseRow) -> None:
    """Require all optional loss observations before checking their exact values."""
    assert row["status"] == "passed"
    assert "disconnect_passed" in row
    assert row["disconnect_passed"] is True
    assert "disconnect_sequence" in row
    assert row["disconnect_sequence"] == [
        ["Control_L", "press"],
        ["F12", "press"],
        ["Control_L", "release"],
        ["F12", "release"],
    ]
    assert "recreated_first_use_passed" in row
    assert row["recreated_first_use_passed"] is True
    assert "recreated_held_duration_ms" in row
    assert native.integer(row["recreated_held_duration_ms"]) >= 230
    assert "held_after_recreated_first_use" in row
    assert row["held_after_recreated_first_use"] == []


def assert_loss_captures(
    probe: native.NativeProbe, row: transport.CaseRow, root: Path
) -> None:
    """Join both real stock capture receipts to the actual output bytes."""
    assert "capture" in row
    capture = transport.object_record(row["capture"])
    assert capture["mechanism"] == "stock grim/wlr-screencopy"
    assert capture["width"] == 320
    assert capture["height"] == 240
    image = root / "held_graceful_source_removal_and_recreation.png"
    assert image.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    failure_capture = probe.capture_failure()
    assert failure_capture["mechanism"] == "stock grim/wlr-screencopy"
    assert failure_capture["width"] == 320
    assert failure_capture["height"] == 240
    assert (root / "receiver-failure.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def install_loss_environment(
    platform: Platform,
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
) -> list[list[str]]:
    """Bind fixed clients and stock files without changing native selection."""
    original_request = stock_shortcut_service.request
    monkeypatch.setenv("DISPLAY", ":1")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.delenv("XAUTHORITY", raising=False)
    monkeypatch.delenv("GOW_NATIVE_LEASE", raising=False)
    monkeypatch.setenv("GOW_NATIVE_RESULTS", str(root))
    monkeypatch.setenv("TRANSPORT_CONTEXT_PATH", str(platform.context_path))
    install_private_stock_files(platform, monkeypatch)
    client = partial(original_request, path=platform.endpoint)
    monkeypatch.setattr(stock_shortcut_service, "request", client)
    monkeypatch.setattr(native, "native_request", client)
    monkeypatch.setattr(
        native,
        "native_client",
        partial(stock_shortcut_service.client, path=platform.endpoint),
    )
    monkeypatch.setattr(native, "EVMAPY", platform.configuration)
    monkeypatch.setattr(transport, "EVMAPY", platform.configuration)
    monkeypatch.setattr(native, "STATUS", platform.status_path)
    return install_stock_processes(monkeypatch)


def test_native_fixed_root_producer_loss_recreation_restores_private_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run the real shared loss body, root client, stock commands and capture path."""
    platform = Platform(tmp_path)
    probe = native.NativeProbe()

    try:
        commands = install_loss_environment(platform, monkeypatch, tmp_path)
        work = configure_loss_probe(probe, platform, tmp_path)
        initial_final = transport.sources(probe.status())[0]
        probe.new_pad()
        assert isinstance(probe.pad, native_gamepad.SessionPad)
        assert probe.source_records[-1]["source_pid"] != os.getpid()
        first_pad = probe.pad_node
        probe.start_evmapy()
        first_source = probe.shortcut_sysname
        probe.context("trial-disconnect", {"exit": ["KEY_LEFTCTRL", "KEY_F12"]})
        row = probe.case(
            name="held_graceful_source_removal_and_recreation",
            expected={"source_removal_mode": "graceful_SIGTERM"},
            function=probe.loss_and_recreation,
        )
        assert row is not None
        assert_loss_sequence(row)
        assert probe.pad_node != first_pad
        assert probe.shortcut_sysname != first_source
        assert probe.evmapy is None
        assert [item["marker"] for item in probe.context_barriers] == ["F9", "F10"]
        assert transport.sources(probe.status())[0] == initial_final
        assert platform.final.poll() is None
        assert platform.final_start == process_stat(platform.final.pid)[1]
        assert_loss_captures(probe, row, tmp_path)
        probe.close()
        assert_loss_cleanup(platform, probe, work)
        assert [command[0] for command in commands].count("/usr/bin/hotkeygen") == 3
        assert os.environ["DISPLAY"] == ":1"
        assert os.environ["WAYLAND_DISPLAY"] == "wayland-1"
        assert "XAUTHORITY" not in os.environ
    finally:
        try:
            probe.close()
        finally:
            platform.close()
    assert not platform.thread.is_alive()
    assert not platform.errors


@pytest.mark.parametrize("saved", [None, False, True])
@pytest.mark.parametrize("empty", [False, True])
def test_native_context_cleanup_preserves_the_complete_live_baseline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    saved: bool | None,
    empty: bool,
) -> None:
    """Restore common keys through real CLI children and root-observed state."""
    platform = Platform(tmp_path)
    probe = native.NativeProbe()
    keys = {} if empty else {"menu": "KEY_SPACE"}
    monkeypatch.setenv(
        "TRANSPORT_DEFAULT_CONTEXT",
        json.dumps({"name": "es", "keys": keys}),
    )
    monkeypatch.setenv("TRANSPORT_COMMON_CONTEXT", '{"screenshot":"stock-screenshot"}')
    if saved is None:
        platform.context_path.unlink()
    else:
        platform.context_path.write_text(
            json.dumps(
                {
                    "context": {"name": "saved", "keys": keys},
                    "include_common": saved,
                }
            ),
            encoding="utf-8",
        )
    try:
        install_loss_environment(platform, monkeypatch, tmp_path)
        probe.evdev = NativeEvdev()
        probe.receiver = platform.display
        probe.output = tmp_path / "restoration.json"
        initial = platform.state()
        probe.save_initial_context(initial)
        probe.command(
            [
                "/usr/bin/hotkeygen",
                "--disable-common",
                "--new-context",
                "trial",
                '{"exit":["KEY_LEFTCTRL","KEY_F12"]}',
            ]
        )
        probe.remember_context("trial", {"exit": ["KEY_LEFTCTRL", "KEY_F12"]})
        probe.context_changed = True
        probe.close()
        assert probe.publish()
        result = json.loads(probe.output.read_text(encoding="utf-8"))
        assert result["cleanup"] == {"status": "passed", "errors": []}
        assert result["context_restored"]["context"] == initial["context"]
        assert platform.state()["context"] == initial["context"]
        if saved is None:
            assert not platform.context_path.exists()
        else:
            assert (
                json.loads(platform.original_read(platform.context_path))[
                    "include_common"
                ]
                is saved
            )
    finally:
        probe.close()
        platform.close()


@pytest.mark.parametrize(
    "context",
    [None, {}, {"name": "es"}, {"name": False, "keys": {"menu": 57}}],
)
def test_native_context_baseline_refuses_missing_or_invalid_live_observation(
    context: object,
) -> None:
    """A partial default cannot become the cleanup acceptance baseline."""
    probe = native.NativeProbe()
    with pytest.raises(transport.ProbeError):
        probe.save_initial_context({"context": context})
    assert probe.context_saved is False
    assert probe.initial_context is None


def test_native_context_baseline_accepts_stock_empty_custom_context() -> None:
    """Stock permits an empty name and mapping without inventing a default."""
    probe = native.NativeProbe()
    context: dict[str, object] = {"name": "", "keys": {}}
    probe.save_initial_context({"context": context})
    assert probe.context_saved is True
    assert probe.initial_context == context


def test_native_context_baseline_refuses_invalid_saved_common_selection(
    tmp_path: Path,
) -> None:
    """Do not coerce an invalid persisted selection into changed stock semantics."""
    private = tmp_path / "hotkeygen.state"
    raw = b'{"context":{"name":"es","keys":{}},"include_common":"false"}'
    private.write_bytes(raw)
    probe = native.NativeProbe()
    with pytest.raises(
        transport.ProbeError, match="Saved stock common-context selection is invalid"
    ):
        probe.save_initial_context(
            {
                "context": {"name": "es", "keys": {}},
                "context_file": context_observation(private),
            }
        )
    assert probe.context_saved is False
    assert probe.initial_context is None
    assert private.read_bytes() == raw


@pytest.mark.parametrize(
    ("release", "backend"),
    [("44", "wayland"), ("45", "wayland"), ("44", "x11"), (None, "wayland")],
)
def test_transport_reducer_requires_supported_release_backend_pair(
    release: str | None,
    backend: str,
) -> None:
    """Native-looking receipts cannot authorize an unknown selected release."""
    legacy, expected = legacy_transport_receipts()
    binding = fixture_record(legacy["binding"])
    root = transport_root_fixture(binding, fixture_record(expected["final_source"]))
    evidence = {
        "binding": binding,
        "root": {
            "binding": binding,
            "receipt": root,
            "observation": {
                "source": "root-owned-durable-control",
                "control": binding["control"],
            },
        },
        "consumers": transport_consumers_fixture(root),
    }
    expected.update(
        release=release,
        backend=backend,
        compositor=transport_pin(24, 2400),
    )
    if (release, backend) == ("44", "wayland"):
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError, match="backend discriminator"):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault", ["none", "wrong-release", "wrong-owner", "missing-raw"]
)
def test_legacy_transport_aggregate_replays_selected_private_identity(
    fault: str,
) -> None:
    """A complete eight-phase receipt still needs same-case private captures."""
    evidence, expected = legacy_transport_receipts()
    binding = fixture_record(evidence["binding"])
    root = fixture_record(evidence["root"])
    root["raw_path"] = "receivers-native-transport-root-0.json"
    evidence["expected"] = expected
    evidence["checks"] = validate_native_transport(evidence, expected=expected)
    root_capture = "receivers-native-transport-root-0.json"
    consumer_capture = "receivers-native-transport-consumers-raw.json"
    row: dict[str, object] = {
        "name": "receivers",
        "native_transport": evidence,
        "report": {
            "native_transport": {
                "path": "native-transport-consumers.json",
                "status": "terminal-fault",
                "binding": binding,
            }
        },
        "captures": {
            root_capture: root_capture,
            consumer_capture: consumer_capture,
        },
        "ownership": {
            "case_id": binding["run_id"],
            "container_id": binding["container_id"],
        },
    }
    selection = profile_selection(
        "batocera-v44-v3" if fault == "wrong-release" else "batocera-v43.1-generic"
    )
    if fault == "wrong-owner":
        fixture_record(row["ownership"])["case_id"] = "another-owner"
    elif fault == "missing-raw":
        fixture_record(row["captures"]).pop(
            "receivers-native-transport-consumers-raw.json"
        )
    assert native_transport_complete(row, selection=selection) is (fault == "none")


def corrupt_shortcut_metadata(*, fault: str, removal: dict[str, object]) -> None:
    """Alter only the source-removal shortcut metadata's independent before/after."""
    before = fixture_record(fixture_record(removal["kernel_before"])["metadata"])
    after = fixture_record(fixture_record(removal["kernel_after"])["metadata"])
    if fault == "missing-shortcut-metadata":
        before["identity"] = None
    elif fault == "retained-shortcut-metadata":
        after["identity"] = copy.deepcopy(before["identity"])
    else:
        before["path"] = after["path"] = "/run/udev/data/c13:99"


def corrupt_legacy_kernel(
    *, fault: str, root: dict[str, object], rows: list[dict[str, object]]
) -> None:
    """Corrupt one independently checked kernel/process obligation at a time."""
    if fault == "kernel-held":
        fixture_record(rows[4]["active_keys"])["final"] = [57]
    elif fault == "wrong-worker":
        fixture_record(rows[3]["worker"])["start"] = 2501
    elif fault == "copied-native":
        rows[6]["compositor"] = transport_pin(24, 2400)
    elif fault == "missing-enodev":
        fixture_record(rows[6]["removal"])["enodev"] = False
    elif fault == "missing-phase":
        root["cases"] = rows[:-1]
    elif fault == "retained-final-fd":
        removal = fixture_record(rows[6]["removal"])
        removal["input_fds_after"] = [
            {"fd": 7, "node_identity": [1, 77, os.makedev(13, 77)]}
        ]
    elif fault == "helper-identity":
        fixture_record(rows[5]["api"])["helper_source"] = {}
    elif fault in {"helper-executable-inode", "helper-executable-device"}:
        process = fixture_record(fixture_record(rows[5]["api"])["process"])
        key = fault.removeprefix("helper-").replace("-", "_")
        process[key] = int(str(process[key])) + 1
    elif fault in {
        "missing-shortcut-metadata",
        "retained-shortcut-metadata",
        "wrong-shortcut-metadata",
    }:
        corrupt_shortcut_metadata(
            fault=fault, removal=fixture_record(rows[4]["removal"])
        )


def corrupt_legacy_consumer(*, fault: str, apps: list[dict[str, object]]) -> None:
    """Keep consumer corruption separate from the independent root observations."""
    initial = fixture_record(fixture_record(apps[0]["consumers"])["foreground"])
    if fault == "wrong-backend":
        initial["backend_actual"] = "wayland"
    elif fault == "repeat":
        fixture_rows(initial["events"])[0]["repeat"] = True
    elif fault == "duplicate":
        initial["events"] = [
            *fixture_rows(initial["events"]),
            copy.deepcopy(fixture_rows(initial["events"])[0]),
        ]
    elif fault == "background":
        background = fixture_record(fixture_record(apps[1]["consumers"])["foreground"])
        background["events"] = copy.deepcopy(initial["events"])
    elif fault == "action":
        fixture_rows(initial["events"])[0]["action"] = "release"
    elif fault == "focus-return":
        stage = fixture_rows(apps[2]["focus"])[0]
        fixture_record(stage["snapshot"])["focused"] = False


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "kernel-held",
        "wrong-worker",
        "wrong-backend",
        "copied-native",
        "missing-enodev",
        "missing-phase",
        "retained-final-fd",
        "repeat",
        "duplicate",
        "background",
        "action",
        "focus-return",
        "helper-identity",
        "helper-executable-inode",
        "helper-executable-device",
        "missing-shortcut-metadata",
        "retained-shortcut-metadata",
        "wrong-shortcut-metadata",
    ],
)
def test_legacy_eight_receipts_require_kernel_worker_and_exact_window_truth(
    fault: str,
) -> None:
    """Receiver neutrality alone never replaces independent kernel/FD evidence."""
    evidence, expected = legacy_transport_receipts()
    app = fixture_record(evidence["consumers"])
    root = fixture_record(fixture_record(evidence["root"])["receipt"])
    rows = fixture_rows(root["cases"])
    apps = fixture_rows(app["cases"])
    corrupt_legacy_kernel(fault=fault, root=root, rows=rows)
    corrupt_legacy_consumer(fault=fault, apps=apps)
    for root_phase, app_phase in zip(rows, apps, strict=True):
        app_phase["root_phase"] = copy.deepcopy(root_phase)
    if fault == "none":
        checks = validate_native_transport(evidence, expected=expected)
        assert len(checks) == 8
        assert all(row["status"] == "passed" for row in checks)
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault", ["creator", "node", "missing-creator", "missing-node"]
)
def test_legacy_helper_cleanup_is_bound_to_original_send_source(fault: str) -> None:
    """An unrelated reaped helper cannot prove the held source was reclaimed."""
    evidence, expected = legacy_transport_receipts()
    root = fixture_record(fixture_record(evidence["root"])["receipt"])
    cleanup = fixture_record(fixture_record(root["removals"])["helper"])
    if fault == "creator":
        fixture_record(cleanup["creator"])["start"] = 3101
    elif fault == "node":
        cleanup["devt"] = os.makedev(13, 80)
    else:
        cleanup.pop("creator" if fault == "missing-creator" else "devt")
    with pytest.raises(NativeError, match="helper cleanup"):
        validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "absent-container",
        "missing-proof",
        "extra-proof",
        "source",
        "creator-role",
        "session-role",
        "relation",
        "init",
        "extra-init",
        "creator",
        "session",
        "missing-creator-field",
        "extra-session-field",
        "boolean-identity",
        "zero-identity",
        "string-identity",
        "creator-start",
        "creator-parent",
        "session-parent",
        "creator-namespace",
        "session-namespace",
        "session-executable",
        "same-host-pid",
        "init-session-pid",
        "init-host-pid",
        "missing-signal",
        "wrong-signal",
        "missing-death",
        "foreign-killed-creator",
    ],
)
def test_legacy_terminal_requires_host_bound_required_hotkeys_role(fault: str) -> None:
    """Only a pinned required child plus its observed kill proves role failure."""
    evidence, expected = legacy_transport_receipts()
    expected["required_hotkeys"] = copy.deepcopy(expected["required_hotkeys"])
    proof = fixture_record(expected["required_hotkeys"])
    creator = fixture_record(proof["creator"])
    session = fixture_record(proof["session"])
    root = fixture_record(evidence["root"])
    receipt = fixture_record(root["receipt"])
    last = fixture_rows(receipt["cases"])[-1]
    removal = fixture_record(last["removal"])
    replacements: dict[str, tuple[dict[str, object], str, object]] = {
        "absent-container": (root, "terminal_lifecycle", {"container": "absent"}),
        "extra-proof": (proof, "authenticated", True),
        "source": (proof, "source", "unverified"),
        "creator-role": (proof, "creator_role", "unverified"),
        "session-role": (proof, "session_role", "unverified"),
        "relation": (proof, "required_relation", "unverified"),
        "init": (fixture_record(proof["init"]), "start_time_ticks", 999999),
        "extra-init": (fixture_record(proof["init"]), "pid", 1),
        "creator": (proof, "creator", {}),
        "session": (proof, "session", {}),
        "extra-session-field": (session, "argv", []),
        "boolean-identity": (session, "host_pid", True),
        "zero-identity": (session, "start", 0),
        "string-identity": (creator, "host_pid", "1234"),
        "creator-start": (creator, "start", int(str(creator["start"])) + 1),
        "creator-parent": (creator, "parent", int(str(session["pid"])) + 1),
        "session-parent": (session, "parent", 2),
        "creator-namespace": (
            creator,
            "pid_namespace_inode",
            int(str(creator["pid_namespace_inode"])) + 1,
        ),
        "session-namespace": (
            session,
            "pid_namespace_inode",
            int(str(session["pid_namespace_inode"])) + 1,
        ),
        "session-executable": (
            session,
            "executable_inode",
            int(str(session["executable_inode"])) + 1,
        ),
        "same-host-pid": (session, "host_pid", creator["host_pid"]),
        "init-session-pid": (session, "pid", 1),
        "init-host-pid": (creator, "host_pid", 1),
        "wrong-signal": (removal, "signal", signal.SIGTERM),
        "foreign-killed-creator": (
            fixture_record(removal["creator"]),
            "start",
            999999,
        ),
    }
    deletions = {
        "missing-proof": (expected, "required_hotkeys"),
        "missing-creator-field": (creator, "host_pid"),
        "missing-signal": (removal, "signal"),
        "missing-death": (removal, "creator_absent"),
    }
    if fault in replacements:
        target, key, value = replacements[fault]
        target[key] = value
    elif fault in deletions:
        target, key = deletions[fault]
        target.pop(key)
    app = fixture_record(evidence["consumers"])
    fixture_rows(app["cases"])[-1]["root_phase"] = copy.deepcopy(last)
    if fault in {"none", "absent-container"}:
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)


def corrupt_stale_node(
    *, fault: str, node: dict[str, object], identity: list[object]
) -> None:
    """Keep path/identity faults separate from independently observed kernel death."""
    if fault == "absent":
        node["identity"] = None
    elif fault.startswith("field-"):
        index = int(fault.removeprefix("field-"))
        identity[index] = int(str(identity[index])) + 1
    elif fault == "truncated":
        node["identity"] = identity[:-1]
    elif fault == "boolean":
        identity[0] = bool(identity[0])
    elif fault == "missing":
        node.pop("identity")
    elif fault == "path":
        node["path"] = "/dev/input/event999"


@pytest.mark.parametrize(
    "fault",
    [
        "absent",
        "same",
        *(f"field-{index}" for index in range(6)),
        "truncated",
        "boolean",
        "missing",
        "path",
        "kernel",
        "session",
        "enodev",
        "creator",
        "descriptor",
        "cleanup",
        "late",
        "ordinary-source",
    ],
)
def test_legacy_terminal_stale_node_requires_exact_identity_and_independent_death(
    fault: str,
) -> None:
    """A stale private pathname is not surviving kernel input or unlink proof."""
    evidence, expected = legacy_transport_receipts()
    observation = fixture_record(evidence["root"])
    root = fixture_record(observation["receipt"])
    last = fixture_rows(root["cases"])[-1]
    removal = fixture_record(last["removal"])
    before = fixture_record(removal["kernel_before"])
    after = fixture_record(removal["kernel_after"])
    node = fixture_record(after["node"])
    original_identity = fixture_record(before["node"])["identity"]
    assert isinstance(original_identity, list)
    identity = list(original_identity)
    node["identity"] = identity
    corrupt_stale_node(fault=fault, node=node, identity=identity)
    if fault == "kernel":
        fixture_record(after["sysfs"])["identity"] = copy.deepcopy(
            fixture_record(before["sysfs"])["identity"]
        )
    elif fault == "session":
        observation["terminal_lifecycle"] = {
            "container": "present",
            "state": {"running": True},
        }
    elif fault == "enodev":
        removal["enodev"] = False
    elif fault == "creator":
        removal["creator_absent"] = False
    elif fault == "descriptor":
        removal["creator_descriptors_after"] = copy.deepcopy(
            removal["creator_descriptors_before"]
        )
    elif fault == "cleanup":
        cleanup = fixture_record(fixture_record(evidence["consumers"])["cleanup"])
        cleanup["status"] = "failed"
    elif fault == "late":
        removal["disappeared_monotonic_ns"] = (
            int(str(last["begin_monotonic_ns"])) + 2_000_000_001
        )
    elif fault == "ordinary-source":
        source = fixture_rows(root["cases"])[4]
        source_removal = fixture_record(source["removal"])
        fixture_record(source_removal["kernel_after"])["node"] = copy.deepcopy(
            fixture_record(source_removal["kernel_before"])["node"]
        )
        fixture_rows(fixture_record(evidence["consumers"])["cases"])[4][
            "root_phase"
        ] = copy.deepcopy(source)
    fixture_rows(fixture_record(evidence["consumers"])["cases"])[-1]["root_phase"] = (
        copy.deepcopy(last)
    )
    if fault in {"absent", "same"}:
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize("role", ["creator", "session"])
@pytest.mark.parametrize(
    "field",
    [
        "pid",
        "parent",
        "start",
        "pid_namespace_device",
        "pid_namespace_inode",
        "executable_device",
        "executable_inode",
        "host_pid",
    ],
)
@pytest.mark.parametrize("value", [None, True, 0, -1, "123", 1.5])
def test_legacy_required_role_rejects_every_malformed_process_identity(
    role: str,
    field: str,
    value: object,
) -> None:
    """Host authentication never permits incomplete or coerced proc identities."""
    evidence, expected = legacy_transport_receipts()
    expected["required_hotkeys"] = copy.deepcopy(expected["required_hotkeys"])
    proof = fixture_record(expected["required_hotkeys"])
    fixture_record(proof[role])[field] = value
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault",
    [
        "missing-shutdown",
        "live-worker-namespace",
        "foreign-required-process",
        "missing-held-release",
        "invented-release",
        "continued-command",
        "retained-metadata",
        "foreign-kernel",
    ],
)
def test_legacy_terminal_fault_joins_actual_shutdown_without_waiving_release(
    fault: str,
) -> None:
    """Intent, daemon absence and a zero held-state alone cannot prove delivery."""
    evidence, expected = legacy_transport_receipts()
    observation = fixture_record(evidence["root"])
    receipt = fixture_record(observation["receipt"])
    app = fixture_record(evidence["consumers"])
    last = fixture_rows(app["cases"])[-1]
    if fault == "missing-shutdown":
        observation.pop("terminal_lifecycle")
    elif fault == "live-worker-namespace":
        observation["terminal_lifecycle"] = {
            "container": "present",
            "state": {"running": True},
        }
    elif fault == "foreign-required-process":
        fixture_record(expected["required_hotkeys"])["creator_role"] = (
            "runtime-frontend"
        )
    elif fault == "missing-held-release":
        last["held_release"] = "missing"
    elif fault == "invented-release":
        foreground = fixture_record(fixture_record(last["consumers"])["foreground"])
        foreground["events"] = []
    elif fault == "continued-command":
        app["not_run_cases"] = []
        receipt["status"] = "passed"
    elif fault == "retained-metadata":
        fixture_record(observation["terminal_kernel"])["metadata_absent"] = False
    else:
        fixture_record(observation["terminal_kernel"])["sysname"] = "input999"
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "unexplained",
        "missing",
        "truncated",
        "foreign-display",
        "foreign-child",
        "forced",
        "late-exit",
        "authority",
        "cover",
    ],
)
def test_legacy_terminal_display_loss_requires_independent_pinned_cleanup(
    fault: str,
) -> None:
    """A typed child loss never waives the independent terminal/root joins."""
    evidence, expected = legacy_transport_receipts()
    app = fixture_record(evidence["consumers"])
    last = fixture_rows(app["cases"])[-1]
    exits = fixture_record(app["exits"])
    child = fixture_record(exits["foreground"])
    timing = fixture_record(last["terminal_observation"])
    stopped = int(str(timing["parent_stopped_ns"]))
    child.update(
        returncode=1,
        forced_kill=False,
        begin_ns=stopped + 1,
        end_ns=stopped + 2,
        lifecycle="required-daemon-terminal-display-loss",
        stderr={
            "source": "owned-child-stderr",
            "kind": "xlib-fatal-io",
            "pid": child["pid"],
            "start": child["start"],
            "display": ":0",
            "complete": True,
            "eof": True,
            "overflow": False,
            "read_failed": False,
            "cancelled": False,
            "draining": False,
            "retained_bytes": 120,
        },
    )
    stderr = fixture_record(child["stderr"])
    corruptions: dict[str, tuple[str, object]] = {
        "unexplained": ("kind", "unclassified"),
        "truncated": ("complete", False),
        "foreign-display": ("display", ":9"),
        "foreign-child": ("start", int(str(child["start"])) + 1),
    }
    if fault in corruptions:
        key, value = corruptions[fault]
        stderr[key] = value
    elif fault == "missing":
        child.pop("stderr")
    elif fault == "forced":
        child["forced_kill"] = True
    elif fault == "late-exit":
        child["end_ns"] = stopped + 3_000_000_002
    elif fault == "authority":
        root = fixture_record(evidence["root"])
        fixture_record(root["terminal_kernel"])["metadata_absent"] = False
    elif fault == "cover":
        fixture_record(exits["cover"])["returncode"] = 1
    if fault == "none":
        assert len(validate_native_transport(evidence, expected=expected)) == 8
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)


@pytest.mark.parametrize(
    "fault",
    [
        "missing-terminal-budget",
        "extended-terminal-budget",
        "late-terminal-release",
        "late-terminal-stop",
        "terminal-sample-after-release",
        "terminal-budget-before-root",
        "missing-terminal-consumer",
        "unregistered-terminal-consumer",
    ],
)
def test_legacy_terminal_requires_original_budget_and_registered_consumers(
    fault: str,
) -> None:
    """Retained late or incomplete terminal observations cannot replay as green."""
    evidence, expected = legacy_transport_receipts()
    last = fixture_rows(fixture_record(evidence["consumers"])["cases"])[-1]
    if fault == "missing-terminal-budget":
        last.pop("terminal_observation")
    elif fault == "missing-terminal-consumer":
        last["consumers"] = {}
    elif fault == "unregistered-terminal-consumer":
        fixture_record(last["consumers"])["cover"] = copy.deepcopy(
            fixture_record(last["consumers"])["foreground"]
        )
    else:
        timing = fixture_record(last["terminal_observation"])
        if fault == "extended-terminal-budget":
            timing["deadline_ns"] = int(str(timing["deadline_ns"])) + 1
        elif fault == "late-terminal-release":
            timing["release_observed_ns"] = int(str(timing["deadline_ns"])) + 1
        elif fault == "late-terminal-stop":
            timing["parent_stopped_ns"] = int(str(timing["deadline_ns"])) + 1
        elif fault == "terminal-sample-after-release":
            state = fixture_record(fixture_record(last["consumers"])["foreground"])
            timing["release_observed_ns"] = int(str(state["sampled_ns"])) - 1
        else:
            timing["before_ns"] = 1
    with pytest.raises(NativeError):
        validate_native_transport(evidence, expected=expected)


def assert_legacy_consumer_roles(driver: native.ConsumerDiagnostic) -> None:
    """Retain independent process, backend, role, neutrality and exit assertions."""
    states = transport.object_record(driver.consumer_cases[1]["consumers"])
    first = transport.object_record(states["foreground"])
    second = transport.object_record(states["cover"])
    assert first["pid"] != second["pid"]
    assert first["role"] == "foreground"
    assert second["role"] == "cover"
    assert first["backend_actual"] == second["backend_actual"] == "x11"
    assert first["events"] == []
    assert driver.exits["cover"]


@pytest.mark.parametrize(
    "fault", ["none", "repeat", "duplicate", "background", "action", "focus-return"]
)
def test_two_x11_consumers_keep_independent_focus_action_and_return_ownership(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Exercise two real pinned children with the same SDL backend, never one alias."""
    unused, marker = external_consumer
    unused.close()
    constructor = native.ConsumerProcess
    owner = transport.Probe()
    driver = native.ConsumerDiagnostic(
        owner=owner,
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    observe_credential_operands(monkeypatch, {"CapBnd": "00000000a80425fb"})
    prepared: dict[str, object] = {
        "final": {"devt": 123},
        "worker": {"pid": 25, "start": 2500},
        "admission": [{"fd": 17}],
    }
    driver.consumer_result["prepare"] = prepared
    children: list[native.ConsumerProcess] = []

    def launch(
        backend: str,
        *,
        mode: ProducerMode,
        selection: ImageSelection,
        role: str | None = None,
    ) -> native.ConsumerProcess:
        assert backend == "x11"
        assert role in ("foreground", "cover")
        child = constructor(backend=backend, mode=mode, role=role, selection=selection)
        children.append(child)
        if role == "cover":
            assert child.pin is not None
            marker.with_name("foreground-unfocus-while").write_text(
                json.dumps({"pid": child.pin.pid, "start": child.pin.start}),
                encoding="ascii",
            )
        return child

    def root_phase(value: Mapping[str, object]) -> dict[str, object]:
        name = str(value["operation"])
        began = time.monotonic_ns()
        role = "cover" if name == "normal-x11-active" else "foreground"
        actions: dict[str, object] = {role: ["press", "release"]}
        if name == "normal-x11-active":
            if fault == "background":
                actions["foreground"] = ["press", "release"]
            else:
                marker.with_name("fault").write_text(fault, encoding="ascii")
        marker.write_text(
            json.dumps({"phase": name, "actions": actions}), encoding="ascii"
        )
        return {
            "record": {
                **prepared,
                "name": name,
                "status": "passed",
                "begin_monotonic_ns": began,
                "end_monotonic_ns": time.monotonic_ns(),
                "events": {
                    "shortcut": [[1, 139, 1], [1, 139, 0]],
                    "final": [[1, 57, 1], [1, 57, 0]],
                },
                "active_keys": {"shortcut": [], "final": []},
                "device_removed": {"shortcut": False, "final": False},
            }
        }

    monkeypatch.setattr(native, "ConsumerProcess", launch)
    monkeypatch.setattr(native, "request", root_phase)
    try:
        driver.consumer_phase("normal-native-initial")
        if fault in ("repeat", "duplicate", "background", "action"):
            with pytest.raises(transport.ProbeError):
                driver.consumer_phase("normal-x11-active")
        else:
            driver.consumer_phase("normal-x11-active")
            if fault == "focus-return":
                marker.with_name("foreground-unfocus-while").write_text(
                    json.dumps(
                        {"pid": os.getpid(), "start": process_stat(os.getpid())[1]}
                    ),
                    encoding="ascii",
                )
                with pytest.raises(transport.ProbeError, match="deadline"):
                    driver.consumer_phase("normal-native-return")
            else:
                driver.consumer_phase("normal-native-return")
                assert_legacy_consumer_roles(driver)
    finally:
        for role in list(driver.consumers):
            driver.stop_consumer(role)
        for child in children:
            child.close()


def register_terminal_consumers(
    *, driver: native.ConsumerDiagnostic, marker: Path, fault: str
) -> native.ConsumerProcess:
    """Register real children, including the extra unfocused-consumer controls."""
    child = driver.new_consumer("foreground")
    driver.consumers["foreground"] = child
    if fault.startswith("unfocused-") or fault == "registered-unfocused":
        driver.consumers["cover"] = driver.new_consumer("cover")
        if fault != "unfocused-focus":
            marker.with_name("cover-unfocus-while").write_text(
                json.dumps({"pid": os.getpid(), "start": process_stat(os.getpid())[1]}),
                encoding="ascii",
            )
    return child


def terminal_fixture_actions(
    *, marker: Path, fault: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Drive only the external producer, lease and signal failure boundaries."""
    if fault == "early-stop":
        os.kill(os.getpid(), signal.SIGTERM)
    if fault == "foreign-signal":
        raise InterruptedError
    if fault == "unfocused-held":
        marker.with_name("fault").write_text("stuck", encoding="ascii")
    if fault == "revoked-lease":
        monkeypatch.setenv("GOW_NATIVE_LEASE", str(marker.with_name("revoked")))
    marker.write_text(
        json.dumps(
            {
                "phase": "remove-final",
                "actions": {
                    "foreground": [] if fault == "missing-release" else ["release"],
                    "cover": ["release"] if fault == "unfocused-release" else [],
                },
            }
        ),
        encoding="ascii",
    )


def assert_terminal_consumers(
    driver: native.ConsumerDiagnostic,
    *,
    release: str = "observed",
) -> None:
    """Distinguish complete release proof from an honestly interrupted observation."""
    assert driver.consumer_cases[-1]["held_release"] == release
    if release == "unobserved":
        timing = fixture_record(driver.consumer_cases[-1]["terminal_observation"])
        assert timing["release_observed_ns"] is None
        assert isinstance(timing["parent_stopped_ns"], int)
        return
    assert driver.consumer_result["status"] == "terminal-fault"
    states = transport.object_record(driver.consumer_cases[-1]["consumers"])
    assert set(states) == set(driver.consumers)
    for role, value in states.items():
        state = transport.object_record(value)
        assert state["focused"] is (role == "foreground")
        assert state["space_held"] is False
        if role != "foreground":
            assert state["events"] == []


def assert_terminal_publication(
    driver: native.ConsumerDiagnostic, *, status: str, cleanup_status: str | None
) -> None:
    """Require real consumer and main publication after independent finalization."""
    driver.finish_consumers()
    assert driver.owner.publish()
    output = driver.output
    assert output is not None
    path = output.parent / "native-transport-consumers.json"
    report = transport.object_record(json.loads(path.read_text()))
    assert report["status"] == status
    if cleanup_status is not None:
        assert transport.object_record(report["cleanup"])["status"] == cleanup_status
    main = transport.object_record(json.loads(output.read_text()))
    assert transport.object_record(main["native_transport"])["status"] == status


def assert_terminal_stderr(
    *,
    driver: native.ConsumerDiagnostic,
    marker: Path,
    creator: Mapping[str, object],
    fault: str,
) -> None:
    """Assert exact private output without obscuring the terminal lifecycle test."""
    if fault in ("terminal-truncated", "terminal-ambiguous"):
        stderr = fixture_record(fixture_record(driver.exits["foreground"])["stderr"])
        private = marker.parent / str(stderr["private_path"])
        expected_bytes = (
            b'XIO:  fatal IO error 0 (Success) on X server ":0"\n'
            b"      after 8 requests (8 known processed) with 0 events remaining.\n"
        )
        expected_bytes = (
            expected_bytes[:-1]
            if fault == "terminal-truncated"
            else expected_bytes + b"unrelated consumer exception\n"
        )
        assert private.read_bytes() == expected_bytes
        assert private.stat().st_mode & 0o777 == 0o600
        assert stderr["pid"] == creator["pid"]
        assert stderr["start"] == creator["start"]
        assert stderr["expected_display"] == ":0"
        assert stderr["kind"] == "unclassified"
        assert stderr["complete"] is True
        assert stderr["overflow"] is False
    if fault == "terminal-bounded":
        stderr = fixture_record(fixture_record(driver.exits["foreground"])["stderr"])
        private = marker.parent / str(stderr["private_path"])
        assert private.read_bytes() == b"x" * native.MAX_CONSUMER_STDERR_BYTES
        assert private.stat().st_mode & 0o777 == 0o600
        assert stderr["private_bytes"] == 65536
        assert stderr["private_truncated"] is True
        assert stderr["complete"] is True
        assert stderr["kind"] == "unclassified"


def terminal_shutdown_controls(
    *,
    driver: native.ConsumerDiagnostic,
    marker: Path,
    fault: str,
    monkeypatch: pytest.MonkeyPatch,
    finished: threading.Event,
) -> tuple[threading.Thread, Callable[[Mapping[str, object]], dict[str, object]]]:
    """Arm the same bounded parent stop and root response around a real child."""
    prepared = fixture_record(driver.consumer_result["prepare"])
    final = fixture_record(prepared["final"])
    worker = fixture_record(prepared["worker"])
    creator = fixture_record(final["creator"])

    def stop_parent() -> None:
        deadline = time.monotonic() + 2
        while not finished.wait(0.001) and time.monotonic() < deadline:
            if driver.consumer_cases and (
                driver.consumer_cases[-1].get("held_release") == "observed"
                or fault == "missing-release"
            ):
                os.kill(os.getpid(), signal.SIGTERM)
                return

    stopper = threading.Thread(target=stop_parent)

    def terminal_root(_request: Mapping[str, object]) -> dict[str, object]:
        began = time.monotonic_ns()
        terminal_fixture_actions(marker=marker, fault=fault, monkeypatch=monkeypatch)
        stopper.start()
        return {
            "status": "refused" if fault == "refused-root" else "terminal-fault",
            "record": {
                "name": "remove-final",
                "final": final,
                "worker": worker,
                "removal": {
                    "creator": creator,
                    "signal": signal.SIGKILL,
                    "lifecycle": "required-daemon-terminal-fault",
                },
                "status": "terminal-fault",
                "begin_monotonic_ns": began,
                "end_monotonic_ns": time.monotonic_ns(),
            },
        }

    return stopper, terminal_root


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "terminal-xio",
        "terminal-retained-crlf",
        "terminal-unexplained",
        "terminal-truncated",
        "terminal-ambiguous",
        "terminal-foreign-display",
        "terminal-overflow",
        "terminal-bounded",
        "terminal-forced",
        "revoked-lease",
        "early-stop",
        "missing-release",
        "refused-root",
        "foreign-signal",
        "registered-unfocused",
        "unfocused-release",
        "unfocused-held",
        "unfocused-focus",
    ],
)
def test_legacy_terminal_consumer_retains_release_or_truthful_shutdown(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Real child-channel events and SIGTERM exercise the armed shutdown seam."""
    unused, marker = external_consumer
    unused.close()
    if fault.startswith("terminal-"):
        marker.with_name("terminal-exit").write_text(
            fault.removeprefix("terminal-"), encoding="ascii"
        )
        monkeypatch.setenv("DISPLAY", ":0")
    owner = transport.Probe()
    owner.output = marker.parent / "transport-probe.json"
    driver = native.ConsumerDiagnostic(
        owner=owner,
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    child = register_terminal_consumers(driver=driver, marker=marker, fault=fault)
    child.snapshot()
    assert child.pin is not None
    creator = {"pid": child.pin.pid, "start": child.pin.start}
    final = {"creator": creator}
    worker = dict(creator)
    driver.consumer_result["prepare"] = {"final": final, "worker": worker}
    old_handler = signal.getsignal(signal.SIGTERM)
    finished = threading.Event()

    stopper, terminal_root = terminal_shutdown_controls(
        driver=driver,
        marker=marker,
        fault=fault,
        monkeypatch=monkeypatch,
        finished=finished,
    )

    monkeypatch.setattr(native, "request", terminal_root)
    try:
        positive = fault in (
            "none",
            "terminal-xio",
            "terminal-retained-crlf",
            "revoked-lease",
            "registered-unfocused",
            "early-stop",
            "missing-release",
        )
        if positive or fault.startswith("terminal-"):
            driver.legacy_terminal_phase()
            assert_terminal_consumers(
                driver,
                release=(
                    "unobserved"
                    if fault in ("early-stop", "missing-release")
                    else "observed"
                ),
            )
            assert_terminal_publication(
                driver,
                status="terminal-fault" if positive else "failed",
                cleanup_status="passed" if positive else "failed",
            )
            assert_terminal_stderr(
                driver=driver, marker=marker, creator=creator, fault=fault
            )
        else:
            if fault == "foreign-signal":
                with pytest.raises(InterruptedError):
                    driver.legacy_terminal_phase()
            else:
                try:
                    driver.legacy_terminal_phase()
                except (OSError, RuntimeError):
                    pass
                else:
                    pytest.fail("Invalid terminal consumer transcript was accepted")
            assert driver.consumer_cases[-1]["status"] == "failed"
            assert_terminal_publication(
                driver, status="failed", cleanup_status="passed"
            )
            assert driver.consumer_cases[-1]["held_release"] == "unobserved"
            assert all(
                fixture_record(exit_record)["forced_kill"] is False
                and fixture_record(exit_record)["returncode"] == 0
                for exit_record in driver.exits.values()
            )
        assert signal.getsignal(signal.SIGTERM) is old_handler
        assert driver.diagnostic_finished is True
    finally:
        finished.set()
        if stopper.ident is not None:
            stopper.join(2)
        for child in driver.consumers.values():
            child.close()


@pytest.mark.parametrize(("backend", "role"), [("wayland", None), ("x11", "cover")])
def test_normal_consumer_rejects_typed_xio_outside_legacy_terminal(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
    role: str | None,
) -> None:
    """Typed display loss does not relax native or normal cover exit-zero."""
    unused, marker = external_consumer
    unused.close()
    marker.with_name("terminal-exit").write_text("all-xio", encoding="ascii")
    monkeypatch.setenv("DISPLAY", ":0")
    driver = native.ConsumerDiagnostic(
        owner=transport.Probe(),
        mode=unused.mode,
        backend=backend,
        selection=profile_selection(
            "batocera-v43.1-generic" if backend == "x11" else "batocera-v44-v3"
        ),
    )
    child = native.ConsumerProcess(
        backend=backend, mode=unused.mode, selection=driver.selection, role=role
    )
    key = role or backend
    driver.consumers[key] = child
    try:
        child.snapshot()
        with pytest.raises(transport.ProbeError, match="exit/reap"):
            driver.stop_consumer(key)
        assert transport.object_record(driver.exits[key])["returncode"] == 1
    finally:
        child.close()


def test_consumer_finalization_publishes_authority_cleanup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed authority release remains durable even after child teardown."""
    owner = transport.Probe()
    owner.output = tmp_path / "transport-probe.json"
    driver = native.ConsumerDiagnostic(
        owner=owner,
        mode=ProducerMode(width=320, height=240, refresh=60),
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    driver.diagnostic_prepared = True
    driver.consumer_result["status"] = "terminal-fault"

    def refused(_request: Mapping[str, object]) -> dict[str, object]:
        message = "owned authority cleanup failed"
        raise OSError(message)

    monkeypatch.setattr(native, "request", refused)
    driver.finish_consumers()
    assert owner.publish()
    report = json.loads((tmp_path / "native-transport-consumers.json").read_text())
    assert report["status"] == "failed"
    assert report["cleanup"]["errors"] == ["owned authority cleanup failed"]


@pytest.mark.parametrize("fault", ["none", "late-release", "late-parent-stop"])
def test_legacy_terminal_deadline_rejects_late_positive_and_late_parent_stop(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Control elapsed IPC time while retaining real child bytes and SIGTERM."""
    unused, marker = external_consumer
    unused.close()
    driver = native.ConsumerDiagnostic(
        owner=transport.Probe(),
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    child = driver.new_consumer("foreground")
    driver.consumers["foreground"] = child
    assert child.pin is not None
    creator = {"pid": child.pin.pid, "start": child.pin.start}
    final = {"creator": creator}
    driver.consumer_result["prepare"] = {"final": final, "worker": creator}
    started = time.monotonic_ns()
    elapsed = 0
    sent = False
    snapshot = child.snapshot
    timeouts: list[float] = []

    def now() -> int:
        nonlocal sent, elapsed
        if (
            driver.consumer_cases
            and driver.consumer_cases[-1].get("held_release") == "observed"
            and not sent
        ):
            sent = True
            elapsed = 1_950_000_000 if fault == "none" else 2_000_000_001
            os.kill(os.getpid(), signal.SIGTERM)
        return started + elapsed

    def observe(
        *, timeout: float = 1, deadline_ns: int | None = None
    ) -> dict[str, object]:
        nonlocal elapsed
        timeouts.append(timeout)
        state = snapshot(timeout=timeout, deadline_ns=deadline_ns)
        elapsed = 2_000_000_001 if fault == "late-release" else 1_900_000_000
        return state

    def root_phase(_request: Mapping[str, object]) -> dict[str, object]:
        marker.write_text(
            json.dumps(
                {"phase": "remove-final", "actions": {"foreground": ["release"]}}
            ),
            encoding="ascii",
        )
        return {
            "status": "terminal-fault",
            "record": {
                "name": "remove-final",
                "final": final,
                "worker": creator,
                "removal": {
                    "creator": creator,
                    "signal": signal.SIGKILL,
                    "lifecycle": "required-daemon-terminal-fault",
                },
                "status": "terminal-fault",
                "begin_monotonic_ns": started,
                "end_monotonic_ns": started,
            },
        }

    old_handler = signal.getsignal(signal.SIGTERM)
    monkeypatch.setattr(native, "request", root_phase)
    monkeypatch.setattr(child, "snapshot", observe)
    monkeypatch.setattr(
        native,
        "time",
        SimpleNamespace(
            monotonic_ns=now,
            monotonic=lambda: now() / 1_000_000_000,
            sleep=time.sleep,
        ),
    )
    try:
        if fault == "none":
            driver.legacy_terminal_phase()
            assert driver.consumer_result["status"] == "terminal-fault"
        else:
            with pytest.raises(transport.ProbeError, match="deadline"):
                driver.legacy_terminal_phase()
            assert driver.consumer_result["status"] == "failed"
            assert driver.consumer_cases[-1]["status"] == "failed"
        row = driver.consumer_cases[-1]
        assert row["held_release"] == (
            "unobserved" if fault == "late-release" else "observed"
        )
        assert timeouts
        assert all(0 < value <= 2 for value in timeouts)
        assert signal.getsignal(signal.SIGTERM) is old_handler
    finally:
        child.close()


@pytest.mark.parametrize(
    "fault",
    ["none", "changed-root", "changed-consumer", "missing-consumer", "public-consumer"],
)
def test_legacy_transport_replay_reads_exact_private_root_and_consumer_bytes(
    tmp_path: Path,
    fault: str,
) -> None:
    """Replayed green summaries cannot hide replacement or absent private receipts."""
    row = legacy_receiver_row()
    evidence = fixture_record(row["native_transport"])
    root = fixture_record(evidence["root"])
    root_path = tmp_path / str(root["raw_path"])
    consumer_path = tmp_path / "receivers-native-transport-consumers-raw.json"
    root_path.write_bytes(json.dumps(root["receipt"]).encode())
    consumer_path.write_bytes(json.dumps(evidence["consumers"]).encode())
    root_path.chmod(0o600)
    consumer_path.chmod(0o600)
    if fault == "changed-root":
        root_path.write_bytes(b"{}")
    elif fault == "changed-consumer":
        consumer_path.write_bytes(b"{}")
    elif fault == "missing-consumer":
        consumer_path.unlink()
    elif fault == "public-consumer":
        consumer_path.chmod(0o644)
    report: dict[str, object] = {
        **profile_selection("batocera-v43.1-generic").record(),
        "cases": [sanitize(row)],
    }
    if fault == "none":
        validate_retained_transport(tmp_path / "report.json", report)
    else:
        with pytest.raises((NativeError, OSError)):
            validate_retained_transport(tmp_path / "report.json", report)


def serve_terminal_socket(
    driver: native.ConsumerDiagnostic,
    server: socket.socket,
    *,
    marker: Path,
    ordering: str,
    finished: threading.Event,
) -> None:
    """Order real socket closure/replies against actual process-directed SIGTERM."""
    assert stock_shortcut_service.packet(server)["operation"] == "remove-final"
    began = time.monotonic_ns()
    if ordering.startswith("pre-reply"):
        os.kill(os.getpid(), signal.SIGTERM)
        while not finished.wait(0.001):
            row = driver.consumer_cases[-1]
            timing = fixture_record(row.get("terminal_observation", {}))
            if timing.get("parent_stopped_ns") is not None:
                break
    if ordering == "pre-reply-eof":
        server.close()
        return
    marker.write_text(
        json.dumps(
            {
                "phase": "remove-final",
                "actions": {
                    "foreground": ["release"] if ordering == "post-release" else [],
                },
            }
        ),
        encoding="ascii",
    )
    prepared = fixture_record(driver.consumer_result["prepare"])
    final = fixture_record(prepared["final"])
    stock_shortcut_service.send_packet(
        server,
        {
            "status": "terminal-fault",
            "record": {
                "name": "remove-final",
                "status": "terminal-fault",
                "final": final,
                "worker": prepared["worker"],
                "begin_monotonic_ns": began,
                "end_monotonic_ns": time.monotonic_ns(),
                "removal": {
                    "creator": final["creator"],
                    "signal": signal.SIGKILL,
                    "lifecycle": "required-daemon-terminal-fault",
                },
            },
        },
    )
    if ordering != "pre-reply":
        while not finished.wait(0.001):
            row = driver.consumer_cases[-1]
            if (
                row.get("held_release") == "observed"
                if ordering == "post-release"
                else "root_phase" in row
            ):
                os.kill(os.getpid(), signal.SIGTERM)
                break


def assert_terminal_signal_order(
    driver: native.ConsumerDiagnostic,
    timeline: Mapping[str, int],
    ordering: str,
) -> None:
    """Compare the actual signal receipt with peer/socket/consumer observations."""
    row = driver.consumer_cases[-1]
    timing = fixture_record(row["terminal_observation"])
    stop = int(str(timing["parent_stopped_ns"]))
    assert driver.consumer_result["status"] == "terminal-fault"
    assert row["held_release"] == (
        "observed" if ordering == "post-release" else "unobserved"
    )
    assert stop <= int(str(timing["deadline_ns"]))
    if ordering == "pre-reply-eof":
        assert "root_phase" not in row
        assert row["root_reply_error"]
        assert row["consumers"] == {}
    elif ordering == "pre-reply":
        sent = fixture_record(row["root_phase"])["end_monotonic_ns"]
        assert stop < int(str(sent)) <= timeline["reply_received"]
        assert row["consumers"] == {}
    elif ordering == "post-reply":
        assert timeline["reply_received"] <= stop
        assert timing["release_observed_ns"] is None
    else:
        assert int(str(timing["release_observed_ns"])) <= stop


@pytest.mark.parametrize("exit_mode", ["normal", "xio", "forced", "unexplained"])
@pytest.mark.parametrize(
    "ordering", ["pre-reply", "pre-reply-eof", "post-reply", "post-release"]
)
def test_legacy_terminal_signal_keeps_real_socket_reply_without_late_release(
    external_consumer: tuple[native.ConsumerProcess, Path],
    monkeypatch: pytest.MonkeyPatch,
    ordering: str,
    exit_mode: str,
) -> None:
    """Retain actual signal/reply ordering without reading a stopped display."""
    unused, marker = external_consumer
    unused.close()
    owner = transport.Probe()
    owner.output = marker.parent / "transport-probe.json"
    monkeypatch.setenv("DISPLAY", ":0")
    if exit_mode != "normal":
        marker.with_name("terminal-exit").write_text(exit_mode, encoding="ascii")
    driver = native.ConsumerDiagnostic(
        owner=owner,
        mode=unused.mode,
        backend="x11",
        selection=profile_selection("batocera-v43.1-generic"),
    )
    child = driver.new_consumer("foreground")
    driver.consumers["foreground"] = child
    child.snapshot()
    assert child.pin is not None
    creator = {"pid": child.pin.pid, "start": child.pin.start}
    final = {"creator": creator}
    driver.consumer_result["prepare"] = {"final": final, "worker": creator}
    client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    client.settimeout(3)
    server.settimeout(3)
    finished = threading.Event()
    timeline: dict[str, int] = {}

    def exchange(value: Mapping[str, object]) -> dict[str, object]:
        stock_shortcut_service.send_packet(client, value)
        result = stock_shortcut_service.packet(client)
        timeline["reply_received"] = time.monotonic_ns()
        return result

    actor = threading.Thread(
        target=partial(
            serve_terminal_socket,
            driver=driver,
            server=server,
            marker=marker,
            ordering=ordering,
            finished=finished,
        )
    )
    monkeypatch.setattr(native, "request", exchange)
    actor.start()
    try:
        driver.legacy_terminal_phase()
        assert_terminal_signal_order(
            driver=driver, timeline=timeline, ordering=ordering
        )
        assert_terminal_publication(
            driver,
            status="failed"
            if exit_mode in ("forced", "unexplained")
            else "terminal-fault",
            cleanup_status="failed"
            if exit_mode in ("forced", "unexplained")
            else "passed",
        )
    finally:
        finished.set()
        actor.join(3)
        client.close()
        server.close()
        child.close()


@pytest.mark.parametrize("partial_reply", [False, True])
@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "missing-stop",
        "late-stop",
        "late-close",
        "forced-close",
        "foreign-child",
        "foreign-creator",
        "missing-death",
        "surviving-device",
        "metadata",
        "authority-cleanup",
        "missing-root",
        "invented-release",
        "late-sample",
    ],
)
def test_public_legacy_shutdown_requires_independent_root_and_bounded_owned_cleanup(
    damage: str,
    *,
    partial_reply: bool,
) -> None:
    """An unobserved release changes no creator, withdrawal or cleanup authority."""
    evidence, expected = legacy_transport_receipts()
    app = fixture_record(evidence["consumers"])
    last = fixture_rows(app["cases"])[-1]
    observation = fixture_record(evidence["root"])
    root = fixture_rows(fixture_record(observation["receipt"])["cases"])[-1]
    timing = fixture_record(last["terminal_observation"])
    last.update(held_release="unobserved", consumers={})
    timing["release_observed_ns"] = None
    if partial_reply:
        last.pop("root_phase")
        last["root_reply_error"] = "peer closed during ordinary shutdown"
    child = fixture_record(fixture_record(app["exits"])["foreground"])
    changes: dict[str, tuple[dict[str, object], str, object]] = {
        "late-stop": (timing, "parent_stopped_ns", int(str(timing["deadline_ns"])) + 1),
        "late-close": (child, "end_ns", int(str(child["begin_ns"])) + 3_000_000_001),
        "forced-close": (child, "forced_kill", True),
        "foreign-child": (child, "start", 123456),
        "foreign-creator": (fixture_record(root["removal"]), "creator", {}),
        "missing-death": (fixture_record(root["removal"]), "creator_absent", False),
        "surviving-device": (
            fixture_record(observation["terminal_kernel"]),
            "sysfs_absent",
            False,
        ),
        "metadata": (
            fixture_record(observation["terminal_kernel"]),
            "metadata_absent",
            False,
        ),
        "authority-cleanup": (fixture_record(app["cleanup"]), "status", "failed"),
        "invented-release": (
            timing,
            "release_observed_ns",
            timing["parent_stopped_ns"],
        ),
    }
    if damage in changes:
        target, key, value = changes[damage]
        target[key] = value
    elif damage == "missing-stop":
        timing["parent_stopped_ns"] = None
    elif damage == "missing-root":
        fixture_record(observation["receipt"])["cases"] = []
    elif damage == "late-sample":
        original, _unused = legacy_transport_receipts()
        state = fixture_record(
            fixture_record(
                fixture_rows(fixture_record(original["consumers"])["cases"])[-1][
                    "consumers"
                ]
            )["foreground"]
        )
        state["sampled_ns"] = int(str(timing["parent_stopped_ns"])) + 1
        last["consumers"] = {"foreground": state}
    if not partial_reply:
        last["root_phase"] = copy.deepcopy(root)
    if damage == "none":
        checked = validate_native_transport(evidence, expected=expected)
        assert [item.get("held_release") for item in checked[-2:]] == [
            "unobserved",
            "unobserved",
        ]
    else:
        with pytest.raises(NativeError):
            validate_native_transport(evidence, expected=expected)
