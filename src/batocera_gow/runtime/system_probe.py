"""Installed device-free stock/startup probes selected by the shared dispatcher.

Only this fixed adapter bypasses normal session initialization. It owns no
Docker socket, devices, media or host implementation, and proves no game path.
"""

import base64
import ctypes
import importlib
import json
import os
import pkgutil
import stat
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path

from . import system_timing, system_windows_sdl, system_winebus
from .integration_cases import CaseDefinition
from .media_catalog import emulator_cases, load_catalog, object_record
from .resources import RUNTIME_ROOT, publish_json
from .runtime import HOME
from .selection import ImageSelection
from .stock_contract import StockContract
from .system_state import (
    CONFIGURATION,
    REFUSALS,
    configuration_refusals,
    initialize,
    lifecycle,
    userdata_refusals,
)
from .system_support import (
    APP_UMASK,
    MAX_OPERATIONS,
    MAX_STREAM_BYTES,
    ProbeEvidence,
    SystemSetup,
    failure,
    mount_record,
)

PACKAGED_STEPS = (
    "installed-runtime-imports",
    "stock-dependencies",
    "protected-assets",
    "runtime-help",
    "runtime-check",
    "stock-api",
    "stock-catalog-shortcuts",
)

MAX_METADATA_RECORD_BYTES = 256 * 1024
STOCK_PYTHON = "/usr/bin/python3"


def stock_duckstation_metadata(setup: SystemSetup) -> dict[str, object]:
    """Retain the helper's complete private record in its mandatory operation."""
    probe = importlib.import_module("batocera_gow.runtime.diagnostics.emulator_probe")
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


def expected_steps(identifier: str, selection: ImageSelection) -> tuple[str, ...]:
    """Return finite required substeps, not caller-generated parameter grids."""
    if identifier == "system/packaged-runtime":
        return PACKAGED_STEPS
    if identifier == "system/userdata-lifecycle":
        return (
            "fresh-stock-population",
            "repeat-user-preservation",
            "preexisting-libraries",
        )
    if identifier == "system/userdata-refusals":
        return REFUSALS
    if identifier == "system/configuration-refusals":
        return (
            *CONFIGURATION,
            *(("legacy-session-backend",) if selection.release == "44" else ()),
        )
    if identifier in system_winebus.LEAVES or identifier in system_windows_sdl.LEAVES:
        return system_winebus.LEAVES.get(identifier, system_windows_sdl.STEPS)
    if identifier.startswith("system/timing/"):
        return system_timing.timing_steps(identifier)
    message = "Unknown installed system probe"
    raise ValueError(message)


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


def application_context() -> dict[str, object]:
    """Observe effective credentials/policy at the real post-setpriv exec boundary."""
    status = dict(
        line.split(":", 1)
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines()
        if ":" in line
    )
    mask = os.umask(0o022)
    os.umask(mask)
    return {
        "uid": os.getuid(),
        "gid": os.getgid(),
        "groups": os.getgroups(),
        "home": os.environ.get("HOME"),
        "cwd": str(Path.cwd()),
        "python": sys.version,
        "executable": sys.executable,
        "python_minor": list(sys.version_info[:2]),
        "no_new_privs": status["NoNewPrivs"].strip(),
        "cap_eff": status["CapEff"].strip(),
        "umask": mask,
        "home_mount": mount_record(Path(os.environ["HOME"])),
    }


def write_home_execution_probe(path: Path, interpreter: str) -> None:
    """Exclusively copy the installed stdlib observer with the selected shebang."""
    source = Path(__file__).with_name("system_exec_probe.py").read_bytes()
    with path.open("xb") as stream:
        stream.write(
            b"#!" + os.fsencode(interpreter) + b"\n" + source.partition(b"\n")[2]
        )


def validate_home_execution_probe(
    payload: bytes, context: Mapping[str, object]
) -> dict[str, object]:
    """Require actual direct-exec metadata to match the checked app context."""
    value = object_record(json.loads(payload))
    expected = {
        key: context[key]
        for key in (
            "uid",
            "gid",
            "groups",
            "home",
            "cwd",
            "executable",
            "python",
            "python_minor",
        )
    }
    if value != expected:
        message = "Owned application home execution context differs"
        raise RuntimeError(message)
    return value


