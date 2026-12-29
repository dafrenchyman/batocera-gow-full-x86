"""Installed device-free dispatch with one setup, report and cleanup lifetime."""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.selection import ImageSelection

from .application import verify_application
from .cases import expected_steps
from .evidence import ProbeEvidence
from .observations import failure
from .setup import SystemSetup
from .state import configuration_refusals, initialize, lifecycle, userdata_refusals
from .stock import (
    protected_assets,
    runtime_modules,
    stock_api,
    stock_catalog,
    stock_dependencies,
    successful_command,
)
from .timing.scenarios import timing_cases
from .windows_sdl.contracts import LEAVES as WINDOWS_SDL_LEAVES
from .windows_sdl.scenarios import run_case as run_windows_sdl
from .winebus.contracts import LEAVES as WINEBUS_LEAVES
from .winebus.scenarios import run_case as run_winebus


def _run_body(
    identifier: str,
    setup: SystemSetup,
    step: Callable[[str, Callable[[], dict[str, object]]], None],
) -> None:
    """Dispatch fixed implemented bodies without taking over report or cleanup."""
    evidence = setup.evidence
    selection = setup.selection
    if identifier == "system/packaged-runtime":
        evidence.run("packaged-home-prerequisite", lambda: initialize(setup))
        evidence.run("application-context", lambda: verify_application(setup))
        step("installed-runtime-imports", runtime_modules)
        step("stock-dependencies", lambda: stock_dependencies(selection))
        step("protected-assets", protected_assets)
        for name, argv in (
            (
                "runtime-help",
                ["/usr/bin/python3", str(RUNTIME_ROOT / "runtime.py"), "--help"],
            ),
            ("runtime-check", [str(RUNTIME_ROOT / "check-runtime.sh")]),
        ):
            step(name, partial(successful_command, setup=setup, argv=argv))
        step("stock-api", lambda: stock_api(setup))
        step("stock-catalog-shortcuts", lambda: stock_catalog(selection))
    elif identifier == "system/userdata-lifecycle":
        lifecycle(setup, step)
    elif identifier == "system/userdata-refusals":
        userdata_refusals(setup, step)
    elif identifier in WINEBUS_LEAVES:
        run_winebus(identifier=identifier, setup=setup, step=step)
    elif identifier in WINDOWS_SDL_LEAVES:
        run_windows_sdl(identifier=identifier, setup=setup, step=step)
    elif identifier.startswith("system/timing/"):
        timing_cases(setup, step, identifier)
    else:
        configuration_refusals(setup, step)


def run_case(identifier: str, selection: ImageSelection, directory: Path) -> int:
    """Run one installed leaf and publish original failure facts before return."""
    names = expected_steps(identifier, selection)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(selection, evidence)
    report: dict[str, object] = {
        "schema": 1,
        "case_id": identifier,
        "selection": selection.record(),
        "status": "failed",
        "substeps": [],
        "unreached": list(names),
        "setup": setup.observed,
    }
    substeps: list[dict[str, object]] = []

    def step(name: str, action: Callable[[], dict[str, object]]) -> None:
        observed = evidence.run(name, action)
        substeps.append({"name": name, "status": "passed", "observed": observed})
        report.update(
            substeps=substeps,
            unreached=[
                item
                for item in names
                if item not in {done["name"] for done in substeps}
            ],
        )

    try:
        report["setup"] = evidence.run("adapter-setup", setup.prepare)
        setup.check_cancelled()
        _run_body(identifier, setup, step)
        setup.check_cancelled()
        if identifier != "system/packaged-runtime":
            evidence.run("application-context", lambda: verify_application(setup))
        setup.check_cancelled()
        report["status"] = "passed"
    except (
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        ImportError,
        subprocess.SubprocessError,
    ) as error:
        report["original_failure"] = {"operation": evidence.active, **failure(error)}
    finally:
        try:
            evidence.run("owned-child-cleanup", setup.close, cleanup=True)
        except (OSError, RuntimeError, ExceptionGroup) as error:
            report.update(status="failed", cleanup_failure=failure(error))
        if setup.supervisor.stopping:
            report["status"] = "failed"
            report["signal"] = setup.supervisor.signal_number
            if "original_failure" not in report:
                report["original_failure"] = {
                    "operation": evidence.active,
                    **failure(
                        InterruptedError(128 + (setup.supervisor.signal_number or 15))
                    ),
                }
        report["setup"] = setup.observed
        report["children"] = setup.children
        try:
            evidence.close()
        finally:
            publish_json(directory / "system-probe.json", report)
            for filename in (
                "integration-manifest.json",
                "system-probe.json",
                "system-operations.json",
                "system-progress.jsonl",
            ):
                path = directory / filename
                if path.is_file() and not path.is_symlink():
                    os.chown(path, setup.uid, setup.gid)
    sys.stdout.write(
        json.dumps({"status": report["status"], "case_id": identifier}) + "\n"
    )
    return 0 if report["status"] == "passed" else 1
