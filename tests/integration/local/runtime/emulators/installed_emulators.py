"""Prove noneditable emulator/media imports and owned local command boundaries.

These are ordinary host stand-ins and refusal checks, not stock Wine, graphics,
real media, prefix repair or normal-image qualification.
"""

import argparse
import importlib.util
import json
import os
import pkgutil
import shutil
import subprocess
import sys
import zipfile
from importlib import import_module
from pathlib import Path


class Arguments(argparse.Namespace):
    """Require explicit installed inputs and exclusively owned proof paths."""

    def __init__(self) -> None:
        """Initialize only parser destinations, without opening proof inputs."""
        super().__init__()
        self.installed: Path = Path()
        self.previous_package: Path = Path()
        self.project: Path = Path()
        self.wheel: Path = Path()
        self.workspace: Path = Path()
        self.original_record: Path = Path()
        self.original_roms: Path = Path()


def child(
    argv: list[str], *, environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Run only inspected local commands with finite owned pipes and deadlines."""
    return subprocess.run(  # noqa: S603 - explicit installed commands and maintained fixtures.
        argv,
        env=environment,
        cwd=Path.cwd(),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


def production_owners(installed: Path) -> None:
    """Load every production emulator definition without loading probes or host code."""
    package = import_module("batocera_gow.runtime.emulators")
    assert package.__file__ is not None
    for entry in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        module = import_module(entry.name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    for name in ("session.state", "session.labwc_rules", "input.actors", "input.hook"):
        module = import_module("batocera_gow.runtime." + name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
    assert not any(
        name.startswith(
            (
                "batocera_gow.host",
                "batocera_gow.builder",
                "batocera_gow.runtime.diagnostics",
            )
        )
        for name in sys.modules
    )
    for name in (
        "duckstation_wrapper",
        "duckstation_install",
        "duckstation_visual",
        "duckstation_backend",
        "xenia_wrapper",
        "xenia_install",
        "xenia_process",
        "mounted_media",
        "media_catalog",
        "system_override",
        "integration_logs",
    ):
        assert importlib.util.find_spec("batocera_gow.runtime." + name) is None


def resources(args: Arguments) -> None:
    """Match complete current wheel resources and both actual recursive stages."""
    from batocera_gow.host.build.inputs import runtime_inputs, stage_project_inputs  # noqa: PLC0415 - host-only artifact operation.
    from batocera_gow.host.native.transport import sources  # noqa: PLC0415 - production isolation is checked first.
    from batocera_gow.runtime.selection import profile_selection  # noqa: PLC0415 - owner check precedes host assembly.

    source = args.project / "src/batocera_gow"
    expected = {
        path.relative_to(source): path.read_bytes() for path in source.rglob("*.py")
    }
    installed = args.installed / "batocera_gow"
    actual = {
        path.relative_to(installed): path.read_bytes()
        for path in installed.rglob("*.py")
    }
    assert actual == expected
    with zipfile.ZipFile(args.wheel) as wheel:
        packaged = {
            Path(name).relative_to("batocera_gow"): wheel.read(name)
            for name in wheel.namelist()
            if name.startswith("batocera_gow/") and name.endswith(".py")
        }
    assert packaged == expected
    checked = [Path("host") / name for name in sources.HOST_SOURCE_NAMES]
    checked.extend(Path("common") / name for name in sources.COMMON_SOURCE_NAMES)
    checked.extend(
        Path("runtime") / name
        for name in (
            "selection.py",
            "integration_cases.py",
            "diagnostics/emulators/renderer/contract.py",
            "diagnostics/emulators/renderer/actor.py",
            "diagnostics/emulators/renderer/namespace.py",
            "diagnostics/emulators/renderer/devices.py",
            "diagnostics/emulators/renderer/observation.py",
        )
    )
    checked.append(Path("host/native/transport/loader.py"))
    for relative in checked:
        assert (installed / relative).read_bytes() == (
            args.previous_package / relative
        ).read_bytes()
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
        assert not (stage / "batocera_gow/host").exists()
        for name in ("duckstation_launcher.py", "xenia_launcher.py"):
            assert (stage / name).read_bytes() == (
                args.project / "build-assets/runtime" / name
            ).read_bytes()
        counts.append(len(entries))
    sys.stdout.write(
        json.dumps(
            {
                "resources": len(expected),
                "unchanged_checked_inputs": len(checked),
                "stage_entries": counts,
            }
        )
        + "\n"
    )


def launchers(args: Arguments, environment: dict[str, str]) -> None:
    """Exercise fixed launchers only at their real pre-resource debug refusal."""
    destination = args.workspace / "launchers"
    destination.mkdir(mode=0o700)
    for name in ("duckstation_launcher.py", "xenia_launcher.py"):
        source = args.project / "build-assets/runtime" / name
        target = destination / name
        shutil.copyfile(source, target)
        assert target.read_bytes() == source.read_bytes()
        result = child(
            [sys.executable, "-I", "-B", str(target)],
            environment={**environment, "GOW_DEBUG": "PRIVATE-POLICY"},
        )
        assert result.returncode == 1
        assert result.stdout == ""
        assert "GOW_DEBUG must be exactly 0 or 1" in result.stderr
        assert "PRIVATE-POLICY" not in result.stderr


def media(args: Arguments, environment: dict[str, str]) -> None:
    """Keep original private records immutable through installed CLI reproduction."""
    from batocera_gow.runtime.emulators.media.records import read_selection  # noqa: PLC0415 - installed production origins already checked.

    original_bytes = args.original_record.read_bytes()
    original_info = args.original_record.stat()
    catalog = args.project / "tests/assets/media/stock-es_systems-v43.1.cfg"
    restored = read_selection(
        args.original_record, args.original_roms, catalog_path=catalog
    )
    assert restored.entry == "nes/pre15-private.nes"
    command = [
        str(Path(sys.executable).with_name("batocera-gow-media")),
        "--project-root",
        str(args.project),
    ]
    reproduced = child(
        [
            *command,
            "reproduce",
            "--record",
            str(args.original_record),
            "--roms-view",
            str(args.original_roms),
        ],
        environment=environment,
    )
    assert reproduced.returncode == 0, reproduced.stderr
    assert json.loads(reproduced.stdout) == {
        "status": "private identity reproduced",
        "native_executed": False,
    }
    assert args.original_record.read_bytes() == original_bytes
    after = args.original_record.stat()
    assert (
        after.st_dev,
        after.st_ino,
        after.st_uid,
        after.st_gid,
        after.st_mode,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) == (
        original_info.st_dev,
        original_info.st_ino,
        original_info.st_uid,
        original_info.st_gid,
        original_info.st_mode,
        original_info.st_size,
        original_info.st_mtime_ns,
        original_info.st_ctime_ns,
    )
    settings = args.workspace / "selected.env"
    settings.write_text(
        "BATOCERA_GOW_ROMS_ROOT=/file/roms\nBATOCERA_GOW_BIOS_ROOT=/file/bios\n",
        encoding="utf-8",
    )
    mounted = child(
        [*command, "--env-file", str(settings), "--roms-root", "/cli/roms", "mounts"],
        environment={**environment, "BATOCERA_GOW_BIOS_ROOT": "/exported/bios"},
    )
    assert mounted.returncode == 0
    assert json.loads(mounted.stdout) == [
        "/cli/roms:/home/retro/userdata/roms:ro",
        "/exported/bios:/home/retro/userdata/bios:ro",
    ]
    root = args.workspace / "synthetic-roms"
    (root / "nes").mkdir(parents=True)
    selected = root / "nes/current-private.nes"
    selected.write_bytes(b"synthetic non-ROM bytes")
    record = args.workspace / "selection.json"
    selection = child(
        [
            *command,
            "select",
            "--system",
            "nes",
            "--roms-view",
            str(root),
            "--record",
            str(record),
        ],
        environment=environment,
    )
    assert selection.returncode == 0, selection.stderr
    assert json.loads(selection.stdout) == {
        "status": "selected privately",
        "native_executed": False,
    }
    assert record.stat().st_mode & 0o777 == 0o600
    saved = record.read_bytes()
    selected.write_bytes(b"changed synthetic non-ROM bytes")
    refused = child(
        [*command, "reproduce", "--roms-view", str(root), "--record", str(record)],
        environment=environment,
    )
    assert refused.returncode == 2
    assert json.loads(refused.stdout)["reason"] == "Recorded media identity changed"
    assert "private.nes" not in selection.stdout + refused.stdout
    assert str(root) not in selection.stdout + refused.stdout
    assert record.read_bytes() == saved


def standins(args: Arguments, environment: dict[str, str]) -> None:
    """Exercise installed adapter exec/no-repair with explicitly synthetic children."""
    fixtures = args.project / "tests/integration/local/runtime/emulators"
    duck = args.workspace / "duckstation"
    duck.mkdir(mode=0o700)
    for name in ("duckstation_launch.py", "stock_consumer.py"):
        shutil.copyfile(
            fixtures / "duckstation/executable_fixtures" / name, duck / name
        )
        (duck / name).chmod(0o755)
    settings = duck / "settings.ini"
    settings.write_text("[GPU]\nRenderer=OpenGL\n", encoding="utf-8")
    witness = duck / "discovery"
    launched = child(
        [
            sys.executable,
            "-I",
            "-B",
            str(duck / "duckstation_launch.py"),
            str(settings),
            str(duck / "stock_consumer.py"),
            str(witness),
            "success",
        ],
        environment={**environment, "GOW_DEBUG": "0", "QT_QPA_PLATFORM": "xcb"},
    )
    assert launched.returncode == 0, launched.stderr
    assert json.loads(launched.stdout)["argv"] == [
        "-visual",
        "0x125",
        "-batch",
        "-nogui",
        "--",
        "private disc.chd",
    ]
    assert witness.read_text(encoding="utf-8") == "discovery ran"
    refused = child(
        [
            sys.executable,
            "-I",
            "-B",
            str(duck / "duckstation_launch.py"),
            str(settings),
            str(duck / "stock_consumer.py"),
            str(witness),
            "failure",
        ],
        environment={**environment, "GOW_DEBUG": "0", "QT_QPA_PLATFORM": "xcb"},
    )
    assert refused.returncode == 1
    assert refused.stdout == ""
    assert "No uncorrected or renderer fallback" in refused.stderr
    xenia = args.workspace / "xenia"
    executable = xenia / "wine/bin/wine64"
    executable.parent.mkdir(parents=True)
    reference = xenia / "wine/share/wine/wine.inf"
    reference.parent.mkdir(parents=True)
    reference.write_text("Wine INF fixture\n", encoding="utf-8")
    os.utime(reference, (1700000000, 1700000000))
    for name, target in (
        ("wine64.py", executable),
        ("wine64.py", executable.with_name("wineserver")),
        ("launch.py", xenia / "launch.py"),
        ("stock_launcher.py", xenia / "stock_launcher.py"),
    ):
        shutil.copyfile(fixtures / "xenia/executable_fixtures" / name, target)
        target.chmod(0o755)
    prefix = xenia / "prefix"
    history = xenia / "history.jsonl"
    marker = xenia / "launched"
    policy = {
        **environment,
        "GOW_DEBUG": "0",
        "XENIA_FIXTURE_HISTORY": str(history),
        "XENIA_FIXTURE_LAUNCHED": str(marker),
    }
    command = [
        sys.executable,
        "-I",
        "-B",
        str(xenia / "launch.py"),
        str(prefix),
        str(executable),
        str(xenia / "stock_launcher.py"),
        "-system",
        "xbox360",
        "-rom",
        "private guest.iso",
    ]
    for _ in range(2):
        ready = child(command, environment=policy)
        assert ready.returncode == 0, ready.stderr
        assert json.loads(marker.read_bytes())["arguments"] == [
            "-system",
            "xbox360",
            "-rom",
            "private guest.iso",
        ]
        marker.unlink()
    operations = history.read_bytes()
    assert (
        sum(
            json.loads(row)["argv"] == ["wineboot.exe", "--update"]
            for row in operations.splitlines()
        )
        == 1
    )
    registry = (prefix / "system.reg").read_bytes()
    (prefix / "drive_c/windows/system32/drivers/winebus.sys").unlink()
    refused = child(command, environment=policy)
    assert refused.returncode == 1
    assert not marker.exists()
    assert history.read_bytes() == operations
    assert (prefix / "system.reg").read_bytes() == registry
    assert not (prefix / "drive_c/windows/system32/drivers/winebus.sys").exists()


def main() -> None:
    """Run only current installed import/resource and inspected local refusal proof."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "installed",
        "previous-package",
        "project",
        "wheel",
        "workspace",
        "original-record",
        "original-roms",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(namespace=Arguments())
    production_owners(args.installed)
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GOW_", "BATOCERA_GOW_"))
        and key not in {"PYTHONPATH", "PYTHONHOME"}
    }
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    launchers(args, environment)
    media(args, environment)
    resources(args)
    standins(args, environment)
    sys.stdout.write(
        "Installed local emulator/media proof passed; stock-image proof is separate\n"
    )


if __name__ == "__main__":
    main()
