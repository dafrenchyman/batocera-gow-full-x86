"""Installed Windows SDL controls borrowing one child and settlement lifetime."""

import base64
import os
from collections.abc import Callable
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.preparation import mount_record
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.diagnostics.system.state import initialize
from batocera_gow.runtime.diagnostics.system.winebus.settlement import settle_wine
from batocera_gow.runtime.stock_contract import StockContract

from .contracts import LEAVES, OBSERVER, PREFIX
from .installed import installed_support
from .protocol import validate_output


def _observe(setup: SystemSetup, *, virtual: bool) -> dict[str, object]:
    wine = Path(StockContract(setup.selection).wine)
    arguments = ["--self-test"] if virtual else ["--duration-ms", "50"]
    argv = [str(wine), str(OBSERVER), *arguments]
    environment = {
        **setup.environment,
        "WINEPREFIX": str(PREFIX),
        "WINEARCH": "win64",
        "LD_LIBRARY_PATH": ":".join(
            ("/usr/lib", "/lib32", str(wine.parent.parent / "lib/wine"))
        ),
        "SDL_DIRECTINPUT_ENABLED": "0",
    }
    # The natural waiter can append its own receipt after the observer's.
    child_index = len(setup.children)
    result = setup.command(
        argv=argv,
        app=True,
        environment=environment,
        natural_wait_argv=(str(wine.with_name("wineserver")), "-w"),
    )
    observed: dict[str, object] = {
        "wine": str(wine),
        "argv": argv,
        "command": result.args,
        "prefix": str(PREFIX),
        "observer": str(OBSERVER),
        "installed": True,
        "returncode": result.returncode,
        "stdout_base64": base64.b64encode(result.stdout).decode("ascii"),
        "stderr_base64": base64.b64encode(result.stderr).decode("ascii"),
        "child": dict(setup.children[child_index]),
        "scope": "in-process-sdl" if virtual else "empty-observer",
    }
    # Keep the original child operands even when protocol admission fails.
    setup.observed["windows_sdl"] = observed
    observed["records"] = validate_output(
        result.stdout, returncode=result.returncode, virtual=virtual
    )
    observed["prefix_mount"] = mount_record(PREFIX)
    return observed


def run_case(
    identifier: str,
    setup: SystemSetup,
    step: Callable[[str, Callable[[], dict[str, object]]], None],
) -> None:
    """Run each isolated control through the common app identity and child owner."""
    if identifier not in LEAVES:
        message = "Unknown Windows SDL leaf"
        raise ValueError(message)
    step("installed-support", installed_support)
    setup.evidence.run("windows-sdl-home-prerequisite", lambda: initialize(setup))
    PREFIX.parent.mkdir(mode=0o700)
    os.chown(PREFIX.parent, setup.uid, setup.gid)
    step(
        "windows-observation",
        lambda: _observe(setup, virtual=identifier.endswith("/virtual")),
    )
    step("owned-wine-settlement", lambda: settle_wine(setup, PREFIX))
