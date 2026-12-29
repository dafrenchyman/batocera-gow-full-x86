"""Configure-only timing precedence through unchanged selected stock APIs."""

import argparse
import asyncio
import importlib
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from types import ModuleType

from batocera_gow.runtime.diagnostics.system.observations import records
from batocera_gow.runtime.display.session_timing import inspect_retroarch_timing
from batocera_gow.runtime.display.timing_default import MARKER, supply_timing_default
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session.identity import HOME
from batocera_gow.runtime.stock_contract import StockContract

from .contracts import (
    GENERATED,
    PRECEDENCE_STEPS,
    SCOPED_RESTARTS,
    STOCK_COPY,
    STOCK_POLICY,
    STOCK_ROM,
)
from .evidence import inspection_record, require_timing, timing_file_record
from .validation import validate_timing_observation


def _stock_module(name: str, contract: StockContract) -> ModuleType:
    loaded = importlib.import_module(name)
    origin = Path(str(loaded.__file__)).resolve(strict=True)
    require_timing(
        origin.is_relative_to(Path(contract.package_root)),
        "Configure-only dependency is not selected stock",
    )
    return loaded


async def _generate44(
    contract: StockContract,
) -> tuple[list[str], str | None, str | None]:
    # These optional modules exist only under the selected stock interpreter.
    arguments = _stock_module("batocera_launch.cli.arguments", contract)
    emulator_module = _stock_module("batocera_launch.emulator", contract)
    profiler_module = _stock_module("batocera_launch.profiler", contract)
    rom_module = _stock_module("batocera_launch.rom", contract)
    controllers = _stock_module("batocera_launch.devices.controller", contract)
    wheels_module = _stock_module("batocera_launch.devices.wheels", contract)
    types = _stock_module("batocera_launch.types", contract)
    paths = _stock_module("batocera_launch.paths", contract)
    previous = sys.argv
    sys.argv = [
        contract.launcher,
        "-system",
        "mrboom",
        "-rom",
        str(STOCK_ROM),
        "-emulator",
        "libretro",
        "-core",
        "mrboom",
    ]
    try:
        args = arguments.Arguments.parse(8)
    finally:
        sys.argv = previous
    with (
        tempfile.TemporaryDirectory(prefix="gow-timing-profiler-") as temporary,
        profiler_module.Profiler(str(Path(temporary) / "profile")) as profiler,
    ):
        emulator = emulator_module.Emulator.create(args, profiler)
        resolved = emulator.config.get("configfile", None)
        refresh = emulator.config.get("retroarch.video_refresh_rate", None)
        async with rom_module.Rom.prepare(args.rom) as rom:
            emulator.rom = rom
            emulator.guns = emulator.get_all_guns()
            emulator.metadata = emulator.get_games_metadata(paths.ES_GAMES_METADATA)
            emulator.resolution = types.Resolution(width=1280, height=720)
            selected = controllers.Controller.load_for_players(args.players)
            async with wheels_module.configure_wheels(
                emulator.config, selected, emulator.metadata
            ) as (selected, wheels):
                emulator.controllers, emulator.wheels = selected, wheels
                command = await emulator.configure()
                return (
                    [str(value) for value in command.args],
                    str(resolved) if resolved is not None else None,
                    str(refresh) if refresh is not None else None,
                )


def _generate43(contract: StockContract) -> tuple[list[str], str | None, str | None]:
    emulator_module = _stock_module("configgen.Emulator", contract)
    generators = _stock_module("configgen.generators", contract)
    controllers = _stock_module("configgen.controller", contract)
    metadata_module = _stock_module("configgen.utils.metadata", contract)
    wheel_module = _stock_module("configgen.utils.wheelsUtils", contract)
    paths = _stock_module("configgen.batoceraPaths", contract)
    # 43's parser is inside launch(), which also executes the game. Its public
    # Emulator API accepts a Namespace; supply its inspected fixed fields here.
    args = argparse.Namespace(
        system="mrboom",
        rom=STOCK_ROM,
        emulator="libretro",
        core="mrboom",
        gameinfoxml="/dev/null",
        lightgun=False,
        wheel=False,
        trackball=False,
        spinner=False,
        netplaymode=None,
        netplaypass=None,
        netplayip=None,
        netplayport=None,
        netplaysession=None,
        state_slot=None,
        autosave=None,
        state_filename=None,
    )
    for index in range(1, 9):
        for field in (
            "index",
            "guid",
            "name",
            "devicepath",
            "nbbuttons",
            "nbhats",
            "nbaxes",
        ):
            setattr(args, f"p{index}{field}", None)
    emulator = emulator_module.Emulator(args, STOCK_ROM)
    resolved = emulator.config.get("configfile", None)
    refresh = emulator.config.get("retroarch.video_refresh_rate", None)
    selected = controllers.Controller.load_for_players(8, args)
    metadata = metadata_module.get_games_meta_data(
        paths.ES_GAMES_METADATA, "mrboom", STOCK_ROM
    )
    with wheel_module.configure_wheels(selected, emulator, metadata) as (
        selected,
        wheels,
    ):
        generator = generators.get_generator("libretro", "mrboom")
        command = generator.generate(
            emulator,
            STOCK_ROM,
            selected,
            metadata,
            [],
            wheels,
            {"width": 1280, "height": 720},
        )
        return (
            [str(value) for value in command.array],
            str(resolved) if resolved is not None else None,
            str(refresh) if refresh is not None else None,
        )


