"""Prove current noneditable system commands, retained operands and resources.

Only owned files, bounded stdlib process models and read-only metadata are used.
This does not qualify either stock interpreter, actual Wine or Windows devices.
"""

import argparse
import importlib
import importlib.util
import json
import os
import pkgutil
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from batocera_gow.host.build.inputs import runtime_inputs, stage_project_inputs
from batocera_gow.host.native.transport.sources import (
    COMMON_SOURCE_NAMES,
    HOST_SOURCE_NAMES,
    native_bundle,
)
from batocera_gow.runtime.diagnostics import system
from batocera_gow.runtime.diagnostics.system.observations import records
from batocera_gow.runtime.diagnostics.system.timing.policy import run_policy_control
from batocera_gow.runtime.diagnostics.system.timing.validation import (
    validate_timing_observation,
)
from batocera_gow.runtime.diagnostics.system.validation import validate_system_probe
from batocera_gow.runtime.diagnostics.system.windows_sdl.protocol import validate_output
from batocera_gow.runtime.diagnostics.system.winebus.commands import checked_readiness
from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.integration_cases import get_case
from batocera_gow.runtime.selection import LEGACY_SELECTION, profile_selection


class Arguments(argparse.Namespace):
    """Require explicit installed artifact, current inputs and private output."""

    installed: Path
    project: Path
    wheel: Path
    previous_wheel: Path
    workspace: Path

    def __init__(self) -> None:
        """Initialize all parser destinations before admitting explicit inputs."""
        super().__init__()
        self.installed = Path()
        self.project = Path()
        self.wheel = Path()
        self.previous_wheel = Path()
        self.workspace = Path()


def command(
    argv: list[str], environment: dict[str, str]
) -> subprocess.CompletedProcess[bytes]:
    """Capture one inspected installed child with its original finite lifetime."""
    return subprocess.run(  # noqa: S603 - installed fixed roles or maintained harmless child.
        argv, env=environment, capture_output=True, timeout=15, check=False
    )


def origins(installed: Path) -> None:
    """Require every defining system owner from the actual noneditable package."""
    for found in pkgutil.walk_packages(system.__path__, system.__name__ + "."):
        loaded = importlib.import_module(found.name)
        assert loaded.__file__ is not None
        assert Path(loaded.__file__).resolve().is_relative_to(installed.resolve())
    for name in (
        "system_probe",
        "system_support",
        "system_state",
        "system_timing",
        "system_winebus",
        "system_windows_sdl",
        "system_pipe_scan",
        "system_exec_probe",
    ):
        assert importlib.util.find_spec("batocera_gow.runtime." + name) is None


def refused_commands(args: Arguments, environment: dict[str, str]) -> None:
    """Observe supported context and refusals before any installed app resource."""
    target = "batocera_gow.runtime.diagnostics.system."
    context = command(
        [sys.executable, "-I", "-B", "-m", target + "child", "context"], environment
    )
    assert context.returncode == 0, context.stderr
    value = json.loads(context.stdout)
    assert value["uid"] == os.getuid()
    assert value["gid"] == os.getgid()
    assert value["cwd"] == str(Path.cwd())
    for module, diagnostic in (
        ("child", b"System probes enter through installed integration dispatcher"),
        (
            "timing.entrypoint",
            b"One fixed timing action under the actual app is required",
        ),
        (
            "winebus.entrypoint",
            b"Installed Wine controls require the actual unprivileged app",
        ),
    ):
        result = command(
            [sys.executable, "-I", "-B", "-m", target + module], environment
        )
        assert result.returncode == 1
        assert diagnostic in result.stderr
    directory = args.workspace / "refused-probe"
    directory.mkdir(mode=0o700)
    result = command(
        [
            sys.executable,
            "-I",
            "-B",
            str(Path(__file__).with_name("installed_refusal.py")),
            str(directory),
        ],
        environment,
    )
    assert result.returncode == 1, result.stderr
    probe = json.loads((directory / "system-probe.json").read_bytes())
    assert probe["status"] == "failed"
    assert probe["substeps"] == []
    assert probe["original_failure"]["operation"] == "adapter-setup"
    assert probe["original_failure"]["class"] == "RuntimeError"
    assert "root container PID1" in probe["original_failure"]["message"]
    assert probe["setup"]["children_reaped"] is True
    assert probe["children"] == []
    validate_system_probe(
        definition=get_case("system/packaged-runtime"),
        row={"selection": LEGACY_SELECTION.record(), "behavior": "failed"},
        probe=probe,
        directory=directory,
    )
    operations = json.loads((directory / "system-operations.json").read_bytes())
    assert [item["status"] for item in operations["operations"]] == ["failed", "passed"]


