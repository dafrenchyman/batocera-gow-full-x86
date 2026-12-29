"""Preserve actual frame submission, readback and static-window lifetimes."""

import ctypes
import socket
import threading
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    sdl_consumer as consumer,
)
from batocera_gow.runtime.input.admission import DiagnosticError
from tests.integration.local.runtime.diagnostics.input.receiver.sdl_fixtures import (
    SDLLibrary,
)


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
        receipt = input_shortcut_protocol.packet(parent)
    assert receipt["status"] == "failed"
    assert receipt["frames_submitted"] == library.swaps == 0
    if fault == "software":
        assert evidence.object_record(receipt["gl"])["renderer"] == "SwiftShader"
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
    send = input_shortcut_protocol.send_packet

    def publish(channel: socket.socket, value: Mapping[str, object]) -> None:
        assert value["status"] == "ready"
        assert value["frames_submitted"] == library.swaps == 1
        send(channel, value)
        observed.stop(15, None)

    monkeypatch.setattr(consumer, "send_packet", publish)
    parent, channel = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with parent, channel:
        input_shortcut_protocol.send_packet(parent, {"command": "snapshot"})
        assert observed.run(channel) == 0
        receipt = input_shortcut_protocol.packet(parent)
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
        input_shortcut_protocol.send_packet(parent, {"command": "snapshot"})
        running = executor.submit(observed.run, channel)
        try:
            first = input_shortcut_protocol.packet(parent)
            assert first["status"] == "ready"
            assert first["frames_submitted"] == 1
            library.focused = False
            input_shortcut_protocol.send_packet(parent, {"command": "snapshot"})
            second = input_shortcut_protocol.packet(parent)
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
        receipt = input_shortcut_protocol.packet(parent)
    assert receipt["status"] == "failed"
    assert "deadline expired" in str(receipt["error"])
    assert receipt["frames_submitted"] == library.swaps == 1
    assert len(library.reads) == 1
