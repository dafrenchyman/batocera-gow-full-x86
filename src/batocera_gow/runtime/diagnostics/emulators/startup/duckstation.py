"""Bounded duckstation failure observations for owned emulator diagnostics."""

import re
from collections.abc import Sequence

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    MAX_STARTUP_LINES,
    NEWLINE_BYTE,
)


def _startup_window(output: bytes, result: dict[str, object]) -> bytes:
    """Bound stderr scanning and discard any prefix cut through a private line."""
    start = max(0, len(output) - 65536)
    window = output[start:]
    cut_line = start > 0 and output[start - 1] != NEWLINE_BYTE
    result.update(
        bytes_scanned=len(window),
        truncated=start > 0,
        partial_line=cut_line or not window.endswith(b"\n"),
    )
    if cut_line:
        newline = window.find(b"\n")
        window = window[newline + 1 :] if newline != -1 else b""
    return window


def _reduce_startup_roles(
    window: bytes,
    patterns: Sequence[tuple[bytes, str]],
    result: dict[str, object],
) -> dict[str, object]:
    """Select one stock stderr record and retain ordered allowlisted roles only."""
    timestamp = rb"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2},[0-9]{3}"
    stderr_header = re.compile(
        timestamp + rb" ERROR \(emulatorlauncher\.py:596\):runCommand "
    )
    # Stock source filenames contain no closing parenthesis. Excluding it keeps
    # one envelope delimiter candidate, even in malformed private payload lines.
    logger_header = re.compile(
        timestamp + rb" (?:DEBUG|INFO|WARNING|ERROR|CRITICAL) \([^\r\n)]+\):[^\r\n ]+ "
    )
    roles: list[str] = []
    lines_scanned = 0
    in_stderr = False
    position = 0
    while position < len(window):
        newline = window.find(b"\n", position)
        if newline == -1:
            break
        line = window[position:newline]
        position = newline + 1
        if in_stderr:
            if logger_header.match(line) is not None:
                break
        else:
            header = stderr_header.match(line)
            if header is None:
                continue
            in_stderr = True
            line = line[header.end() :]
        if lines_scanned == MAX_STARTUP_LINES:
            result["truncated"] = True
            break
        lines_scanned += 1
        for pattern, role in patterns:
            if re.fullmatch(pattern, line) is not None:
                if role not in roles:
                    roles.append(role)
                break
    result.update(
        status="matched" if roles else "unmatched",
        roles=roles,
        lines_scanned=lines_scanned,
    )
    return result