def timing_operands(workspace: Path) -> None:
    """Join actual private supplier/refusal operands to the installed reader."""
    for name in ("ownership-crlf", "pending-journal", "reader-route-mismatch"):
        root = workspace / name
        root.mkdir()
        observed = run_policy_control(name=name, root=root)
        validate_timing_observation(name, observed)
        assert observed["scope"] == "nominal-policy-fixture"
    observed["after"] = {"changed": {"kind": "absent"}}
    refused: ValueError | None = None
    try:
        validate_timing_observation("reader-route-mismatch", observed)
    except ValueError as error:
        refused = error
    assert refused is not None
    assert "protected" in str(refused)


def modeled_wine(args: Arguments, environment: dict[str, str]) -> None:
    """Exercise installed no-repair admission through a maintained stdlib model."""
    wine = args.workspace / "wine/bin/wine64"
    wine.parent.mkdir(parents=True)
    reference = args.workspace / "wine/share/wine/wine.inf"
    reference.parent.mkdir(parents=True)
    reference.write_bytes(b"Wine INF fixture\n")
    os.utime(reference, (1700000000, 1700000000))
    model = (
        args.project
        / "tests/integration/local/runtime/emulators/xenia"
        / "executable_fixtures/wine64.py"
    )
    shutil.copyfile(model, wine)
    wine.chmod(0o700)
    server = wine.with_name("wineserver")
    shutil.copyfile(model, server)
    server.chmod(0o700)
    prefix = args.workspace / "modeled-prefix"
    private = args.workspace / "wine-evidence"
    private.mkdir(mode=0o700)
    selected = {
        **environment,
        "XENIA_FIXTURE_HISTORY": str(args.workspace / "wine-history.jsonl"),
    }
    result = checked_readiness(
        prefix=prefix, wine=wine, environment=selected, directory=private, label="fresh"
    )
    assert result == "initialized"
    result = checked_readiness(
        prefix=prefix,
        wine=wine,
        environment=selected,
        directory=private,
        label="current",
    )
    assert result == "ready"
    stamp = prefix / ".update-timestamp"
    stamp.write_bytes(b"broken\n")
    before = records(
        (stamp, prefix / "system.reg", prefix / "user.reg", prefix / "userdef.reg")
    )
    refused: ReadinessError | None = None
    try:
        checked_readiness(
            prefix=prefix,
            wine=wine,
            environment=selected,
            directory=private,
            label="refused",
        )
    except ReadinessError as error:
        refused = error
    assert refused is not None
    assert str(refused) == (
        "Xbox360 prefix has missing or incompatible Wine update state; "
        "operator-managed setup is required, not automatic repair"
    )
    assert records(tuple(Path(name) for name in before)) == before
    retained = json.loads((private / "winebus-refused-private.json").read_bytes())
    assert retained["commands"] == []
    assert retained["original_failure"]["class"] == "ReadinessError"


def empty_sdl() -> None:
    """Keep intentional no-device modeled output distinct from actual Windows proof."""
    runtime = {
        "schema": 1,
        "event": "runtime",
        "mode": "observe",
        "platform": "Windows",
        "sdl_version": {"major": 2, "minor": 32, "patch": 2},
        "source_revision": (
            "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
        ),
        "duration_ms": 50,
        "sample_interval_ms": 10,
        "windows_message_pump": "PeekMessage-DispatchMessage",
        "compiled_backends": {"VIRTUAL": True},
        "backend_hints": {"SDL_DIRECTINPUT_ENABLED": "0", "SDL_JOYSTICK_THREAD": None},
    }
    summary = {
        "schema": 1,
        "event": "summary",
        "devices_seen": 0,
        "recognized_devices_seen": 0,
        "raw_button_transitions": 0,
        "mapped_button_transitions": 0,
        "raw_axis_transitions": 0,
        "mapped_axis_transitions": 0,
        "windows_messages": 0,
        "rawinput_messages": 0,
    }
    rows = [runtime, summary]
    payload = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
    assert validate_output(payload, returncode=2, virtual=False) == rows
    refused: ValueError | None = None
    try:
        validate_output(payload, returncode=0, virtual=False)
    except ValueError as error:
        refused = error
    assert refused is not None
    assert "intentional exit" in str(refused)


