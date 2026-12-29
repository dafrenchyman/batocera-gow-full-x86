"""Test capture."""

from pathlib import (
    Path,
)

import pytest
from PIL import (
    Image,
)

from batocera_gow.runtime.diagnostics.emulators import pixels as diagnostic_pixels
from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    BlankCheckpointError,
)

from .global_patches import patch_original_global


@pytest.mark.parametrize(
    ("scenario", "expected"),
    [
        ("small-width", False),
        ("small-height", False),
        ("blank", False),
        ("border-only", False),
        ("bezel-only", False),
        ("dark-playfield", True),
        ("static-center", True),
        ("many-colors", True),
    ],
)
def test_render_evidence_requires_sufficient_nonblank_center_pixels(
    tmp_path: Path, scenario: str, *, expected: bool
) -> None:
    """A static image can qualify, but a border or undersized preview cannot."""
    size = {
        "small-width": (255, 224),
        "small-height": (256, 223),
    }.get(scenario, (256, 224))
    image = Image.new("RGB", size, "black")
    try:
        if scenario == "border-only":
            image.paste("white", (0, 0, size[0], 1))
            image.paste("white", (0, 0, 1, size[1]))
        elif scenario == "bezel-only":
            image.paste("yellow", (0, 0, 44, size[1]))
            image.paste("yellow", (212, 0, size[0], size[1]))
            image.paste("white", (0, 0, size[0], 18))
            image.paste("white", (0, 210, size[0], size[1]))
        elif scenario == "dark-playfield":
            # A static score and terrain leave the middle of the playfield black.
            image.paste("red", (108, 24, 120, 30))
            image.paste("orange", (62, 191, 194, 206))
        elif scenario != "blank":
            image.paste("white", (100, 90, 120, 110))
        if scenario == "many-colors":
            for offset in range(24):
                image.putpixel((110 + offset, 100), (offset, 30, 60))
        path = tmp_path / "capture.png"
        image.save(path)
    finally:
        image.close()
    before = path.read_bytes()
    assert diagnostic_pixels.rendered_content(path) is expected
    assert diagnostic_pixels.rendered_content(path) is expected
    assert path.read_bytes() == before


@pytest.mark.parametrize("blank", [False, True])
def test_exit_checkpoint_publishes_only_nonblank_capture_and_caches_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, blank: bool
) -> None:
    """A failed pixel barrier is not cached or counted as successful evidence."""
    captures: list[Path] = []

    def capture(path: Path) -> dict[str, object]:
        captures.append(path)
        with (
            Image.new("RGB", (256, 224), "black") as image,
            path.open("xb") as stream,
        ):
            if not blank or len(captures) > 1:
                image.paste("white", (100, 90, 120, 110))
            image.save(stream, format="PNG")
        return {
            "path": path.name,
        }

    patch_original_global(
        monkeypatch=monkeypatch, name="capture_checkpoint", value=capture
    )
    probe = diagnostic_probe.EmulatorProbe(tmp_path)
    if blank:
        with pytest.raises(BlankCheckpointError, match="output became blank"):
            probe.capture.checkpoint("emulator-before-exit")
        assert probe.captures == {}
    observed = probe.capture.checkpoint("emulator-before-exit")
    assert probe.capture.checkpoint("emulator-before-exit") == observed
    assert len(captures) == (2 if blank else 1)
    assert observed["path"] == "emulator-before-exit.png"
    assert probe.captures == {"emulator-before-exit": observed}
    assert probe.result["status"] == "failed"
