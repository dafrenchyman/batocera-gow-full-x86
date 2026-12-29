"""The live renderer route comes from complete private stock marker bytes."""

import os
from contextlib import closing
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.selection import ImageSelection


@pytest.mark.parametrize(
    ("markers", "expected"),
    [
        (b'[INFO] [GLCore] Found GL context: "gl_sdl".\n', "gl_sdl"),
        (b'[INFO] [GL] Found GL context: "wayland".\n', "wayland"),
        (
            b'[GL] Found GL context: "gl_sdl"\n[GLCore] Found GL context: "gl_sdl"\n',
            "gl_sdl",
        ),
        (b"[INFO] renderer has no context marker\n", None),
        (b'[GLCore] Found GL context: "foreign"\n', "refused"),
        (
            b'[GL] Found GL context: "gl_sdl"\n[GLCore] Found GL context: "wayland"\n',
            "refused",
        ),
    ],
)
def test_live_gl_route_uses_real_stock_marker_bytes(
    tmp_path: Path, markers: bytes, expected: str | None
) -> None:
    """Actual pipe bytes, not desired configuration, select one supported route."""
    reader, writer = os.pipe()
    try:
        assert os.write(writer, markers) == len(markers)
    finally:
        os.close(writer)
    with os.fdopen(reader, "rb") as stream, closing(PrivateOutput(stream)) as output:
        assert output.read_complete(timeout=1) == markers
        probe = EmulatorProbe(
            directory=tmp_path,
            case="mrboom-mrboom",
            image_selection=ImageSelection("44", "v3", "stock-labwc"),
        )
        probe.launcher_output = output
        if expected == "refused":
            with pytest.raises(ProbeError):
                probe.display.live_gl_context()
        else:
            assert probe.display.live_gl_context() == expected
