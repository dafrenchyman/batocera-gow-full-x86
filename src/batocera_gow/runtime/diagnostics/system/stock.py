"""Observations of actual installed stock runtime and protected project resources."""

import ctypes
import importlib
import json
import os
import pkgutil
import stat
import subprocess
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.runtime.emulators.media.catalog import (
    emulator_cases,
    load_catalog,
    object_record,
)
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .observations import failure
from .setup import SystemSetup

MAX_METADATA_RECORD_BYTES = 256 * 1024


def stock_duckstation_metadata(setup: SystemSetup) -> dict[str, object]:
    """Retain the helper's complete private record in its mandatory operation."""
    probe = importlib.import_module(
        "batocera_gow.runtime.diagnostics.emulators.metadata.identity"
    )
    operation = setup.evidence.operations[-1]
    operation["duckstation_metadata_entered"] = True
    original: BaseException | None = None
    try:
        return object_record(
            probe.duckstation_identity(
                setup.selection, directory=setup.evidence.directory
            )
        )
    except (
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
        subprocess.SubprocessError,
    ) as error:
        original = error
        raise
    finally:
        try:
            descriptor = os.open(
                setup.evidence.directory / "duckstation-metadata-private.json",
                os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
            )
            with os.fdopen(descriptor, "rb") as stream:
                info = os.fstat(stream.fileno())
                if (
                    not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077
                    or info.st_nlink != 1
                ):
                    message = "Unsafe private DuckStation metadata record"
                    raise RuntimeError(message)  # noqa: TRY301 - retain admission failure alongside helper failure.
                payload = stream.read(MAX_METADATA_RECORD_BYTES + 1)
            if len(payload) > MAX_METADATA_RECORD_BYTES:
                message = "Private DuckStation metadata record exceeds bound"
                raise RuntimeError(message)  # noqa: TRY301 - retain the explicit bound failure alongside helper failure.
            operation["duckstation_metadata"] = object_record(json.loads(payload))
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            operation["duckstation_metadata_failure"] = failure(error)
            if original is None:
                raise
            original.add_note("Mandatory metadata retention failed: " + str(error))


def runtime_modules() -> dict[str, object]:
    """Import every runtime module only from this installed runtime package."""
    package = importlib.import_module("batocera_gow.runtime")
    imported = []
    for module in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        loaded = importlib.import_module(module.name)
        origin = Path(str(loaded.__file__)).resolve()
        if not origin.is_relative_to(RUNTIME_ROOT / "batocera_gow/runtime"):
            message = "Nonpackaged runtime import"
            raise RuntimeError(message)
        imported.append({"module": module.name, "origin": str(origin)})
    return {"modules": imported}


def stock_dependencies(selection: ImageSelection) -> dict[str, object]:
    """Resolve production imports from the actual selected stock installation."""
    dependencies = (
        "PIL.Image",
        "evdev",
        "pyudev",
        "configgen.emulatorlauncher"
        if selection.release == "43.1"
        else "batocera_launch.launch",
        "evmapy",
        "sdl2",
    )
    observed = []
    for name in dependencies:
        loaded = importlib.import_module(name)
        origin = Path(str(loaded.__file__)).resolve()
        if not origin.is_relative_to(Path("/usr")):
            message = "Nonstock production dependency"
            raise RuntimeError(message)
        observed.append({"module": name, "origin": str(origin)})
    return {"dependencies": observed}


def protected_assets() -> dict[str, object]:
    """Require real root-owned non-writable installed project assets."""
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
        "integration.py",
    )
    for name in resources:
        path = RUNTIME_ROOT / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            message = "Missing or writable installed production resource: " + name
            raise RuntimeError(message)
    return {"resources": list(resources)}


def stock_api(setup: SystemSetup) -> dict[str, object]:
    """Call real selected SDL ABIs, launcher admission and DuckStation metadata."""
    contract = StockContract(setup.selection)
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
    for arguments, expected in ((("--help",), 0), ((), 2)):
        completed = setup.command([contract.launcher, *arguments], app=True, timeout=10)
        if completed.returncode != expected:
            message = "Selected stock launcher argument contract differs"
            raise RuntimeError(message)
        codes.append(completed.returncode)
    metadata = stock_duckstation_metadata(setup)
    return {
        "sdl2_version": list(version2),
        "sdl3_version": version3,
        "launcher_help_and_missing_arguments": codes,
        "duckstation_metadata": metadata,
    }


def stock_catalog(selection: ImageSelection) -> dict[str, object]:
    """Use actual selected catalog/resources and stock shortcut declarations."""
    contract = StockContract(selection)
    catalog = load_catalog(
        Path("/usr/share/emulationstation/es_systems.cfg"), selection=selection
    )
    if not Path(contract.launcher_source).is_file():
        message = "Selected stock launcher source unavailable"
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
        expected = (
            ["KEY_LEFTSHIFT", "KEY_ESC"]
            if backend == "libretro"
            else ["KEY_LEFTALT", "KEY_F4"]
        )
        if keys.get("exit") != expected:
            message = "Selected stock exit declaration differs"
            raise RuntimeError(message)
        contexts[backend] = context
    for case in emulator_cases(selection):
        if any(not Path(path).is_file() for path in case.inventory_paths(selection)):
            message = "Selected stock case resource unavailable"
            raise RuntimeError(message)
    return {
        "catalog_id": catalog.catalog_id,
        "catalog_counts_observed": list(catalog.counts()),
        "launcher": contract.launcher,
        "hotkey_contexts": contexts,
        "case_inventory": [case.identifier for case in emulator_cases(selection)],
    }


def successful_command(setup: SystemSetup, argv: Sequence[str]) -> dict[str, object]:
    """Require success from an actual installed command under the app identity."""
    result = setup.command(argv, app=True)
    if result.returncode:
        message = "Installed runtime help/check failed"
        raise RuntimeError(message)
    return {"returncode": result.returncode}
