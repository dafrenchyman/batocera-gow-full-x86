"""Recognize only the exact installed legacy session diagnostic recipe."""

from pathlib import Path

from batocera_gow.runtime.integration_cases import (
    CaseDefinition,
    get_case,
    native_session_command,
)

_DISPATCHER_STARTUP_FIELDS = 7


def configured_recipe(command: list[str], *, root: Path) -> CaseDefinition | None:
    """Recognize only the current leaf CMD after the installed entrypoint."""
    entrypoint = str(root / "entrypoint.sh")
    if len(command) != _DISPATCHER_STARTUP_FIELDS or command[0] != entrypoint:
        return None
    identifier = command[4]
    if command[1:] != native_session_command(identifier, root=root):
        return None
    try:
        return get_case(identifier)
    except ValueError:
        return None