def _generate(selection: ImageSelection) -> dict[str, object]:
    contract = StockContract(selection)
    require_timing(
        sys.version_info[:2] == selection.python_minor,
        "Actual selected stock interpreter required for generation",
    )
    require_timing(STOCK_ROM.is_file(), "Shipped stock MrBoom marker missing")
    policy = Path("/userdata/system/batocera.conf")
    before = timing_file_record(policy)
    argv, route, refresh = (
        _generate43(contract) if contract.legacy else asyncio.run(_generate44(contract))
    )
    require_timing(
        timing_file_record(policy) == before, "Stock configure rewrote user policy"
    )
    inspected = inspect_retroarch_timing(
        argv=argv,
        producer_refresh=120,
        generated_config=GENERATED,
        resolved_configfile=route,
        cwd=Path.cwd(),
    )
    return {
        "argv": argv,
        "cwd": str(Path.cwd()),
        "resolved_configfile": route,
        "resolved_refresh": refresh,
        "inspection": inspection_record(inspected),
        "policy_before": before,
        "policy_after": timing_file_record(policy),
        "generated": timing_file_record(GENERATED),
        "stock_copy": timing_file_record(STOCK_COPY),
    }


def run_precedence_control(
    *, name: str, selection: ImageSelection
) -> dict[str, object]:
    """Configure shipped MrBoom through the unchanged selected installed API.

    Owns only the initialized disposable case's user configuration. The fixed
    geometry is a generator fixture, not evidence of native output or gameplay.
    """
    if name not in PRECEDENCE_STEPS:
        message = "Unknown timing precedence control"
        raise ValueError(message)
    policy = Path("/userdata/system/batocera.conf")
    for path in (
        GENERATED,
        STOCK_COPY,
        policy.parent / MARKER,
        GENERATED.parent / "mrboom.cfg",
        GENERATED.parent / "mrboom/MrBoom.libretro.cfg",
    ):
        path.unlink(missing_ok=True)
    policy.write_bytes(STOCK_POLICY)
    generated_parent = GENERATED.parent
    generated_parent.mkdir(parents=True, exist_ok=True)
    scope_lines = (
        b"global.retroarch.video_refresh_rate=119\n",
        b"mrboom.retroarch.video_refresh_rate=117\n",
        f'mrboom.folder["{STOCK_ROM.parent}"].retroarch.video_refresh_rate=115\n'.encode(),
        b'mrboom["MrBoom.libretro"].retroarch.video_refresh_rate=113\n',
    )
    expected = "107"
    protected: tuple[Path, ...] = ()
    before: dict[str, object] = {}
    suppliers: list[dict[str, object]] = []
    if name in ("global", "system", "folder", "game"):
        index = ("global", "system", "folder", "game").index(name)
        policy.write_bytes(STOCK_POLICY + b"".join(scope_lines[: index + 1]))
        expected = ("119", "117", "115", "113")[index]
    elif name == "reused-generated":
        GENERATED.write_bytes(b'video_refresh_rate = "107"\n')
    elif name == "explicit-main-ordered-appends":
        main = generated_parent / "timing-user-main.cfg"
        system_append = generated_parent / "mrboom.cfg"
        game_append = generated_parent / "mrboom/MrBoom.libretro.cfg"
        game_append.parent.mkdir(parents=True, exist_ok=True)
        for path, payload in (
            (GENERATED, b'video_refresh_rate = "107"\n'),
            (main, b'video_refresh_rate = "103"\nvideo_refresh_rate = "102"\n'),
            (system_append, b'video_refresh_rate = "101"\n'),
            (game_append, b'video_refresh_rate = "99"\nvideo_refresh_rate = "98"\n'),
        ):
            path.write_bytes(payload)
        policy.write_bytes(
            STOCK_POLICY + scope_lines[0] + f"mrboom.configfile={main}\n".encode()
        )
        protected = (GENERATED, main, system_append, game_append)
        before = records(protected)
        expected = "99"
    else:
        suppliers.append(asdict(supply_timing_default(home=HOME, producer_refresh=120)))
        scope = name.removeprefix("scoped-").removesuffix("-reuse")
        index = ("system", "folder", "game").index(scope) + 1
        with policy.open("ab") as stream:
            stream.write(scope_lines[index])
        expected = ("117", "115", "113")[index - 1]
    row = _generate(selection)
    repeated: list[dict[str, object]] = []
    after = records(protected)
    if name.startswith("scoped-"):
        protected = (GENERATED, STOCK_COPY)
        for refresh in SCOPED_RESTARTS:
            before = records(protected)
            suppliers.append(
                asdict(supply_timing_default(home=HOME, producer_refresh=refresh))
            )
            after = records(protected)
            require_timing(
                after == before, "Scoped generated timing changed during startup"
            )
            repeated.append(_generate(selection))
    observed: dict[str, object] = {
        "scope": "installed-stock-configure-only",
        "name": name,
        "selection": selection.record(),
        "python_minor": list(sys.version_info[:2]),
        "stock_sources": list(StockContract(selection).emulator_sources("libretro")),
        "row": row,
        "repeated": repeated,
        "suppliers": suppliers,
        "expected_refresh": expected,
        "protected_before": before,
        "protected_after": after,
        "game_executed": False,
        "fixture_geometry": {"width": 1280, "height": 720},
    }
    validate_timing_observation(name, observed)
    return observed