def resources(args: Arguments) -> None:
    """Compare actual current source, wheel, installation and both recursive stages."""
    source = args.project / "src/batocera_gow"
    expected = {
        path.relative_to(source): path.read_bytes() for path in source.rglob("*.py")
    }
    package = args.installed / "batocera_gow"
    assert {
        path.relative_to(package): path.read_bytes() for path in package.rglob("*.py")
    } == expected
    with zipfile.ZipFile(args.wheel) as archive:
        actual = {
            Path(name).relative_to("batocera_gow"): archive.read(name)
            for name in archive.namelist()
            if name.startswith("batocera_gow/") and name.endswith(".py")
        }
    assert actual == expected
    counts = []
    for profile in ("batocera-v43.1-generic", "batocera-v44-v3"):
        selection = profile_selection(profile)
        entries = runtime_inputs(args.project, selection)
        destination = args.workspace / profile
        names = stage_project_inputs(
            root=args.project, destination=destination, selection=selection
        )
        assert names == tuple(entry.destination.as_posix() for entry in entries)
        for entry in entries:
            assert (
                destination / entry.destination
            ).read_bytes() == entry.source.read_bytes()
        assert not (destination / "batocera_gow/host").exists()
        counts.append(len(entries))
    payload = (package / "host/remote_payload/native/request.py").read_text(
        encoding="utf-8"
    )
    bundle = native_bundle(payload)
    with zipfile.ZipFile(args.previous_wheel) as archive:
        previous = {
            name: archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if name.endswith(".py")
        }
    paths = {
        "helper": "batocera_gow/host/remote_payload/native/request.py",
        **{
            name.removesuffix(".py").replace("/", "_"): "batocera_gow/host/" + name
            for name in HOST_SOURCE_NAMES
            if name != "remote_payload/native/request.py"
        },
        **{
            "common_" + name.removesuffix(".py"): "batocera_gow/common/" + name
            for name in COMMON_SOURCE_NAMES
        },
        "selection": "batocera_gow/runtime/selection.py",
        "integration_cases": "batocera_gow/runtime/integration_cases.py",
        **{
            "renderer_" + name: "batocera_gow/runtime/diagnostics/emulators/renderer/"
            + name
            + ".py"
            for name in ("contract", "actor", "namespace", "devices", "observation")
        },
    }
    assert bundle.keys() == paths.keys()
    for name, content in bundle.items():
        assert previous[paths[name]] == content
    loader = "batocera_gow/host/native/transport/loader.py"
    assert previous[loader] == (args.installed / loader).read_text(encoding="utf-8")
    sys.stdout.write(
        json.dumps(
            {
                "resources": len(expected),
                "stage_entries": counts,
                "unchanged_checked_inputs": len(bundle) + 1,
            }
        )
        + "\n"
    )


def main() -> None:
    """Allocate only a fresh owned proof workspace outside the checkout."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("installed", "project", "wheel", "previous-wheel", "workspace"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(namespace=Arguments())
    assert not Path.cwd().resolve().is_relative_to(args.project.resolve())
    assert os.getuid() != 0
    assert os.getpid() != 1
    args.workspace.mkdir(mode=0o700)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GOW_", "BATOCERA_GOW_", "XENIA_FIXTURE_"))
        and key not in {"PYTHONPATH", "PYTHONHOME"}
    }
    environment.update(
        PYTHONDONTWRITEBYTECODE="1", PUID=str(os.getuid()), PGID=str(os.getgid())
    )
    origins(args.installed)
    refused_commands(args, environment)
    timing_operands(args.workspace)
    modeled_wine(args, environment)
    empty_sdl()
    resources(args)
    sys.stdout.write(
        "Installed system refusal, retained operands and harmless model proof "
        "passed; no stock-image claim\n"
    )


if __name__ == "__main__":
    main()
