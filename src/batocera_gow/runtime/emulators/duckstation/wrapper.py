"""Apply the scoped Qt visual correction after unchanged stock configgen.

The PSX frontend command prepends our dedicated wrapper directory to PATH.
Stock configgen's bare duckstation-qt command then selects our same-name shim:

    EmulationStation
      -> stock emulatorlauncher/configgen
          -> emulator-wrappers/duckstation-qt
              -> duckstation_launcher.py -> this module
                  -> read the final generated renderer
                  -> apply the Qt visual correction only for OpenGL
                  -> exec absolute stock /usr/bin/duckstation-qt

The packaged Python launcher loads this module in the same Python process.
Unlike Xenia's preflight, this correction must follow configgen so it reads the
final GPU/Renderer decision. Calling it directly from the frontend would bypass
stock controller and emulator configuration.

Non-OpenGL renderers pass through unchanged. Successful exec replaces this Python
process with stock DuckStation, avoiding recursive PATH lookup and retaining the
normal launch/exit chain without an extra supervising process.
"""

import configparser
import os
import stat
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from batocera_gow.runtime.emulators.source_logs import (
    source_log_mount,
    validate_duckstation_logs,
)
from batocera_gow.runtime.project_debug import (
    DebugPolicyError,
    ProjectEvents,
    debug_value,
)

from . import visual
from .visual import VisualError

SETTINGS = Path("/userdata/system/configs/duckstation/settings.ini")
STOCK_EXECUTABLE = "/usr/bin/duckstation-qt"
MAX_SETTINGS_BYTES = 1024 * 1024
MAX_VISUAL_ID = 0xFFFFFFFF


class CasePreservingConfigParser(configparser.ConfigParser):
    """Keep stock-generated section keys case-sensitive."""

    def optionxform(self, optionstr: str) -> str:
        """Return the stock key unchanged rather than folding its case."""
        return optionstr


def renderer(path: Path) -> str:
    """Read final generated GPU/Renderer without interpolation or unsafe files.

    Raises:
        OSError: If settings are unavailable or cannot be read without following links.
        ValueError: If settings are unsafe, oversized or lack a renderer decision.
        configparser.Error: If generated INI is malformed or ambiguous.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SETTINGS_BYTES:
            message = "Unsafe DuckStation settings file"
            raise ValueError(message)
        data = stream.read(MAX_SETTINGS_BYTES + 1)
    if len(data) > MAX_SETTINGS_BYTES:
        message = "Oversized DuckStation settings file"
        raise ValueError(message)
    settings = CasePreservingConfigParser(interpolation=None)
    settings.read_string(data)
    value = settings.get("GPU", "Renderer", fallback="")
    if not value:
        message = "Generated DuckStation GPU/Renderer is missing"
        raise ValueError(message)
    return value


def _validate_visual(visual: int) -> None:
    """Refuse non-integer or out-of-range native X11 visual identifiers."""
    if type(visual) is not int or visual <= 0 or visual > MAX_VISUAL_ID:
        message = "Discovery returned an invalid native X11 visual"
        raise VisualError(message)


def launch(
    arguments: Sequence[str], settings: Path, discover: Callable[[], int]
) -> None:
    """Exec the absolute stock emulator, adding only the OpenGL Qt visual pair.

    The pinned generator emits bare duckstation-qt and preserves inherited PATH.
    ES's partial PSX command selects this dedicated wrapper after configgen, not
    instead of generation. GPU/Renderer here is the final decision; an earlier
    frontend preference can be overwritten. Vulkan/other renderers do not load
    EGL/X11, discover a visual or gain arguments. No library path is rewritten.

    Raises:
        VisualError: If OpenGL discovery fails. Never launch uncorrected or switch
            renderers on failure; OpenGL failures must remain visible failures.
        OSError: If the stock executable or generated settings are unavailable.
        ValueError: If the generated renderer or discovery result is invalid.
        RuntimeError: If an integration writer escaped its bounded source mount.
    """
    os.environ["GOW_DEBUG"] = debug_value(os.environ)
    events = ProjectEvents(
        component="duckstation", environment=os.environ, stream=sys.stderr
    )
    operation = "settings"
    reason = "settings"
    try:
        selected = renderer(settings)
        platform = os.environ.get("QT_QPA_PLATFORM")
        events.emit(
            operation=operation,
            outcome="selected",
            facts={
                "renderer": (
                    selected
                    if selected in {"OpenGL", "Vulkan", "Software", "Automatic"}
                    else "other"
                ),
                "platform": (
                    platform
                    if platform in {"wayland", "xcb"}
                    else "unset"
                    if platform is None
                    else "other"
                ),
            },
        )
        forwarded = list(arguments)
        operation = "correction"
        # Stock44's native Wayland surface cannot use an X11 visual.
        if selected == "OpenGL" and platform != "wayland":
            events.emit(operation, "entered")
            reason = "visual-discovery"
            try:
                visual = discover()
            except OSError as error:
                # Loader/connection exceptions may contain private environment paths.
                message = (
                    "Cannot load or query live EGL/X11 for automatic visual discovery"
                )
                raise VisualError(message) from error
            try:
                _validate_visual(visual)
            except VisualError:
                reason = "invalid-visual"
                raise
            forwarded = ["-visual", hex(visual), *forwarded]
            events.emit(operation, "applied")
        else:
            events.emit(
                operation=operation,
                outcome="skipped",
                facts={
                    "reason": "native-wayland"
                    if platform == "wayland"
                    else "not-opengl"
                },
            )
        operation = "exec"
        reason = "exec"
        if os.environ.get("GOW_NATIVE_RESULTS") == "/home/retro/.native-evidence":
            # Configgen has finished and may have changed the generated path.
            # Refuse before the actual writer starts, not after copying its log.
            validate_duckstation_logs(
                settings.parent,
                expected_mount=source_log_mount(),
            )
        events.emit(operation, "entered")
        # Absolute exec preserves PID/exit chain, generated environment and argv.
        os.execv(STOCK_EXECUTABLE, [STOCK_EXECUTABLE, *forwarded])  # noqa: S606
    except (VisualError, OSError, ValueError, configparser.Error) as error:
        events.refused(operation=operation, error=error, reason=reason)
        raise


def main() -> int:
    """Fail clearly at the process boundary without leaking settings or media paths.

    Configgen has already generated the emulator arguments and final settings:

    - sys.argv[0] names our launcher entry point, so it is discarded.
    - sys.argv[1:] contains generated emulator arguments, not frontend arguments.
    - launch preserves those arguments, adding the Qt visual pair only for OpenGL.
    - STOCK_EXECUTABLE supplies the replacement program's argv[0].

    Successful exec replaces this process and never returns. Stock DuckStation
    determines the eventual exit status; handled configuration, discovery or
    exec failures return 1 without a renderer fallback.
    """
    try:
        launch(sys.argv[1:], SETTINGS, visual.discover_visual)
    except DebugPolicyError as error:
        sys.stderr.write("DuckStation compatibility wrapper: " + str(error) + ".\n")
        return 1
    except VisualError as error:
        sys.stderr.write(
            "DuckStation compatibility wrapper: OpenGL launch refused: "
            + str(error)
            + ". No uncorrected or renderer fallback was attempted.\n"
        )
        return 1
    except (OSError, ValueError, configparser.Error):
        # INI/OS exceptions can contain private configuration or media paths.
        sys.stderr.write(
            "DuckStation compatibility wrapper: launch refused. Cannot read final "
            "generated GPU/Renderer or exec the absolute stock emulator. "
            "No fallback was attempted.\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
