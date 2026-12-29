"""Assemble the immutable-selected stock startup and session commands."""

import argparse
import os
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.runtime.input.legacy_hotkeys import run_hotkeys
from batocera_gow.runtime.project_debug import ProjectEvents, debug_value
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .configuration import check_runtime, fail
from .entrypoint import entrypoint
from .frontend import NativeFrontend
from .identity import identity
from .legacy import LegacySession, require_legacy_display
from .legacy_frontend import Frontend
from .native_client import run_native_client
from .process import launch_process
from .state import StateInitializer

HERE = RUNTIME_ROOT


def _frontend(env: Mapping[str, str], selection: ImageSelection) -> int:
    """Let the selected stock display branch own its required frontend lifecycle."""
    if selection.display_backend == "stock-labwc":
        return NativeFrontend(launch_process, time.monotonic, time.sleep).run(env)
    return Frontend(launch_process, time.monotonic, time.sleep).run(env)


def _dispatch(
    action: str,
    command: Sequence[str],
    selection: ImageSelection,
) -> int:
    """Pass one validated immutable selection to each explicit runtime consumer."""
    if action == "session":
        require_legacy_display(selection)
        return LegacySession(launch_process, time.monotonic, time.sleep).run(
            command,
            dict(os.environ),
        )
    if action == "native-client":
        return run_native_client(command=command, env=os.environ, selection=selection)
    if action == "frontend":
        return _frontend(os.environ, selection)
    if action == "entrypoint":
        check_runtime(os.environ, selection)
        entrypoint(command, selection)
    elif action == "init-state":
        StateInitializer(*identity(os.environ), selection=selection).run()
    elif action == "hotkeys":
        run_hotkeys()
    else:
        check_runtime(os.environ, selection)
    return 0


class RuntimeArguments(argparse.Namespace):
    """Typed action and remaining application command arguments."""

    # argparse populates required action and remainder before returning.
    action: str  # pyright: ignore[reportUninitializedInstanceVariable]
    command: list[str]  # pyright: ignore[reportUninitializedInstanceVariable]


def main() -> int:
    """Assemble runtime dependencies and translate startup failures to status."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=(
            "entrypoint",
            "init-state",
            "session",
            "frontend",
            "native-client",
            "hotkeys",
            "check",
        ),
    )
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(namespace=RuntimeArguments())
    command: list[str] = args.command or [str(HERE / "frontend.sh")]
    events: ProjectEvents | None = None
    operation = "policy"
    try:
        os.environ["GOW_DEBUG"] = debug_value(os.environ)
        events = ProjectEvents(
            component="runtime", environment=os.environ, stream=sys.stderr
        )
        events.emit(operation, "selected")
        operation = "selection"
        events.emit(operation, "entered")
        selection = ImageSelection.load(HERE / "image-selection.json")
        stock_version = (
            Path("/usr/share/batocera/batocera.version")
            .read_text(encoding="utf-8")
            .split()[0]
        )
        if (
            stock_version != selection.release
            or sys.version_info[:2] != selection.python_minor
        ):
            fail("Packaged selection disagrees with stock release/interpreter")
        events.emit(
            operation=operation,
            outcome="selected",
            facts={"backend": selection.display_backend},
        )
        operation = "dispatch"
        events.emit(operation, "entered")
        return _dispatch(args.action, command, selection)
    except InterruptedError as error:
        return error.args[0] if error.args and isinstance(error.args[0], int) else 143
    except (
        RuntimeError,
        OSError,
        ValueError,
        TypeError,
        subprocess.SubprocessError,
        ExceptionGroup,
    ) as error:
        if events is not None:
            events.refused(operation, error)
        sys.stderr.write("gow-full-x86: " + str(error) + "\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
