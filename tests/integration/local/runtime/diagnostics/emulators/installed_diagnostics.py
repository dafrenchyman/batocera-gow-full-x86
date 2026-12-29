"""Prove installed diagnostic refusal, output and owned supervisor boundaries.

Host stand-ins establish no stock Wine, media, GPU, native display or image result.
Run with isolated noneditable Python outside the checkout and an owned workspace.
"""

import argparse
import importlib.util
import json
import os
import pkgutil
import shutil
import subprocess
import sys
import time
import zipfile
from importlib import import_module
from pathlib import Path


class Arguments(argparse.Namespace):
    """Keep all installed proof inputs explicit and initialized."""

    def __init__(self) -> None:
        """Initialize parser destinations without allocating application state."""
        super().__init__()
        self.installed: Path = Path()
        self.project: Path = Path()
        self.wheel: Path = Path()
        self.workspace: Path = Path()


def command(
    argv: list[str], environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Run an inspected local child with finite pipes and no source overlay."""
    return subprocess.run(  # noqa: S603 - explicit installed command or maintained harmless fixture.
        argv,
        env=environment,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


def origins(installed: Path) -> None:
    """Require defining installed owners and normal production import isolation."""
    for name in (
        "emulators.duckstation.wrapper",
        "emulators.xenia.readiness",
        "session.state",
        "session.labwc_rules",
        "input.actors",
        "input.hook",
    ):
        module = import_module("batocera_gow.runtime." + name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    assert not any(
        name.startswith("batocera_gow.runtime.diagnostics") for name in sys.modules
    )
    package = import_module("batocera_gow.runtime.diagnostics.emulators")
    for entry in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        module = import_module(entry.name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    for name in (
        "emulator_lifecycle",
        "source_log_supervisor",
        "diagnostics.emulator_probe",
        "diagnostics.xenia",
        "diagnostics.xenia_bootstrap",
        "diagnostics.legacy_hotkey_metadata",
        "diagnostics.renderer_provider",
        "diagnostics.renderer_provider_contract",
    ):
        assert importlib.util.find_spec("batocera_gow.runtime." + name) is None


def refused_entrypoints(args: Arguments, environment: dict[str, str]) -> None:
    """Exercise real argv/-m/runpy refusal before any admitted native resource."""
    source = args.project / "build-assets/runtime/emulator_probe.py"
    launcher = args.workspace / "emulator_probe.py"
    shutil.copyfile(source, launcher)
    assert launcher.read_bytes() == source.read_bytes()
    evidence = args.workspace / "unadmitted-private-evidence"
    policy = {**environment, "GOW_NATIVE_RESULTS": str(evidence)}
    for argv in (
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "batocera_gow.runtime.diagnostics.emulators.entrypoint",
        ],
        [sys.executable, "-I", "-B", str(launcher)],
    ):
        result = command(argv, policy)
        assert result.returncode == 1
        assert result.stdout == ""
        assert "Owned native evidence and app UID are required" in result.stderr
        assert str(evidence) not in result.stderr
        assert not evidence.exists()


def metadata_output(args: Arguments, environment: dict[str, str]) -> None:
    """Observe real installed private readers with the maintained harmless emitter."""
    helper = (
        args.project
        / "tests/integration/local/runtime/diagnostics/emulators/media_helpers"
        / "observe_duckstation_identity.py"
    )
    result = command(
        [
            sys.executable,
            "-I",
            "-B",
            str(helper),
            "DuckStation Version 0.1 (fixture)\n",
            "",
        ],
        environment,
    )
    assert result.returncode == 0, result.stderr
    identity = json.loads(result.stdout)
    assert identity["reported_version"] == {
        "argument": "-version",
        "exit_code": 1,
        "output": "DuckStation Version 0.1 (fixture)",
        "tag": "0.1",
        "branch": "fixture",
    }
    assert result.stderr == ""


def supervised_output(args: Arguments, environment: dict[str, str]) -> None:
    """Join installed -m adoption, stock-status report and actual private EOF."""
    from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (  # noqa: PLC0415 - Admit installed origins before diagnostic imports.
        SourceLogLauncher,
    )
    from batocera_gow.runtime.emulators.output import PrivateOutput  # noqa: PLC0415 - origin/isolation admission precedes use.

    output, writer = PrivateOutput.open_pipe()
    launcher = None
    try:
        try:
            launcher = SourceLogLauncher.start(
                command=[
                    sys.executable,
                    "-I",
                    "-B",
                    str(
                        args.project
                        / "tests/integration/local/runtime/emulators"
                        / "output_executable_fixtures"
                        / "write_output.py"
                    ),
                    b"installed-source-log-output\n".hex(),
                ],
                stdout=writer,
                env=environment,
            )
        finally:
            os.close(writer)
        deadline = time.monotonic() + 5
        proof = launcher.observation()
        while (
            proof["status"] in ("unsettled", "terminal-pending")
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
            proof = launcher.observation()
        assert proof["status"] == "natural", proof
        assert proof["report_eof"] is True
        assert proof["kernel_empty"] is True
        assert launcher.poll() == 0
        assert launcher.identity is not None
        assert launcher.pidfd is not None
        assert output.read_complete(timeout=1) == b"installed-source-log-output\n"
        assert output.observation()["eof"] is True
    finally:
        try:
            if launcher is not None:
                assert launcher.stop()
        finally:
            try:
                if launcher is not None:
                    launcher.close()
            finally:
                output.close()
    assert launcher is not None
    assert launcher.owner.returncode == 0
    assert not Path(f"/proc/{launcher.owner.pid}").exists()


def resources(args: Arguments) -> None:
    """Compare complete current bytes and both actual recursive staging operations."""
    from batocera_gow.host.build.inputs import runtime_inputs, stage_project_inputs  # noqa: PLC0415 - installed production isolation is already observed.
    from batocera_gow.runtime.selection import profile_selection  # noqa: PLC0415 - host assembly follows origin admission.

    source = args.project / "src/batocera_gow"
    expected = {
        path.relative_to(source): path.read_bytes() for path in source.rglob("*.py")
    }
    package = args.installed / "batocera_gow"
    actual = {
        path.relative_to(package): path.read_bytes() for path in package.rglob("*.py")
    }
    assert actual == expected
    with zipfile.ZipFile(args.wheel) as wheel:
        packaged = {
            Path(name).relative_to("batocera_gow"): wheel.read(name)
            for name in wheel.namelist()
            if name.startswith("batocera_gow/") and name.endswith(".py")
        }
    assert packaged == expected
    counts = []
    for profile in ("batocera-v43.1-generic", "batocera-v44-v3"):
        selection = profile_selection(profile)
        entries = runtime_inputs(args.project, selection)
        stage = args.workspace / profile
        names = stage_project_inputs(
            root=args.project, destination=stage, selection=selection
        )
        assert names == tuple(entry.destination.as_posix() for entry in entries)
        for entry in entries:
            assert (stage / entry.destination).read_bytes() == entry.source.read_bytes()
        for name in (
            "emulator_probe.py",
            "duckstation_launcher.py",
            "xenia_launcher.py",
        ):
            assert (stage / name).read_bytes() == (
                args.project / "build-assets/runtime" / name
            ).read_bytes()
        assert not (stage / "batocera_gow/host").exists()
        counts.append(len(entries))
    sys.stdout.write(
        json.dumps({"resources": len(expected), "stage_entries": counts}) + "\n"
    )


def main() -> None:
    """Require owned local paths and execute only the described installed proof."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("installed", "project", "wheel", "workspace"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(namespace=Arguments())
    assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
    args.workspace.mkdir(mode=0o700)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GOW_", "BATOCERA_GOW_"))
        and key not in {"PYTHONPATH", "PYTHONHOME"}
    }
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    origins(args.installed)
    refused_entrypoints(args, environment)
    metadata_output(args, environment)
    supervised_output(args, environment)
    resources(args)
    sys.stdout.write(
        "Installed diagnostic refusal/output and owned settlement passed; "
        "no stock-image claim\n"
    )


if __name__ == "__main__":
    main()
