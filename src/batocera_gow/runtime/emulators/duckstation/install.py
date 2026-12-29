"""Validate the installed PSX command for direct native launches."""

import shlex
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.emulators.overrides import validate_override
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

OVERRIDE_NAME = "es_systems_gow_duckstation.cfg"
MIN_COMMAND_WORDS = 2


def command_asset(root: Path, selection: ImageSelection) -> Path:
    """Select the packaged PSX command without installing another release's CLI."""
    name = (
        "es_systems_gow_duckstation_v44.cfg"
        if selection.display_backend == "stock-labwc"
        else OVERRIDE_NAME
    )
    return root / name


def launcher_environment(
    installed: Path,
    asset: Path,
    environment: Mapping[str, str],
    *,
    selection: ImageSelection = LEGACY_SELECTION,
) -> dict[str, str]:
    """Apply the installed PSX command's PATH prefix at the direct native seam.

    Native tests use stock emulatorlauncher directly, not ES shell expansion.
    Require the actual installed partial command to match the shipped asset so
    tests cannot qualify a correction absent from ordinary frontend launches.

    Args:
        installed: Expected installed override inside the selected userdata.
        asset: Explicit packaged reference catalog.
        environment: Borrowed launch environment, left unchanged.
        selection: Immutable packaged release/display contract selecting the stock CLI.

    Returns:
        A copied environment with only the installed wrapper PATH prefix added.

    Raises:
        RuntimeError: If installation or the pinned command contract differs.
    """
    expected = validate_override(installed, asset, system_name="psx")
    # This is the packaged reference asset, matched byte-for-byte above.
    command = shlex.split(
        ET.fromstring(expected).findtext("system/command", ""),  # noqa: S314
    )
    if (
        len(command) < MIN_COMMAND_WORDS
        or command[1] != StockContract(selection).launcher
        or not command[0].endswith(":$PATH")
        or not command[0].startswith("PATH=/opt/gow-full-x86/emulator-wrappers")
    ):
        message = "Packaged DuckStation PSX command contract differs"
        raise RuntimeError(message)
    result = dict(environment)
    result["PATH"] = command[0][5:-6] + ":" + result.get("PATH", "")
    return result