def validate_application_paths(
    setup: SystemSetup, context: Mapping[str, object]
) -> Path:
    """Join real child HOME/cwd/mount observations to trusted initialized userdata."""
    if setup.active_home is None:
        message = "Application context requires initialized owned userdata"
        raise RuntimeError(message)
    home = Path(setup.environment["HOME"])
    expected_mount = mount_record(home)
    target_mount = mount_record(setup.active_home)
    info = setup.active_home.stat()
    setup.observed["application_expected"] = {
        "account_home": str(HOME),
        "environment_home": str(home),
        "active_home": str(setup.active_home),
        "cwd": str(RUNTIME_ROOT),
        "home_mount": expected_mount,
    }
    if (
        target_mount["resolved"] != str(setup.active_home)
        or expected_mount["resolved"] != str(setup.active_home)
        or expected_mount["executable"] is not True
        or not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (setup.uid, setup.gid)
    ):
        message = "Configured application home is not the active owned userdata home"
        raise RuntimeError(message)
    if (
        context.get("home") != str(home)
        or context.get("cwd") != str(RUNTIME_ROOT)
        or context.get("home_mount") != expected_mount
    ):
        message = "Actual application home/cwd differs"
        raise RuntimeError(message)
    return setup.active_home


def verify_application(setup: SystemSetup) -> dict[str, object]:
    """Verify actual identity/environment, executable home and adopted-child reap."""
    result = setup.command(
        [STOCK_PYTHON, "-m", "batocera_gow.runtime.system_probe", "context"],
        app=True,
        timeout=10,
    )
    if result.returncode != 0:
        message = "Application fixture context child failed"
        raise RuntimeError(message)
    value = object_record(json.loads(result.stdout))
    if (
        value.get("uid"),
        value.get("gid"),
        value.get("groups"),
        value.get("umask"),
        value.get("no_new_privs"),
        value.get("cap_eff"),
    ) != (setup.uid, setup.gid, [setup.gid], 0o022, "1", "0000000000000000"):
        message = "Actual application privilege-drop context differs"
        raise RuntimeError(message)
    active_home = validate_application_paths(setup, value)
    if (
        value.get("executable") != STOCK_PYTHON
        or value.get("python_minor") != list(setup.selection.python_minor)
        or not isinstance(value.get("python"), str)
    ):
        message = "Actual application selected stock interpreter differs"
        raise RuntimeError(message)
    executable = active_home / ".system-probe-exec"
    write_home_execution_probe(executable, STOCK_PYTHON)
    try:
        os.chown(executable, setup.uid, setup.gid)
        executable.chmod(0o700)
        checked = setup.command([str(executable)], app=True, timeout=10)
        if checked.returncode:
            message = "Owned application home execution failed"
            raise RuntimeError(message)
        home_execution = validate_home_execution_probe(checked.stdout, value)
    finally:
        executable.unlink()
    adopted = setup.command(
        [
            STOCK_PYTHON,
            "-m",
            "batocera_gow.runtime.system_probe",
            "adoption-child",
        ],
        app=True,
        timeout=10,
    )
    if adopted.returncode:
        message = "Owned adoption fixture child failed"
        raise RuntimeError(message)
    setup.observed["app_context"] = value
    setup.observed["home_execution"] = home_execution
    setup.observed["adoption_fixture"] = (
        "direct-child-exited-and-grandchild-pipe-EOF-before-production-reap"
    )
    return value


def successful_command(setup: SystemSetup, argv: Sequence[str]) -> dict[str, object]:
    """Require success from an actual installed command under the app identity."""
    result = setup.command(argv, app=True)
    if result.returncode:
        message = "Installed runtime help/check failed"
        raise RuntimeError(message)
    return {"returncode": result.returncode}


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
    elif identifier in system_winebus.LEAVES:
        system_winebus.run_case(identifier=identifier, setup=setup, step=step)
    elif identifier in system_windows_sdl.LEAVES:
        system_windows_sdl.run_case(identifier=identifier, setup=setup, step=step)
    elif identifier.startswith("system/timing/"):
        system_timing.timing_cases(setup, step, identifier)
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


