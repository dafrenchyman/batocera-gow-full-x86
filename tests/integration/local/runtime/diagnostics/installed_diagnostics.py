"""Check noneditable diagnostic owners and fixed launcher refusals without input.

Run outside the checkout with isolated installed Python. Only private copied
launchers and short-lived owned refusal/help children are allocated. No display,
bus, device, stock process or production userdata is selected.
"""

import argparse
import importlib.util
import json
import os
import pkgutil
import shutil
import subprocess
import sys
from importlib import import_module
from pathlib import Path


class Arguments(argparse.Namespace):
    """Require installed package, fixed asset and exclusive private workspace paths."""

    def __init__(self) -> None:
        """Initialize values populated by the required parser arguments."""
        super().__init__()
        self.installed = Path()
        self.assets = Path()
        self.workspace = Path()
        self.parent_original: Path | None = None


def owners(installed: Path) -> None:
    """Require actual feature modules under the wheel and absent obsolete owners."""
    prefix = "batocera_gow.runtime.diagnostics."
    for feature in ("frontend", "input", "parent_input"):
        package = import_module(prefix + feature)
        assert package.__file__ is not None
        assert Path(package.__file__).resolve().is_relative_to(installed)
        for info in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
            module = import_module(info.name)
            assert module.__file__ is not None
            assert Path(module.__file__).resolve().is_relative_to(installed)
    for old in (
        "native_diagnostics",
        "native_checks",
        "native_frontend",
        "native_keyboard",
        "native_transport_consumer",
        "native_transport_diagnostic",
        "integration_parent",
        "diagnostics.transport_probe",
        "diagnostics.native_transport_probe",
        "diagnostics.transport_probe_entrypoint",
        "diagnostics.labwc_pointer",
        "diagnostics.parent_input_stock",
        "diagnostics.parent_input_records",
    ):
        assert importlib.util.find_spec("batocera_gow.runtime." + old) is None
    parent = import_module(prefix + "parent_input")
    assert not hasattr(parent, "main")
    assert not hasattr(parent, "client")
    definitions = {
        "frontend.native_observation": ("observe_frontend",),
        "frontend.native_capture": ("capture_native",),
        "input.keyboard.diagnostic": ("KeyboardDiagnostic",),
        "input.receiver.probe": ("Probe",),
        "input.receiver.native": ("NativeProbe",),
        "input.receiver.x11_receiver": ("Receiver",),
        "input.transport.diagnostic": ("TransportDiagnostic",),
        "parent_input.session": ("StockSession",),
        "parent_input.startup": ("parent_recipe", "session_for", "settled"),
    }
    for suffix, names in definitions.items():
        module = import_module(prefix + suffix)
        for name in names:
            assert getattr(module, name).__module__ == module.__name__


def child(
    command: list[str], *, environment: dict[str, str], data: bytes = b""
) -> subprocess.CompletedProcess[bytes]:
    """Keep help/refusal output bounded by each owned child's finite timeout."""
    return subprocess.run(  # noqa: S603 - fixed installed help/refusal commands only.
        command,
        input=data,
        capture_output=True,
        env=environment,
        timeout=5,
        check=False,
    )


