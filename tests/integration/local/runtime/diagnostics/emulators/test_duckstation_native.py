"""Test duckstation native."""

import json
import shutil
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS


@pytest.mark.parametrize(
    ("renderer", "mode", "accepted"),
    [
        ("OpenGL", "normal", True),
        ("Vulkan", "normal", True),
        ("OpenGL", "missing-visual", False),
        ("Vulkan", "vulkan-visual", False),
        ("OpenGL", "duplicate-visual", False),
        ("OpenGL", "bad-visual", False),
        ("OpenGL", "extra-arg", False),
    ],
)
def test_native_pin_waits_for_stock_elf_and_keeps_exact_qt_argument_gate(
    tmp_path: Path,
    renderer: str,
    mode: str,
    *,
    accepted: bool,
) -> None:
    """Wait through wrapper exec and accept only the selected stock Qt argument set."""
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("Native identity control requires a host C compiler")
    executable = tmp_path / "duckstation-qt"
    source = tmp_path / "consumer.c"
    source.write_text(
        "#include <stdio.h>\n#include <unistd.h>\n"
        'int main(void) { puts("elf"); fflush(stdout); char c; '
        "return read(0, &c, 1) < 0; }\n",
        encoding="utf-8",
    )
    subprocess.run(  # noqa: S603  # Resolved host compiler; owned synthetic source.
        [compiler, str(source), "-o", str(executable)],
        check=True,
        capture_output=True,
        timeout=10,
    )
    wrapper = tmp_path / "wrapper" / "duckstation-qt"
    wrapper.parent.mkdir()
    shutil.copyfile(
        Path(__file__).parent / "executable_fixtures/consumer_interpreter_wrapper.py",
        wrapper,
    )
    wrapper.chmod(0o755)
    completed = subprocess.run(  # noqa: S603  # Fixed observer; owned compiled ELF.
        [
            sys.executable,
            "-I",
            str(HELPERS / "pin_wrapper.py"),
            str(executable),
            str(wrapper),
            renderer,
            mode,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    assert record(json.loads(completed.stdout))["pinned"] is accepted


@pytest.mark.parametrize("renderer", ["OpenGL", "Vulkan"])
@pytest.mark.parametrize(
    "mode", ["normal", "unopened", "wrong-selected", "wrong-active", "symlink"]
)
def test_native_renderer_observation_requires_generated_mode_and_pinned_open_log(
    tmp_path: Path,
    renderer: str,
    mode: str,
) -> None:
    """Bind renderer evidence to generated settings and the emulator's open log."""
    other = "OpenGL" if renderer == "Vulkan" else "Vulkan"
    selected = other if mode == "wrong-selected" else renderer
    active = other if mode == "wrong-active" else renderer
    (tmp_path / "settings.ini").write_text(
        "[GPU]\nRenderer=" + selected + "\n", encoding="utf-8"
    )
    log = "[    0.0100] I/Host: Trying to create a " + active + " GPU device...\n"
    if active == "OpenGL":
        log += "[    0.0200] I/OpenGLContext: Created an OpenGL context\n"
    log += "[    0.0300] I/GPU_HW: Created HW framebuffer of 1024x512\n"
    log += "[    0.0400] I/System: private-media-marker-and-path\n"
    (tmp_path / "other.log").write_text(log, encoding="utf-8")
    if mode == "symlink":
        (tmp_path / "duckstation.log").symlink_to(tmp_path / "other.log")
    else:
        (tmp_path / "duckstation.log").write_text(log, encoding="utf-8")
    completed = subprocess.run(  # noqa: S603  # Fixed observer; owned log/settings.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_renderer.py"),
            str(tmp_path),
            mode,
            renderer,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    observed = record(json.loads(completed.stdout))
    assert observed["passed"] is (mode == "normal")
    assert "private-media-marker" not in json.dumps(observed)
    if mode == "normal":
        assert observed["empty_alive"] is True
        assert record(observed["renderer"])["active"] == renderer