def validate_state_observation(
    identifier: str, name: str, observed: dict[str, object]
) -> None:
    """Require the recorded comparison/refusal, not only a named passing row."""
    if identifier in system_winebus.LEAVES:
        system_winebus.validate_observation(name, observed)
        return
    if identifier.startswith("system/timing/"):
        system_timing.validate_timing_observation(name, observed)
        return
    if identifier == "system/userdata-lifecycle" and name == "fresh-stock-population":
        phases = observed.get("phases")
        marker = object_record(observed.get("marker"))
        if (
            not isinstance(phases, list)
            or not phases
            or any(
                object_record(phase).get("marker_exists") is not False
                for phase in phases
            )
            or marker.get("kind") != "file"
            or not marker.get("bytes_base64")
            or not isinstance(observed.get("seed"), dict)
        ):
            message = "Fresh stock population/final-marker observations absent"
            raise ValueError(message)
        return
    if identifier in (
        "system/userdata-lifecycle",
        "system/userdata-refusals",
        "system/configuration-refusals",
    ):
        before = observed.get("before")
        if (
            not isinstance(before, dict)
            or not before
            or before != observed.get("after")
            or observed.get("equal") is not True
        ):
            message = "Required protected-state comparison absent or changed"
            raise ValueError(message)
    if identifier == "system/userdata-refusals":
        expected = observed.get("expected")
        refusal = object_record(observed.get("refusal"))
        if (
            not isinstance(expected, str)
            or not expected
            or refusal.get("class") != "RuntimeError"
            or expected not in str(refusal.get("message"))
        ):
            message = "Named production state refusal absent"
            raise ValueError(message)
    if identifier == "system/configuration-refusals" and (
        observed.get("returncode") != 1 or not observed.get("diagnostic")
    ):
        message = "Named installed configuration refusal absent"
        raise ValueError(message)


def _validate_metadata_operation(operation: dict[str, object]) -> None:
    """Require embedded raw helper facts even when parsing or behavior failed."""
    if operation.get("duckstation_metadata_entered") is not True:
        if operation.get("name") == "stock-api" and operation.get("status") == "passed":
            message = "Mandatory original DuckStation metadata record absent"
            raise ValueError(message)
        return
    metadata = object_record(operation.get("duckstation_metadata"))
    if (
        metadata.get("schema") != 1
        or metadata.get("role") != "duckstation"
        or metadata.get("requested_argv") != ["/usr/bin/duckstation-qt", "-version"]
        or operation.get("duckstation_metadata_failure") is not None
    ):
        message = "Mandatory original DuckStation metadata record absent"
        raise ValueError(message)
    for channel in ("stdout", "stderr"):
        payload = metadata.get(channel + "_base64")
        state = object_record(metadata.get(channel + "_state"))
        if (
            not isinstance(payload, str)
            or len(base64.b64decode(payload, validate=True)) > MAX_STREAM_BYTES
            or state.get("truncated") is not False
            or state.get("overflow") is not False
            or state.get("read_failed") is not False
            or state.get("eof") is not True
            or metadata.get(channel + "_eof") is not True
        ):
            message = "Mandatory original DuckStation metadata output incomplete"
            raise ValueError(message)
    identities = [metadata.get(key) for key in ("pid", "parent", "start")]
    if metadata.get("pid") is not None and (
        metadata.get("process_coverage") != "observed"
        or any(
            type(value) is not int or not isinstance(value, int) or value <= 0
            for value in identities
        )
        or metadata.get("exit_observed") is not True
        or type(metadata.get("returncode")) is not int
    ):
        message = "Owned DuckStation metadata child identity or exit absent"
        raise ValueError(message)


def _validate_winebus_substeps(
    identifier: str, substeps: Sequence[object], selection: ImageSelection
) -> None:
    wine = StockContract(selection).wine
    identity: object = None
    for raw in substeps:
        row = object_record(raw)
        name = str(row["name"])
        observed = object_record(row["observed"])
        if name == "independent-cold-boundary":
            flush = object_record(observed.get("flush"))
            if flush.get("argv") != [str(Path(wine).with_name("wineserver")), "-w"]:
                message = "Wine cold boundary used a different selected server"
                raise ValueError(message)
            continue
        if observed.get("wine") != wine:
            message = "Wine observation used a different selected interpreter"
            raise ValueError(message)
        if identifier == "system/winebus-lifecycle":
            current = observed.get("prefix_identity")
            if (
                not isinstance(current, list)
                or not current
                or any(type(value) is not int for value in current)
            ):
                message = "Compound Wine lifecycle lacks prefix identity"
                raise ValueError(message)
            if identity is None:
                identity = current
            elif current != identity:
                message = "Compound Wine lifecycle changed prefix identity"
                raise ValueError(message)


