"""Test duckstation startup roles."""

import json
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from .duckstation_diagnostic_fixtures import (
    DUCKSTATION_GPU_DEVICE_FAILURE,
    DUCKSTATION_QT_DISPLAY_FAILURE,
    DUCKSTATION_RENDERER_FAILURE,
    DUCKSTATION_SBI_WARNING,
    DUCKSTATION_STDERR_HEADER,
    duckstation_startup_observation,
)
from .media_resources import HELPERS


@pytest.mark.parametrize(
    ("line", "role"),
    [
        (
            DUCKSTATION_QT_DISPLAY_FAILURE,
            "qt-xcb-display-connect-failed",
        ),
        (
            (
                b"qt.qpa.plugin: Could not load the Qt platform plugin "
                b'"private_plugin" '
                b'in "/private_plugin_path" even though it was found.\n'
            ),
            "qt-platform-plugin-load-failed",
        ),
        (
            (
                b"This application failed to start because no Qt platform plugin "
                b"could be initialized. Reinstalling the application may fix "
                b"this problem.\n"
            ),
            "qt-platform-initialization-failed",
        ),
        (
            DUCKSTATION_RENDERER_FAILURE,
            "duckstation-software-renderer-create-failed",
        ),
        (
            (
                b"\x1b[1;31mE(CreateGPU): Failed to create fallback software renderer."
                b"\x1b[0m\n"
            ),
            "duckstation-software-renderer-create-failed",
        ),
        (
            DUCKSTATION_SBI_WARNING,
            "duckstation-required-sbi-missing",
        ),
        (
            DUCKSTATION_GPU_DEVICE_FAILURE,
            "duckstation-egl-initialize-failed",
        ),
        (
            (
                b"E(CreateGPUDevice): Failed to create GPU device: "
                b"eglGetDisplay() failed: 12291 (0x3003)\n"
            ),
            "duckstation-egl-display-failed",
        ),
        (
            (
                b"E(CreateGPUDevice): Failed to create GPU device: "
                b"Loading GLAD EGL functions failed\n"
            ),
            "duckstation-glad-egl-load-failed",
        ),
        (
            (
                b"E(CreateGPUDevice): Failed to create GPU device: "
                b"Failed to load GL functions for GLAD\n"
            ),
            "duckstation-glad-gl-load-failed",
        ),
        (
            (
                b"E(CreateGPUDevice): Failed to create GPU device: "
                b"Failed to load GLES functions for GLAD\n"
            ),
            "duckstation-glad-gl-load-failed",
        ),
        (
            (
                b"E(CreateGPUDevice): Failed to create GPU device: "
                b"Failed to create any context versions\n"
            ),
            "duckstation-gl-context-versions-exhausted",
        ),
        (
            (
                b"E(CreateGPUDevice): Failed to create GPU device: "
                b"Failed to create device.\n"
            ),
            "duckstation-gpu-device-create-failed",
        ),
        (
            (
                b"E(LoadEGL): Failed to load EGL: "
                b"/private/driver.so: undefined symbol: private_symbol\n"
            ),
            "duckstation-egl-load-failed",
        ),
        (
            b"E(CreateDevice): Failed to create any GL context\n",
            "duckstation-gl-context-create-failed",
        ),
        (
            b"E(CreateContext): eglChooseConfig() failed: 0x3001\n",
            "duckstation-egl-context-attempt-failed",
        ),
        (
            b"E(CreateContext): eglBindAPI(EGL_OPENGL_API) failed\n",
            "duckstation-egl-context-attempt-failed",
        ),
        (
            b"E(CreateContext): eglBindAPI(EGL_OPENGL_ES_API) failed\n",
            "duckstation-egl-context-attempt-failed",
        ),
        (
            b"E(CreateContext): eglCreateContext() failed: 0x3009\n",
            "duckstation-egl-context-attempt-failed",
        ),
        (
            b"E(CreateContextAndSurface): eglMakeCurrent() failed: 0x3009\n",
            "duckstation-egl-make-current-failed",
        ),
        (
            (
                b"E(TryGetPlatformDisplay): "
                b"eglGetPlatformDisplayEXT() failed: 12291 (0x3003)\n"
            ),
            "duckstation-egl-platform-display-failed",
        ),
        (
            b"*************** Unhandled SIGSEGV at 0x12345678 ***************\n",
            "duckstation-crash-handler-sigsegv",
        ),
        (
            b"*************** Unhandled SIGBUS at 0x12345678 ***************\n",
            "duckstation-crash-handler-sigbus",
        ),
        (
            b"Aborting application.\n",
            "duckstation-crash-handler-aborting",
        ),
    ],
)
def test_duckstation_startup_observation_reduces_exact_public_roles(
    line: bytes, role: str
) -> None:
    """Only fixed roles survive the exact stock stderr and upstream envelopes."""
    output = DUCKSTATION_STDERR_HEADER + line
    value = duckstation_startup_observation(output)
    assert value == {
        "status": "matched",
        "roles": [role],
        "bytes_scanned": len(output),
        "lines_scanned": 1,
        "truncated": False,
        "partial_line": False,
    }
    assert "private_" not in json.dumps(value)