def duckstation_startup_failure(output: bytes | None) -> dict[str, object]:
    """Reduce one bounded stock stderr record to fixed public failure roles.

    Args:
        output: Ephemeral bytes from the owned launcher reader, or None when
            unavailable. Only the latest 64 KiB and 256 complete selected
            payload lines are examined. A cut first line is discarded.

    Returns:
        Fixed roles, counts and availability/completeness flags, never captured
        values, text or hashes. Exact source-shaped matches remain untrusted
        observations, not authenticated causes or lifecycle acceptance. In
        particular, the required-SBI warning does not prove that boot stopped.
    """
    result: dict[str, object] = {
        "status": "unavailable" if output is None else "unmatched",
        "roles": [],
        "bytes_scanned": 0,
        "lines_scanned": 0,
        "truncated": False,
        "partial_line": False,
    }
    if output is None or not output:
        return result
    window = _startup_window(output, result)
    # fmt's {:10.4f} pads nonnegative seconds to a minimum width of ten.
    console_time = (
        rb"(?:\[(?:    [0-9]|   [1-9][0-9]|  [1-9][0-9]{2}| "
        rb"[1-9][0-9]{3}|[1-9][0-9]{4,})\.[0-9]{4}\] )?"
    )
    # These Error contents reach stderr only inside Host::CreateGPUDevice's
    # ERROR_LOG. More specific nested failures precede its generic envelope.
    graphics_errors = (
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"eglInitialize\(\) failed: [0-9]+ \(0x[0-9A-F]+\)"
            ),
            "duckstation-egl-initialize-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"eglGetDisplay\(\) failed: [0-9]+ \(0x[0-9A-F]+\)"
            ),
            "duckstation-egl-display-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"Loading GLAD EGL functions failed"
            ),
            "duckstation-glad-egl-load-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"Failed to load (?:GL|GLES) functions for GLAD"
            ),
            "duckstation-glad-gl-load-failed",
        ),
        (
            (
                rb"CreateGPUDevice\): Failed to create GPU device: "
                rb"Failed to create any context versions"
            ),
            "duckstation-gl-context-versions-exhausted",
        ),
        (
            rb"CreateGPUDevice\): Failed to create GPU device: [^\r\n]*",
            "duckstation-gpu-device-create-failed",
        ),
        (
            rb"LoadEGL\): Failed to load EGL: [^\r\n]*",
            "duckstation-egl-load-failed",
        ),
        (
            rb"CreateDevice\): Failed to create any GL context",
            "duckstation-gl-context-create-failed",
        ),
        (
            (
                rb"CreateContext\): (?:eglChooseConfig\(\) failed: 0x[0-9a-f]+|"
                rb"eglBindAPI\(EGL_OPENGL(?:_ES)?_API\) failed|"
                rb"eglCreateContext\(\) failed: 0x[0-9a-f]+)"
            ),
            "duckstation-egl-context-attempt-failed",
        ),
        (
            rb"CreateContextAndSurface\): eglMakeCurrent\(\) failed: 0x[0-9A-F]+",
            "duckstation-egl-make-current-failed",
        ),
        (
            (
                rb"TryGetPlatformDisplay\): "
                rb"eglGetPlatformDisplayEXT\(\) failed: [0-9]+ \(0x[0-9A-F]+\)"
            ),
            "duckstation-egl-platform-display-failed",
        ),
    )
    # Our post-configgen wrapper can refuse before the stock binary executes.
    # Admit only its fixed public messages, never arbitrary VisualError text.
    # These observations diagnose refusal; they do not establish its native cause.
    wrapper_errors = (
        (
            b"Cannot authenticate to the current X11 display",
            "duckstation-wrapper-x11-authentication-failed",
        ),
        (
            b"Cannot initialize EGL on the current X11 display",
            "duckstation-wrapper-egl-initialize-failed",
        ),
        (
            b"EGL config enumeration failed",
            "duckstation-wrapper-egl-enumeration-failed",
        ),
        (
            b"EGL config count exceeds discovery bound",
            "duckstation-wrapper-egl-count-exceeded",
        ),
        (
            b"EGL config enumeration changed beyond its bound",
            "duckstation-wrapper-egl-enumeration-changed",
        ),
        (
            b"EGL config attribute unavailable",
            "duckstation-wrapper-egl-attribute-missing",
        ),
        (
            b"Cannot release the discovery EGL context",
            "duckstation-wrapper-egl-context-release-failed",
        ),
        (
            b"Chosen EGL config has no native X11 visual",
            "duckstation-wrapper-egl-visual-missing",
        ),
        (
            b"Chosen EGL visual is not valid on the current X11 screen",
            "duckstation-wrapper-x11-visual-invalid",
        ),
        (
            b"No supported DuckStation EGL context/config for this X11 session",
            "duckstation-wrapper-egl-context-unavailable",
        ),
        (
            b"Cannot load or query live EGL/X11 for automatic visual discovery",
            "duckstation-wrapper-discovery-unavailable",
        ),
        (
            b"Discovery returned an invalid native X11 visual",
            "duckstation-wrapper-discovery-result-invalid",
        ),
    )
    patterns = (
        (
            rb"qt\.qpa\.xcb: could not connect to display [^\r\n]*",
            "qt-xcb-display-connect-failed",
        ),
        (
            (
                rb'qt\.qpa\.plugin: Could not load the Qt platform plugin "[^"\r\n]*" '
                rb'in "[^"\r\n]*" even though it was found\.'
            ),
            "qt-platform-plugin-load-failed",
        ),
        (
            (
                rb"This application failed to start because no Qt platform plugin "
                rb"could be initialized\. Reinstalling the application "
                rb"may fix this problem\."
            ),
            "qt-platform-initialization-failed",
        ),
        (
            console_time
            + (
                rb"(\x1b\[1;31m)?E\(CreateGPU\): "
                rb"Failed to create fallback software renderer\.(?(1)\x1b\[0m)"
            ),
            "duckstation-software-renderer-create-failed",
        ),
        (
            console_time
            + (
                rb"(\x1b\[1;33m)?W\(CheckForSBIFile\): "
                # Check the delimiter separately to avoid quadratic backtracking
                # through private fields containing many opening parentheses.
                rb"SBI file missing but required for (?=[^\r\n]+ \()"
                rb"[^\r\n]+\)(?(1)\x1b\[0m)"
            ),
            "duckstation-required-sbi-missing",
        ),
        *(
            (
                console_time + rb"(\x1b\[1;31m)?E\(" + message + rb"(?(1)\x1b\[0m)",
                role,
            )
            for message, role in graphics_errors
        ),
        (
            rb"\*{15} Unhandled SIGSEGV at (?:0x[0-9a-f]+|\(nil\)) \*{15}",
            "duckstation-crash-handler-sigsegv",
        ),
        (
            rb"\*{15} Unhandled SIGBUS at (?:0x[0-9a-f]+|\(nil\)) \*{15}",
            "duckstation-crash-handler-sigbus",
        ),
        (
            rb"Aborting application\.",
            "duckstation-crash-handler-aborting",
        ),
        *(
            (
                rb"DuckStation compatibility wrapper: OpenGL launch refused: "
                + re.escape(message)
                + rb"\. No uncorrected or renderer fallback was attempted\.",
                role,
            )
            for message, role in wrapper_errors
        ),
        (
            (
                rb"DuckStation compatibility wrapper: launch refused\. "
                rb"Cannot read final generated GPU/Renderer or exec the absolute "
                rb"stock emulator\. No fallback was attempted\."
            ),
            "duckstation-wrapper-launch-refused",
        ),
    )
    return _reduce_startup_roles(window, patterns, result)
