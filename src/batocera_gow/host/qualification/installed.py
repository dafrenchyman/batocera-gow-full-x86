"""Thin host admission for the installed startup-system dispatcher.

No host checker source is executed in the image. Each startup leaf needs a
fresh owned container, using the same installed inventory as the native runner.
"""

from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    STARTUP_SYSTEM_CASES,
    CaseDefinition,
    get_case,
)

ROOT_CAPABILITIES = ("CHOWN", "DAC_OVERRIDE", "FOWNER", "SETUID", "SETGID", "KILL")
STARTUP_CASES = STARTUP_SYSTEM_CASES
_DEFINITIONS = {identifier: get_case(identifier) for identifier in STARTUP_CASES}


def installed_definition(identifier: str) -> CaseDefinition:
    """Resolve startup admission independently of a caller's selected subset."""
    try:
        return _DEFINITIONS[identifier]
    except KeyError as error:
        message = "Not an installed startup-system case"
        raise ValueError(message) from error


def installed_command(identifier: str) -> tuple[str, ...]:
    """Return fixed installed argv only for a declared startup-system leaf."""
    definition = installed_definition(identifier)
    if identifier not in STARTUP_CASES or definition.adapter != "device-free-system":
        message = "Not an installed startup-system case"
        raise ValueError(message)
    return (
        "/opt/gow-full-x86/integration.py",
        "run",
        identifier,
        "--manifest-version",
        str(MANIFEST_VERSION),
    )