@pytest.mark.parametrize(
    ("message", "role"),
    [
        (
            "Cannot authenticate to the current X11 display",
            "duckstation-wrapper-x11-authentication-failed",
        ),
        (
            "Cannot initialize EGL on the current X11 display",
            "duckstation-wrapper-egl-initialize-failed",
        ),
        ("EGL config enumeration failed", "duckstation-wrapper-egl-enumeration-failed"),
        (
            "EGL config count exceeds discovery bound",
            "duckstation-wrapper-egl-count-exceeded",
        ),
        (
            "EGL config enumeration changed beyond its bound",
            "duckstation-wrapper-egl-enumeration-changed",
        ),
        (
            "EGL config attribute unavailable",
            "duckstation-wrapper-egl-attribute-missing",
        ),
        (
            "Cannot release the discovery EGL context",
            "duckstation-wrapper-egl-context-release-failed",
        ),
        (
            "Chosen EGL config has no native X11 visual",
            "duckstation-wrapper-egl-visual-missing",
        ),
        (
            "Chosen EGL visual is not valid on the current X11 screen",
            "duckstation-wrapper-x11-visual-invalid",
        ),
        (
            "No supported DuckStation EGL context/config for this X11 session",
            "duckstation-wrapper-egl-context-unavailable",
        ),
        (
            "Cannot load or query live EGL/X11 for automatic visual discovery",
            "duckstation-wrapper-discovery-unavailable",
        ),
        (
            "Discovery returned an invalid native X11 visual",
            "duckstation-wrapper-discovery-result-invalid",
        ),
    ],
)
def test_duckstation_wrapper_refusals_reduce_only_fixed_public_messages(
    message: str, role: str
) -> None:
    """Keep emitted refusal roles distinguishable without private text."""
    line = (
        b"DuckStation compatibility wrapper: OpenGL launch refused: "
        + message.encode("ascii")
        + b". No uncorrected or renderer fallback was attempted.\n"
    )
    value = duckstation_startup_observation(
        DUCKSTATION_STDERR_HEADER + b"private_unmatched_diagnostic\n" + line
    )
    assert value["status"] == "matched"
    assert value["roles"] == [role]
    expected_lines = 2
    assert value["lines_scanned"] == expected_lines
    assert message not in json.dumps(value)
    assert "private_unmatched_diagnostic" not in json.dumps(value)


@pytest.mark.parametrize("failure", ["visual", "settings"])
def test_actual_wrapper_refusal_reaches_startup_diagnostic(
    tmp_path: Path, failure: str
) -> None:
    """Actual wrapper stderr and exit one are observed without starting an emulator."""
    settings = tmp_path / "settings.ini"
    settings.write_text("[GPU]\nRenderer=OpenGL\n", encoding="utf-8")
    completed = subprocess.run(  # noqa: S603  # Fixed wrapper; owned settings path.
        [
            sys.executable,
            "-I",
            str(HELPERS / "wrapper_refusal.py"),
            str(settings),
            failure,
        ],
        capture_output=True,
        check=False,
        timeout=5,
    )
    assert completed.returncode == 1
    assert completed.stdout == b""
    value = duckstation_startup_observation(
        DUCKSTATION_STDERR_HEADER + completed.stderr + b"\n"
    )
    assert value["roles"] == [
        "duckstation-wrapper-egl-initialize-failed"
        if failure == "visual"
        else "duckstation-wrapper-launch-refused"
    ]
    assert "private_absent_settings.ini" not in json.dumps(value)


@pytest.mark.parametrize(
    "variant",
    ["unknown-message", "private-suffix", "prefix", "partial", "unframed", "echo"],
)
def test_duckstation_wrapper_private_or_incomplete_messages_stay_unmatched(
    variant: str,
) -> None:
    """A wrapper prefix alone never admits arbitrary exception text or quoted output."""
    line = (
        b"DuckStation compatibility wrapper: OpenGL launch refused: "
        b"Cannot initialize EGL on the current X11 display. "
        b"No uncorrected or renderer fallback was attempted.\n"
    )
    if variant == "unknown-message":
        line = line.replace(
            b"Cannot initialize EGL on the current X11 display",
            b"private_exception_value /private/driver.so",
        )
    elif variant == "private-suffix":
        line = line[:-1] + b" private_exception_value\n"
    elif variant == "prefix":
        line = b"private_command: " + line
    elif variant == "partial":
        line = line[:-1]
    elif variant == "echo":
        line = b"Message: " + repr(line).encode("ascii") + b"\n"
    output = line if variant == "unframed" else DUCKSTATION_STDERR_HEADER + line
    value = duckstation_startup_observation(output)
    assert value["status"] == "unmatched"
    assert value["roles"] == []
    assert "private_exception_value" not in json.dumps(value)
    assert "/private/driver.so" not in json.dumps(value)
