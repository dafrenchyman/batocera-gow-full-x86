# pyright: reportImportCycles=false
# startup imports this adapter only at invocation, after its startup APIs initialize.
"""Root observation adapter for installed parent cases using normal startup."""

import os
import stat
import time
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.runtime.diagnostics.parent_input.records import record
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    CaseDefinition,
    get_case,
)
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.session.labwc import NativeSession
from batocera_gow.runtime.session.process import launch_process

_PARENT_COMMAND_FIELDS = 6


def parent_recipe(command: Sequence[str]) -> CaseDefinition | None:
    """Recognize only an exact installed parent command at ordinary ENTRYPOINT."""
    if len(command) != _PARENT_COMMAND_FIELDS or list(command[:3]) != [
        "/usr/bin/python3",
        "/opt/gow-full-x86/integration.py",
        "run",
    ]:
        return None
    if list(command[4:]) != ["--manifest-version", str(MANIFEST_VERSION)]:
        return None
    recipe = get_case(command[3])
    return recipe if recipe.adapter == "parent-input" else None


def session_for(recipe: CaseDefinition) -> NativeSession:
    """Reuse the existing native owner and its bounded combined-input observer."""
    marker = Path("/home/retro/.native-owner")
    try:
        descriptor = os.open(
            marker,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
    except FileExistsError as error:
        metadata = marker.lstat()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != 0
            or metadata.st_mode & 0o022
        ):
            message = "Disposable parent owner marker differs"
            raise RuntimeError(message) from error
    else:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(b"gow-installed-parent-owner\n")
    if recipe.legacy_name.startswith("test_parent_and_stock_gamepad_"):
        # StockSession imports initialized runtime APIs; load only at invocation.
        from batocera_gow.runtime.diagnostics.parent_input.session import StockSession  # noqa: PLC0415

        return StockSession(
            launch_process,
            time.monotonic,
            time.sleep,
            disconnect=os.environ.get("GOW_PARENT_INPUT_DISCONNECT") == "1",
        )
    return NativeSession(launch_process, time.monotonic, time.sleep)


def settled(session: NativeSession, *, status: int) -> None:
    """Retain real root teardown receipts, never fabricated receiver identities."""
    from batocera_gow.runtime.diagnostics.parent_input.session import StockSession  # noqa: PLC0415 - same invocation-only circular boundary.

    if isinstance(session, StockSession):
        session.close()
        session.retain_withdrawal()
        if session.disconnect:
            record(
                Path("/shared/session-exit.json"),
                {
                    "schema": 1,
                    "returncode": status,
                    "parent_terminal_requested": Path(
                        "/shared/parent-terminal-request.json"
                    ).exists(),
                },
            )


def wait_for_resources() -> None:
    """Signal initialized app readiness, then await the host's inspected grant."""
    root = Path("/shared")
    publish_json(
        root / "parent-ready.json",
        {"uid": os.getuid(), "gid": os.getgid(), "installed_dispatcher": True},
    )
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        marker = root / "resource-admitted"
        if marker.exists():
            if (
                marker.is_symlink()
                or not marker.is_file()
                or marker.read_bytes() != b"gow-parent-resources\n"
            ):
                message = "Parent resource admission marker differs"
                raise RuntimeError(message)
            return
        time.sleep(0.05)
    message = "Parent resource admission deadline expired"
    raise RuntimeError(message)
