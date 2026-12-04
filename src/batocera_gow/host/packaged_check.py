"""Ephemeral stock-image checker executed through stock Python stdin."""

import ctypes
import importlib
import importlib.util
import json
import os
import pkgutil
import subprocess
import sys
from pathlib import Path

from batocera_gow.runtime.media_catalog import (
    emulator_cases,
    load_catalog,
    object_record,
)
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract


def _runtime_modules(root: Path) -> list[str]:
    """Import every installed runtime module without a host implementation."""
    package = importlib.import_module("batocera_gow.runtime")
    imported = []
    for module in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        loaded = importlib.import_module(module.name)
        origin = Path(str(loaded.__file__)).resolve()
        if not origin.is_relative_to(root / "batocera_gow/runtime"):
            message = "Nonpackaged runtime import"
            raise RuntimeError(message)
        imported.append(module.name)
    importlib.import_module("batocera_gow.runtime.runtime").initialize_library_cache()
    return imported


def _stock_dependencies(launcher: str) -> tuple[str, ...]:
    """Resolve required production imports only from the stock Python installation."""
    dependencies = (
        "PIL.Image",
        "evdev",
        "pyudev",
        launcher,
        "evmapy",
        "sdl2",
    )
    for name in dependencies:
        loaded = importlib.import_module(name)
        if not Path(str(loaded.__file__)).resolve().is_relative_to(Path("/usr")):
            message = "Nonstock production dependency"
            raise RuntimeError(message)
    return dependencies


