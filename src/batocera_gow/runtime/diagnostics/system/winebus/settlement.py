"""Installed Wine commands and their single owned namespace settlement boundary."""

import base64
import os
import subprocess
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.stock_contract import StockContract

from .contracts import COMMAND_SECONDS


def _wine_environment(
    wine: Path, prefix: Path, environment: Mapping[str, str]
) -> dict[str, str]:
    return {
        **environment,
        "WINEPREFIX": str(prefix),
        "WINEARCH": "win64",
        "LD_LIBRARY_PATH": ":".join(
            ("/usr/lib", "/lib32", str(wine.parent.parent / "lib/wine"))
        ),
    }


def run_wine(
    setup: SystemSetup,
    *,
    prefix: Path,
    wine: Path,
    arguments: Sequence[str],
    server: bool = False,
) -> dict[str, object]:
    """Run a bounded app-user Wine command and retain its original exit and bytes."""
    wineserver = wine.with_name("wineserver")
    executable = wineserver if server else wine
    # A live registry client can leave an inherited writer open after exit.
    # Wait on its private prefix before judging those original pipes, not as cleanup.
    result = setup.command(
        argv=[str(executable), *arguments],
        app=True,
        environment=_wine_environment(
            wine=wine, prefix=prefix, environment=setup.environment
        ),
        timeout=COMMAND_SECONDS,
        natural_wait_argv=None if server else (str(wineserver), "-w"),
    )
    if result.returncode:
        raise subprocess.CalledProcessError(
            result.returncode, result.args, output=result.stdout, stderr=result.stderr
        )
    return {
        "argv": [str(executable), *arguments],
        "exit": result.returncode,
        "stdout_base64": base64.b64encode(result.stdout).decode("ascii"),
        "stderr_base64": base64.b64encode(result.stderr).decode("ascii"),
    }


def settle_wine(setup: SystemSetup, prefix: Path) -> dict[str, object]:
    """Wait this case's actual server and independently reap all namespace children."""
    if os.getpid() != 1:
        message = "Independent Wine settlement requires the owned container PID1"
        raise RuntimeError(message)
    started = time.monotonic()
    wine = Path(StockContract(setup.selection).wine)
    result = run_wine(setup, prefix=prefix, wine=wine, arguments=("-w",), server=True)
    reaped: list[dict[str, int]] = []
    while True:
        try:
            child, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return {
                "flush": result,
                "empty": True,
                "reaped": reaped,
                "method": "owned-container-pid1-waitpid-ECHILD",
                "started_monotonic": started,
            }
        if child:
            reaped.append({"pid": child, "wait_status": status})
            continue
        remaining = COMMAND_SECONDS - (time.monotonic() - started)
        if remaining <= 0:
            message = "Owned Wine actors did not naturally settle within command budget"
            raise RuntimeError(message)
        time.sleep(min(0.05, remaining))