def launchers(args: Arguments) -> None:
    """Run unchanged installed launcher bytes only before resource admission."""
    environment = dict(os.environ)
    for key in (
        "PYTHONPATH",
        "DISPLAY",
        "XAUTHORITY",
        "WAYLAND_DISPLAY",
        "DBUS_SESSION_BUS_ADDRESS",
        "GOW_NATIVE_RESULTS",
        "GOW_NATIVE_LEASE",
        "GOW_NATIVE_FRONTEND_TIMEOUT",
        "GOW_NATIVE_KEYBOARD_CONTROL",
        "GOW_INPUT_TRIAL_GATE",
        "GOW_INPUT_TRIAL_RESULTS",
    ):
        environment.pop(key, None)
    copied = args.workspace / "launchers"
    copied.mkdir(mode=0o700)
    for filename in (
        "native_diagnostics.py",
        "native_frontend.py",
        "native_checks.py",
        "transport_probe.py",
        "parent_input_probe.py",
    ):
        source = args.assets / filename
        target = copied / filename
        shutil.copyfile(source, target)
        assert target.read_bytes() == source.read_bytes()
    cases: tuple[tuple[str, list[str], int, bytes], ...] = (
        (
            "native_diagnostics.py",
            [],
            1,
            b"Expected inspect or frontend diagnostic mode",
        ),
        ("native_frontend.py", [], 1, b"GOW_NATIVE_FRONTEND_TIMEOUT"),
        ("parent_input_probe.py", ["--help"], 0, b"usage:"),
    )
    for filename, arguments, status, expected in cases:
        result = child(
            command=[sys.executable, "-I", "-B", str(copied / filename), *arguments],
            environment=environment,
        )
        assert result.returncode == status
        assert expected in (result.stdout if status == 0 else result.stderr)
    reader = child(
        command=[
            sys.executable,
            "-I",
            "-B",
            str(copied / "native_checks.py"),
            "unknown",
        ],
        environment=environment,
        data=b"{}",
    )
    assert reader.returncode == 0
    assert reader.stderr == b""
    envelope = json.loads(reader.stdout)
    assert envelope["ok"] is False
    assert envelope["inspection_failure"]["exception_class"] == "ValueError"
    keyboard = child(
        command=[
            sys.executable,
            "-I",
            "-B",
            "-m",
            "batocera_gow.runtime.diagnostics.input.keyboard.entrypoint",
            "refuse",
        ],
        environment=environment,
    )
    assert keyboard.returncode == 1
    assert keyboard.stdout == b""
    assert b"Only fixed keyboard internal roles are supported" in keyboard.stderr
    consumer = child(
        command=[
            sys.executable,
            "-I",
            "-B",
            "-m",
            "batocera_gow.runtime.diagnostics.input.receiver.sdl_consumer",
            "--help",
        ],
        environment=environment,
    )
    assert consumer.returncode == 0
    assert b"usage:" in consumer.stdout
    assert consumer.stderr == b""
    # Refuse rather than risk admitting any resident stock selection on this host.
    assert not Path("/opt/gow-full-x86/image-selection.json").exists()
    transport = child(
        command=[sys.executable, "-I", "-B", str(copied / "transport_probe.py")],
        environment=environment,
    )
    assert transport.returncode == 1
    assert transport.stdout == b""
    report = json.loads(transport.stderr)
    assert report["status"] == "failed"
    assert report["cases"] == []
    assert len(report["not_run_cases"]) == 5
    assert report["errors"]
    assert report["sources"] == []
    assert report["evmapy_processes"] == []


def original_parent(path: Path) -> None:
    """Reopen actual pre-cutover producer bytes without changing their node IDs."""
    from batocera_gow.host.qualification.parent_evidence import retained_parent_input  # noqa: PLC0415 - optional host saved-reader proof follows installed runtime checks.

    before = {
        item.relative_to(path.parent): item.read_bytes()
        for item in path.parent.rglob("*")
        if item.is_file()
    }
    original = json.loads(path.read_bytes())
    result = retained_parent_input(
        path=path, image=original["image"], build_id=original["build_id"]
    )
    assert result["status"] == "passed"
    candidates = list((path.parent / "cases").rglob("candidate.json"))
    assert len(candidates) == 12
    assert all(
        json.loads(candidate.read_bytes())["nodeid"].startswith(
            "tests/integration/runtime/test_parent_input.py::"
        )
        for candidate in candidates
    )
    assert before == {
        item.relative_to(path.parent): item.read_bytes()
        for item in path.parent.rglob("*")
        if item.is_file()
    }


def main() -> None:
    """Observe installed origins and real fixed-launcher help/refusal boundaries."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--parent-original", type=Path)
    args = parser.parse_args(namespace=Arguments())
    assert os.getuid() != 0
    owners(args.installed.resolve(strict=True))
    args.workspace.mkdir(mode=0o700)
    launchers(args)
    if args.parent_original is not None:
        original_parent(args.parent_original)
    sys.stdout.write("Installed diagnostic owners and fixed launcher refusals passed\n")


if __name__ == "__main__":
    main()
