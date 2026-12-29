"""Check installed builder imports, commands and shared durable output records."""

import argparse
import importlib
import io
import json
import pkgutil
import runpy
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path


class Arguments(argparse.Namespace):
    """Exact noneditable installation, interpreter and private scratch paths."""

    installed: Path = Path()
    workspace: Path = Path()
    python_version: str = ""


def commands() -> None:
    """Execute actual installed CLI help and required-input refusals without tools."""
    original = sys.argv
    try:
        for module in (
            "batocera_gow.builder.stock.commands",
            "batocera_gow.builder.inventory.cli",
        ):
            for tail, expected in ((["--help"], 0), ([], 2)):
                sys.argv = [module, *tail]
                stdout, stderr = io.StringIO(), io.StringIO()
                code: object = None
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    try:
                        runpy.run_module(module, run_name="__main__")
                    except SystemExit as error:
                        code = error.code
                assert code == expected
                assert "usage:" in (
                    stdout.getvalue() if expected == 0 else stderr.getvalue()
                )
                if expected:
                    assert "required" in stderr.getvalue()
    finally:
        sys.argv = original


def records(workspace: Path) -> None:
    """Replace tiny private records and preserve an operator symlink's target."""
    # The explicit noneditable target is admitted before importing application code.
    from batocera_gow.host.output.records import atomic_record, read_record  # noqa: PLC0415

    path = workspace / "record.json"
    atomic_record(path, {"schema": 1, "attempt": "first"})
    assert read_record(path) == {"schema": 1, "attempt": "first"}
    assert path.stat().st_mode & 0o777 == 0o600
    first = path.stat().st_ino
    atomic_record(path, {"schema": 1, "attempt": "second"})
    assert read_record(path) == {"schema": 1, "attempt": "second"}
    assert path.stat().st_ino != first
    operator = workspace / "operator"
    operator.write_bytes(b"unchanged operator bytes")
    linked = workspace / "linked.json"
    linked.symlink_to(operator)
    refusal: str | None = None
    try:
        atomic_record(linked, {"must": "refuse"})
    except ValueError as error:
        refusal = str(error)
    assert refusal is not None
    assert "symlink" in refusal
    assert linked.is_symlink()
    assert operator.read_bytes() == b"unchanged operator bytes"
    assert not list(workspace.glob("*.partial-*"))


def main() -> None:
    """Run only on the selected interpreter and installed wheel in empty scratch."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--python-version", required=True)
    args = Arguments()
    _ = parser.parse_args(namespace=args)
    assert ".".join(map(str, sys.version_info[:3])) == args.python_version
    installed = args.installed.resolve(strict=True)
    assert args.workspace.is_dir()
    assert not any(args.workspace.iterdir())
    sys.path.insert(0, str(installed))
    builder = importlib.import_module("batocera_gow.builder")
    for entry in pkgutil.walk_packages(builder.__path__, builder.__name__ + "."):
        if entry.name not in (
            "batocera_gow.builder.stock.commands",
            "batocera_gow.builder.inventory.cli",
        ):
            importlib.import_module(entry.name)
    commands()
    records(args.workspace)
    imported = []
    for name, module in sys.modules.items():
        if name == "batocera_gow" or name.startswith("batocera_gow."):
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(installed)
            imported.append(name)
    assert "batocera_gow.host.output.records" in imported
    assert not any(
        name.startswith("batocera_gow.host.output.references") for name in imported
    )
    sys.stdout.write(
        json.dumps(
            {
                "python": sys.version,
                "installed_modules": len(imported),
                "commands": "passed",
                "records": "passed",
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
