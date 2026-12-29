"""Select Wine-only Xbox360 commands without changing stock backend choice."""

import shlex
import xml.etree.ElementTree as ET
from pathlib import Path

from batocera_gow.runtime.emulators.overrides import validate_override
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

OVERRIDE_NAME = "es_systems_gow_xenia.cfg"


def command_asset(root: Path, selection: ImageSelection) -> Path:
    """Select the release-specific partial catalog at the existing destination."""
    return root / (
        "es_systems_gow_xenia.cfg"
        if selection.release == "43.1"
        else "es_systems_gow_xenia_v44.cfg"
    )


def _backend_command(system: ET.Element, emulator: str, core: str) -> str:
    """Apply inspected ES core/emulator/system command precedence to one backend."""
    selected = next(
        (
            node
            for node in system.findall("emulators/emulator")
            if node.get("name") == emulator
        ),
        None,
    )
    if selected is None:
        message = "Selected Xbox360 emulator is absent from the installed catalog"
        raise RuntimeError(message)
    selected_core = next(
        (node for node in selected.findall("cores/core") if node.text == core), None
    )
    if selected_core is None:
        message = "Selected Xbox360 core is absent from the installed catalog"
        raise RuntimeError(message)
    return (
        selected_core.get("command", "")
        or selected.get("command", "")
        or system.findtext("command", "")
    )


def launcher_prefix(
    *,
    installed: Path,
    asset: Path,
    selection: ImageSelection,
    emulator: str,
    core: str,
) -> list[str]:
    """Resolve the installed selected-backend command for the direct native runner.

    This consumes the same command precedence as ES. It does not select a backend,
    replace stock generation or expand controller/media arguments. Callers append
    their original stock launch arguments to the returned executable prefix.

    Args:
        installed: Exact owned-userdata partial catalog path.
        asset: Trusted release-selected packaged reference.
        selection: Immutable packaged image selection.
        emulator: Actual selected stock emulator name, not a default override.
        core: Actual selected stock core name.

    Returns:
        The selected executable prefix before unchanged stock launch arguments.

    Raises:
        RuntimeError: If installation, selected backend or command differs from
            the inspected Wine/native routing contract.
    """
    expected = validate_override(installed, asset, system_name="xbox360")
    system = ET.fromstring(expected).find("system")  # noqa: S314 - Trusted matched reference.
    if system is None or system.findtext("name") != "xbox360":
        message = "Packaged Xbox360 command is missing"
        raise RuntimeError(message)
    command = system.findtext("command", "")
    if selection.release == "44":
        command = _backend_command(system, emulator, core)
        if emulator == "xenia-edge" and not command:
            return [StockContract(selection).launcher]
    if emulator not in ("xenia", "xenia-canary"):
        message = "Selected Xbox360 Wine backend is unsupported"
        raise RuntimeError(message)
    before, separator, _ = command.partition("%CONTROLLERSCONFIG%")
    prefix = shlex.split(before)
    if not separator or prefix != [
        "/usr/bin/python3",
        "/opt/gow-full-x86/xenia_launcher.py",
    ]:
        message = "Packaged Xbox360 Wine guard command differs"
        raise RuntimeError(message)
    return prefix


def selected_canary_command(
    command: list[str], rom: str, *, selection: ImageSelection
) -> bool:
    """Match only this release's copied Canary, exact guest and Wine frontend."""
    normalized = [
        item.removeprefix("z:").removeprefix("Z:").replace("\\", "/")
        for item in command
    ]
    executable = "/userdata/system/wine-bottles/xbox360/xenia-canary/xenia_canary.exe"
    return normalized in (
        [executable, rom],
        [StockContract(selection).wine, executable, rom],
    )
