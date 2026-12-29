"""Installed integration dispatcher through the ordinary session ENTRYPOINT."""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol, cast

from batocera_gow.runtime.development import validate_execution_mode
from batocera_gow.runtime.diagnostics.parent_input.startup import wait_for_resources
from batocera_gow.runtime.diagnostics.system.probe import run_case
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    CaseDefinition,
    emulator_probe_command,
    get_case,
    manifest_record,
)
from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.selection import ImageSelection


class Arguments(argparse.Namespace):
    """Fixed installed action and exact admitted leaf."""


class _ParsedArguments(Protocol):
    """Attributes populated by the installed argument parser."""

    operation: str
    case_id: str | None
    manifest_version: int | None


def _evidence_directory() -> Path:
    directory = os.environ.get("GOW_NATIVE_RESULTS")
    if directory != "/home/retro/.native-evidence":
        message = "Owned integration evidence directory required"
        raise ValueError(message)
    return Path(directory)


def _system_case(definition: CaseDefinition, selection: ImageSelection) -> int:
    """Run the declared lower-level root adapter with its owned manifest."""
    if os.geteuid() != 0 or os.getpid() != 1:
        message = "System adapter requires root container PID1"
        raise ValueError(message)
    directory = _evidence_directory()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    publish_json(directory / "integration-manifest.json", manifest_record(selection))
    os.chown(
        directory / "integration-manifest.json",
        int(os.environ.get("PUID", "1000")),
        int(os.environ.get("PGID", "1000")),
    )
    return run_case(identifier=definition.id, selection=selection, directory=directory)


def _session_command(definition: CaseDefinition) -> list[str]:
    """Select only an installed scenario after normal session initialization."""
    if definition.adapter == "parent-input":
        wait_for_resources()
        backend = definition.legacy_name.rsplit("[", 1)[1].removesuffix("]")
        combined = definition.legacy_name.startswith("test_parent_and_stock_gamepad_")
        role = (
            "disconnect-client"
            if combined and os.environ.get("GOW_PARENT_INPUT_DISCONNECT") == "1"
            else "stock-client"
            if combined
            else "client"
        )
        return [
            "/usr/bin/python3",
            str(RUNTIME_ROOT / "parent_input_probe.py"),
            role,
            "--backend",
            backend,
        ]
    if definition.probe == "emulator":
        os.environ["GOW_EMULATOR_CASE"] = definition.legacy_name
        if definition.display:
            os.environ["GOW_MRBOOM_DISPLAY"] = definition.display
        return emulator_probe_command(RUNTIME_ROOT)
    if definition.probe in ("receivers", "transport"):
        if definition.probe == "receivers":
            os.environ["GOW_INPUT_TRIAL_CASE"] = definition.id.removeprefix(
                "receivers/"
            )
        else:
            os.environ.pop("GOW_INPUT_TRIAL_CASE", None)
        return ["/usr/bin/python3", str(RUNTIME_ROOT / "transport_probe.py")]
    return ["/usr/bin/python3", str(RUNTIME_ROOT / "runtime.py"), "frontend"]


def _run_case(args: _ParsedArguments, selection: ImageSelection) -> int:  # noqa: RET503 - A successful session exec does not return.
    if args.manifest_version != MANIFEST_VERSION or args.case_id is None:
        message = "Host/image integration manifest is incompatible"
        raise ValueError(message)
    definition = get_case(args.case_id)
    if not definition.applicable(selection):
        message = "Integration route is inapplicable to selected image"
        raise ValueError(message)
    validate_execution_mode()
    os.environ["GOW_DEBUG"] = debug_value(os.environ)
    os.environ["GOW_INTEGRATION_CASE"] = definition.id
    os.environ["GOW_EMULATOR_NEGATIVE_CONTROL"] = definition.control
    if definition.adapter == "device-free-system":
        return _system_case(definition, selection)
    command = _session_command(definition)
    # The host collector admits this semantic record, not merely the version.
    directory = _evidence_directory()
    publish_json(directory / "integration-manifest.json", manifest_record(selection))
    # The v44 DuckStation probe bypasses EmulationStation's session bus.
    # Own it outside the probe's stock-launch subreaper, as the frontend does.
    if selection.release == "44" and "duckstation" in definition.groups:
        command = [
            "/usr/bin/dbus-run-session",
            "--dbus-daemon=/usr/bin/dbus-daemon",
            "--",
            *command,
        ]
    os.execv(command[0], command)  # noqa: S606 - only fixed installed commands.


def main(argv: Sequence[str] | None = None) -> int:
    """Validate one recipe before entering its real existing probe body."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("run", "manifest"))
    parser.add_argument("case_id", nargs="?")
    parser.add_argument("--manifest-version", type=int)
    # argparse populates the protocol fields only on the completed parse.
    parsed = parser.parse_args(args=argv, namespace=Arguments())
    args = cast("_ParsedArguments", cast("object", parsed))
    try:
        selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
        if args.operation == "manifest":
            sys.stdout.write(
                json.dumps(manifest_record(selection), sort_keys=True) + "\n"
            )
            return 0
        return _run_case(args, selection)
    except (OSError, RuntimeError, ValueError) as error:
        sys.stderr.write("integration: " + str(error) + "\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
