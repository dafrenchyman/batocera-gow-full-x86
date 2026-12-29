"""Exercise installed input owners and fixed launchers outside the checkout."""

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from importlib import import_module
from pathlib import Path


class Arguments(argparse.Namespace):
    """Require actual installed origins, fixed assets and one private workspace."""

    def __init__(self) -> None:
        """Initialize the explicit proof inputs before parsing."""
        super().__init__()
        self.installed = Path()
        self.assets = Path()
        self.workspace = Path()


def defining_owners(installed: Path) -> None:
    """Reject checkout imports, compatibility modules and nondefining exports."""
    exports = {
        "input.process_pins": ("OwnedProcess", "ProcessTree"),
        "input.sources": ("EventNode", "Source"),
        "input.legacy": ("Broker",),
        "input.lifecycle": ("StockGameLifecycle",),
        "input.final_state": ("FinalKeyboard",),
        "input.shortcut.service": ("StockShortcutService",),
        "input.shortcut.generation": ("StockShortcutGeneration",),
        "input.shortcut.completion": ("GenerationRoute",),
        "input.shortcut.controls": ("SessionControls",),
        "input.shortcut.grant": ("PrivateGrant",),
        "input.worker.lifecycle": ("StockLifecycle",),
        "input.worker.legacy": ("Worker",),
        "input.confinement": ("confine_service", "attest_service_confinement"),
    }
    for suffix, symbols in exports.items():
        name = "batocera_gow.runtime." + suffix
        module = import_module(name)
        assert module.__file__ is not None
        assert Path(module.__file__).resolve().is_relative_to(installed)
        for symbol in symbols:
            assert getattr(module, symbol).__module__ == name
    for old in (
        "input_transport",
        "legacy_input",
        "stock_shortcut_service",
        "stock_shortcut_worker",
        "stock_hotkeys",
        "input_worker",
        "native_stock_lifecycle",
        "stock_game_hook",
        "stock_game_receipt",
        "native_ordinary",
        "native_gamepad",
        "udev_input",
        "wolf_udev",
        "x11_input",
        "transport_input_events",
    ):
        assert importlib.util.find_spec("batocera_gow.runtime." + old) is None
    assert not any(
        name.startswith("batocera_gow.runtime.diagnostics")
        or name
        in {
            "batocera_gow.runtime.native_diagnostics",
            "batocera_gow.runtime.native_keyboard",
            "batocera_gow.runtime.native_transport_diagnostic",
        }
        for name in sys.modules
    )


def launchers(args: Arguments) -> None:
    """Run byte-identical launcher copies only through harmless CLI/refusal roles."""
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    checks: tuple[tuple[str, list[str], int, bytes], ...] = (
        ("stock_shortcut_service.py", ["--help"], 0, b"start,stop,clear"),
        ("stock_shortcut_service.py", ["not-a-command"], 2, b"invalid choice"),
        ("stock_shortcut_worker.py", ["--help"], 0, b"values"),
        ("stock_shortcut_worker.py", ["missing"], 2, b"expected channelFD"),
        ("stock_hotkeys.py", ["--help"], 0, b"groups"),
        ("stock_hotkeys.py", [], 2, b"required"),
        ("input_worker.py", ["0", "0", "0"], 1, b"non-root worker identity required"),
        ("stock_game_hook.py", ["--admission"], 0, b"gow-stock-game-hook-admitted"),
    )
    for filename, arguments, expected_status, expected in checks:
        original = args.assets / filename
        copied = args.workspace / filename
        if not copied.exists():
            shutil.copy2(original, copied)
        assert copied.read_bytes() == original.read_bytes()
        result = subprocess.run(  # noqa: S603 - fixed copied launcher and closed harmless roles.
            [sys.executable, "-I", "-B", str(copied), *arguments],
            cwd=args.workspace,
            env=environment,
            capture_output=True,
            timeout=5,
            check=False,
        )
        assert result.returncode == expected_status, (filename, result.stderr)
        assert expected in result.stdout + result.stderr, filename
        if expected_status == 0:
            assert result.stderr == b"", filename


def main() -> None:
    """Observe installed defining imports and commands without device authority."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = Arguments()
    parser.parse_args(namespace=args)
    installed = args.installed.resolve(strict=True)
    assert Path.cwd().resolve().is_relative_to(args.workspace.parent.resolve())
    args.workspace.mkdir(mode=0o700)
    defining_owners(installed)
    launchers(args)
    sys.stdout.write("installed input owners and fixed launcher refusals passed\n")


if __name__ == "__main__":
    main()
