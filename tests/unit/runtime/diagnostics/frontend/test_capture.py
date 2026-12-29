"""Preserve native frontend capture contracts."""

import io
import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from PIL import Image

from batocera_gow.runtime.diagnostics.frontend.native_capture import (
    active_frontend,
    capture_native,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.admission import DiagnosticError


@pytest.mark.parametrize(
    ("output", "error", "code", "accepted"),
    [
        ("emulationstation: Batocera\n", "", 0, True),
        ("", "", 0, False),
        ("retroarch: RetroArch\n", "", 0, False),
        ("emulationstation: Batocera\nemulationstation: duplicate\n", "", 0, False),
        ("emulationstation: Batocera\n", "backend unavailable", 0, False),
        ("emulationstation: Batocera\n", "", 1, False),
    ],
)
def test_active_frontend_requires_one_real_matching_result(
    monkeypatch: pytest.MonkeyPatch,
    output: str,
    error: str,
    code: int,
    *,
    accepted: bool,
) -> None:
    """A masked command success, wrong app or duplicate cannot establish focus."""

    def tool(
        args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        assert args[0] == "/usr/bin/wlrctl"
        return subprocess.CompletedProcess(args, code, output, error)

    monkeypatch.setattr(subprocess, "run", tool)
    assert active_frontend() is accepted


@pytest.mark.parametrize(
    "fault", ["none", "geometry", "png-size", "png-header", "outputs"]
)
def test_capture_checks_actual_output_and_png_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Only matching actual output and decoded fixture pixels can be published."""
    mode = ProducerMode(width=64, height=32, refresh=120)
    image = io.BytesIO()
    Image.new("RGB", (32 if fault == "png-size" else 64, 32), "green").save(
        image, format="PNG"
    )
    pixels = image.getvalue() if fault != "png-header" else b"not a png"
    state = [
        {
            "name": "WL-1",
            "enabled": True,
            "modes": [
                {
                    "width": 32 if fault == "geometry" else 64,
                    "height": 32,
                    "refresh": 0,
                    "current": True,
                }
            ],
        }
    ]

    def tool(
        args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        if args[0] == "/usr/bin/wlr-randr":
            return subprocess.CompletedProcess(
                args, 0, json.dumps([] if fault == "outputs" else state), ""
            )
        assert list(args) == ["/usr/bin/grim", "-o", "WL-1", "-"]
        return subprocess.CompletedProcess(args, 0, pixels, b"")

    monkeypatch.setattr(subprocess, "run", tool)
    destination = tmp_path / "capture.png"
    if fault != "none":
        with pytest.raises(DiagnosticError):
            capture_native(destination, mode)
        assert not destination.exists()
        return
    receipt = capture_native(destination, mode)
    assert destination.read_bytes() == pixels
    assert destination.stat().st_mode & 0o777 == 0o600
    assert receipt["width"] == 64
    assert receipt["height"] == 32
    assert receipt["producer_refresh"] == 120
    assert receipt["native_refresh"] == 0
    assert receipt["visual_review"] == "pending"