def _state_checks(selection: ImageSelection) -> list[str]:
    """Exercise real stock population only in this owned no-bind check container."""
    runtime = importlib.import_module("batocera_gow.runtime.runtime")
    home = Path("/home/retro")
    if home.exists() and any(home.iterdir()):
        message = "Packaged state check requires an empty disposable home"
        raise RuntimeError(message)
    home.mkdir(parents=True, exist_ok=True)
    state = runtime.StateInitializer(1000, 1000, home, selection=selection)
    command = [str(Path("/opt/gow-full-x86/init-state.sh"))]
    subprocess.run(  # noqa: S603 - installed launcher in an owned no-bind container.
        command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    before = state.marker.read_bytes(), state.marker.stat().st_ino
    subprocess.run(  # noqa: S603 - same production initialization, repeated unchanged.
        command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    if (state.marker.read_bytes(), state.marker.stat().st_ino) != before:
        message = "Repeated state initialization changed ownership evidence"
        raise RuntimeError(message)
    other = (
        ImageSelection("44", "v3", "stock-labwc")
        if selection.release == "43.1"
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    for uid, selected in ((1000, other), (1001, selection)):
        try:
            runtime.StateInitializer(uid, 1000, home, selection=selected).run()
        except RuntimeError:
            pass
        else:
            message = "Foreign release/account state was accepted"
            raise RuntimeError(message)
        if (state.marker.read_bytes(), state.marker.stat().st_ino) != before:
            message = "Foreign state check mutated the existing home"
            raise RuntimeError(message)
    return [
        "fresh-stock-population",
        "repeat-preservation",
        "foreign-release-refusal",
        "foreign-account-refusal",
    ]


def _configuration_checks(selection: ImageSelection) -> list[str]:
    """Verify production startup refuses bad config without relabeling its home."""
    root = Path("/opt/gow-full-x86")
    config = root / "image-selection.json"
    marker = Path("/home/retro/.gow-full-x86-state.json")
    before = marker.read_bytes(), marker.stat().st_ino
    original = config.read_bytes()
    other = (
        ImageSelection("44", "v3", "stock-labwc")
        if selection.release == "43.1"
        else ImageSelection("43.1", "generic", "xwayland-openbox")
    )
    cases = {
        "missing": None,
        "malformed": b"{",
        "nonobject": b"[]",
        "unsupported": (
            b'{"release":"44","cpu_variant":"generic","display_backend":"stock-labwc"}'
        ),
        "wrong-stock-release": json.dumps(other.record()).encode(),
    }
    try:
        for name, value in cases.items():
            config.unlink()
            if value is not None:
                config.write_bytes(value)
                config.chmod(0o644)
            checked = subprocess.run(  # noqa: S603 - unchanged installed production main.
                [sys.executable, str(root / "runtime.py"), "init-state"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=60,
            )
            if (
                checked.returncode == 0
                or (marker.read_bytes(), marker.stat().st_ino) != before
            ):
                message = (
                    "Invalid startup configuration changed or accepted state: " + name
                )
                raise RuntimeError(message)
            config.write_bytes(original)
    finally:
        config.write_bytes(original)
        config.chmod(0o644)
    missing = subprocess.run(  # noqa: S603 - invalid PATH tests real prerequisite refusal.
        [sys.executable, str(root / "runtime.py"), "check"],
        env={**os.environ, "PATH": "/nonexistent"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
        timeout=60,
    )
    if missing.returncode == 0 or (marker.read_bytes(), marker.stat().st_ino) != before:
        message = "Unavailable prerequisites were accepted or changed state"
        raise RuntimeError(message)
    checks = [*cases, "unavailable-prerequisites"]
    if selection.release == "44":
        refused = subprocess.run(  # noqa: S603 - installed, explicitly unsupported session.
            [sys.executable, str(root / "runtime.py"), "session"],
            capture_output=True,
            check=False,
            timeout=10,
        )
        if (
            refused.returncode != 1
            or b"Configured stock LabWC cannot use the Xwayland/Openbox session path"
            not in refused.stderr
            or (marker.read_bytes(), marker.stat().st_ino) != before
        ):
            message = "Wrong display-backend session was accepted or changed state"
            raise RuntimeError(message)
        checks.append("wrong-display-backend-session-refusal")
    return checks


def _stock_api_checks(selection: ImageSelection) -> dict[str, object]:
    """Exercise selected stock ABIs and bounded command admission, without a session."""
    contract = StockContract(selection)
    sdl2 = ctypes.CDLL(contract.sdl2)
    sdl2.SDL_GetVersion.argtypes = [ctypes.c_void_p]
    sdl2.SDL_GetVersion.restype = None
    version2 = (ctypes.c_uint8 * 3)()
    sdl2.SDL_GetVersion(version2)
    sdl3 = ctypes.CDLL(contract.sdl3)
    sdl3.SDL_GetVersion.argtypes = []
    sdl3.SDL_GetVersion.restype = ctypes.c_int
    version3 = sdl3.SDL_GetVersion()
    if (version2[0], version3 // 1_000_000) != (2, 3):
        message = "Selected stock SDL ABI version differs"
        raise RuntimeError(message)
    codes = []
    for arguments, expected in ((["--help"], 0), ([], 2)):
        completed = subprocess.run(  # noqa: S603 - selected verified stock launcher.
            [contract.launcher, *arguments],
            check=False,
            capture_output=True,
            timeout=10,
        )
        if completed.returncode != expected:
            message = "Selected stock launcher argument contract differs"
            raise RuntimeError(message)
        codes.append(completed.returncode)
    probe = importlib.import_module("batocera_gow.runtime.diagnostics.emulator_probe")
    return {
        "sdl2_version": list(version2),
        "sdl3_version": version3,
        "launcher_help_and_missing_arguments": codes,
        "duckstation_metadata": probe.duckstation_identity(selection),
    }


def _qualification_stock(selection: ImageSelection) -> dict[str, object]:
    """Exercise the installed selected catalog and stock shortcut declaration APIs."""
    contract = StockContract(selection)
    catalog = load_catalog(
        Path("/usr/share/emulationstation/es_systems.cfg"), selection=selection
    )
    launcher = Path(contract.launcher_source)
    if not launcher.is_file():
        message = "Selected stock launcher unavailable"
        raise RuntimeError(message)
    contexts: dict[str, object] = {}
    for backend, class_name in (
        ("libretro", "LibretroGenerator"),
        ("duckstation", "DuckstationGenerator"),
        ("xemu", "XemuGenerator"),
    ):
        if contract.legacy:
            module = importlib.import_module(
                f"configgen.generators.{backend}.{backend}Generator"
            )
            context: object = getattr(module, class_name)().getHotkeysContext()
        else:
            context = contract.hotkey_context(backend)
        keys = object_record(object_record(context)["keys"])
        expected_exit = (
            ["KEY_LEFTSHIFT", "KEY_ESC"]
            if backend == "libretro"
            else ["KEY_LEFTALT", "KEY_F4"]
        )
        if keys.get("exit") != expected_exit:
            message = "Selected stock exit declaration differs"
            raise RuntimeError(message)
        contexts[backend] = context
    for case in emulator_cases(selection):
        if any(not Path(path).is_file() for path in case.inventory_paths(selection)):
            message = "Selected stock case inventory unavailable"
            raise RuntimeError(message)
    return {
        "catalog_id": catalog.catalog_id,
        "catalog_counts": list(catalog.counts()),
        "launcher": contract.launcher,
        "launcher_source": str(launcher),
        "hotkey_contexts": contexts,
        "case_inventory": [case.identifier for case in emulator_cases(selection)],
    }


def check() -> dict[str, object]:
    """Check actual production resources and supported commands, never fake help."""
    root = Path("/opt/gow-full-x86")
    selection = ImageSelection.load(root / "image-selection.json")
    if (
        Path.cwd() != root
        or sys.version_info[:2] != selection.python_minor
        or os.environ.get("PYTHONPATH")
    ):
        message = "Stock packaged interpreter context required"
        raise RuntimeError(message)
    imported = _runtime_modules(root)
    dependencies = _stock_dependencies(
        "configgen.emulatorlauncher"
        if selection.release == "43.1"
        else "batocera_launch.launch"
    )
    resources = (
        "alsa.conf",
        "bridge.env",
        "image-selection.json",
        "stock-share.tar",
        "suite-gamepad.json",
        "suite-es-input.cfg",
        "es_systems_gow_duckstation.cfg",
        "emulator-wrappers/duckstation-qt",
        "duckstation_launcher.py",
        "es_systems_gow_xenia.cfg",
        "xenia_launcher.py",
        "check-runtime.sh",
        "runtime.py",
    )
    for name in resources:
        path = root / name
        info = path.stat()
        if not path.is_file() or info.st_uid != 0 or info.st_mode & 0o022:
            message = "Missing or writable production resource"
            raise RuntimeError(message)
    for command in (
        [sys.executable, str(root / "runtime.py"), "--help"],
        [str(root / "check-runtime.sh")],
    ):
        subprocess.run(  # noqa: S603 - fixed packaged executables, no shell or operator command.
            command,
            check=True,
            timeout=60,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    state_checks = _state_checks(selection)
    configuration_checks = _configuration_checks(selection)
    qualification_stock = _qualification_stock(selection)
    return {
        "status": "passed",
        "runtime_modules": imported,
        "stock_dependencies": list(dependencies),
        "resources": list(resources),
        "supported_smoke": ["runtime-help", "check-runtime"],
        "state_checks": state_checks,
        "configuration_refusals": configuration_checks,
        "python": ".".join(str(value) for value in sys.version_info[:3]),
        "stock_api_checks": _stock_api_checks(selection),
        "selection": selection.record(),
        "qualification_stock": qualification_stock,
    }


def main() -> int:
    """Emit fixed sanitized outcomes without import errors or private paths."""
    try:
        result = check()
    except (
        ImportError,
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        subprocess.SubprocessError,
    ):
        sys.stdout.write(json.dumps({"status": "failed"}) + "\n")
        return 1
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