def validate_system_probe(  # noqa: C901, PLR0912, PLR0915 - retained predicates must agree before admission.
    definition: CaseDefinition,
    row: Mapping[str, object],
    probe: dict[str, object],
    *,
    directory: Path,
) -> None:
    """Admit retained private output, named boundaries and actual setup, read-only."""
    selection = ImageSelection.from_record(object_record(row.get("selection")))
    if (
        probe.get("schema") != 1
        or probe.get("case_id") != definition.id
        or probe.get("selection") != selection.record()
    ):
        message = "Retained system probe origin differs"
        raise ValueError(message)
    operations_path = directory / "system-operations.json"
    info = operations_path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_mode & 0o077
        or info.st_size > 16 * 1024 * 1024
    ):
        message = "Unsafe or oversized retained system operations"
        raise ValueError(message)
    operations = object_record(json.loads(operations_path.read_bytes())).get(
        "operations"
    )
    if (
        not isinstance(operations, list)
        or not operations
        or len(operations) > MAX_OPERATIONS
    ):
        message = "Retained system operations missing"
        raise ValueError(message)
    for raw in operations:
        operation = object_record(raw)
        _validate_metadata_operation(operation)
        original = operation.get("original_failure")
        if isinstance(original, dict):
            operands = original.get("operands")
            if (
                isinstance(operands, dict)
                and operands.get("diagnostic_truncated") is True
            ):
                message = "System refusal diagnostic clipped"
                raise ValueError(message)
        for channel in ("stdout", "stderr"):
            stream = object_record(operation.get(channel))
            payload = stream.get("bytes_base64")
            if (
                not isinstance(payload, str)
                or len(base64.b64decode(payload, validate=True)) > MAX_STREAM_BYTES
            ):
                message = "Original bounded system output absent"
                raise ValueError(message)
            if operation.get("status") == "passed" and (
                stream.get("eof") is not True or stream.get("read_failed") is not False
            ):
                message = "System operation stream incomplete"
                raise ValueError(message)
    if row.get("behavior") != "passed":
        return
    setup = object_record(probe.get("setup"))
    substeps = probe.get("substeps")
    if (
        probe.get("status") != "passed"
        or not isinstance(substeps, list)
        or probe.get("unreached") != []
    ):
        message = "System probe did not complete"
        raise ValueError(message)
    expected = expected_steps(definition.id, selection)
    if [object_record(item).get("name") for item in substeps] != list(expected) or any(
        object_record(item).get("status") != "passed"
        or not isinstance(object_record(item).get("observed"), dict)
        for item in substeps
    ):
        message = "Required named system substeps absent"
        raise ValueError(message)
    if (
        setup.get("adapter") != "device-free-system"
        or setup.get("normal_session") is not False
        or setup.get("children_reaped") is not True
        or not isinstance(setup.get("app_context"), dict)
    ):
        message = "Actual system adapter/privilege/adoption evidence absent"
        raise ValueError(message)
    context = object_record(setup.get("app_context"))
    if (
        type(setup.get("app_uid")) is not int
        or type(setup.get("app_gid")) is not int
        or context.get("uid") != setup["app_uid"]
        or context.get("gid") != setup["app_gid"]
        or context.get("groups") != [setup["app_gid"]]
        or context.get("umask") != APP_UMASK
        or context.get("no_new_privs") != "1"
        or context.get("cap_eff") != "0000000000000000"
    ):
        message = "Retained actual application context differs"
        raise ValueError(message)
    for raw in substeps:
        substep = object_record(raw)
        if definition.id in system_windows_sdl.LEAVES:
            system_windows_sdl.validate_observation(
                identifier=definition.id,
                name=str(substep["name"]),
                observed=object_record(substep["observed"]),
                selection=selection,
            )
        validate_state_observation(
            definition.id, str(substep["name"]), object_record(substep["observed"])
        )
    if definition.id in system_winebus.LEAVES:
        _validate_winebus_substeps(definition.id, substeps, selection)
    if any(object_record(item).get("status") != "passed" for item in operations):
        message = "System operation failed despite passing report"
        raise ValueError(message)


def main() -> int:
    """Expose only fixed installed app-context and orphan-adoption fixture actions."""
    if sys.argv[1:] == ["context"]:
        sys.stdout.write(json.dumps(application_context()) + "\n")
        return 0
    if sys.argv[1:] == ["adoption-child"]:
        if os.fork() == 0:
            os._exit(17)
        return 0
    message = "System probes enter through installed integration dispatcher"
    raise ValueError(message)


if __name__ == "__main__":
    raise SystemExit(main())
