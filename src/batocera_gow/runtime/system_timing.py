"""Installed timing policy controls and unchanged selected-stock configuration.

Fixture rates establish policy, not a display or a runtime timer. Each child
runs under SystemSetup's actual app identity; only precedence invokes stock
configuration. Neither path runs a generated emulator command.
"""

import argparse
import asyncio
import base64
import errno
import importlib
import json
import os
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable
from contextlib import redirect_stdout
from dataclasses import asdict
from pathlib import Path
from types import ModuleType

from .media_catalog import object_record
from .resources import RUNTIME_ROOT, publish_json
from .runtime import HOME
from .selection import ImageSelection
from .session_timing import TimingInspection, inspect_retroarch_timing
from .stock_contract import StockContract
from .system_state import initialize
from .system_support import (
    MAX_FILE_BYTES,
    StateComparisonError,
    SystemSetup,
    failure,
    file_record,
    records,
)
from .timing_default import KEY, MARKER, supply_timing_default

OWNERSHIP_STEPS = (
    "ownership-lf",
    "ownership-crlf",
    "equal-user",
    "edited-user",
    "deleted-user",
)
PRECEDENCE_STEPS = (
    "global",
    "system",
    "folder",
    "game",
    "reused-generated",
    "explicit-main-ordered-appends",
    "scoped-system-reuse",
    "scoped-folder-reuse",
    "scoped-game-reuse",
)
REFUSAL_BOUNDARIES = {
    "pending-journal": "interrupted timing ownership",
    "invalid-journal": "interrupted timing ownership",
    "duplicate-global": "duplicate timing keys",
    "symlink-policy": "Unsafe timing file",
    "symlink-journal": "Unsafe timing file",
    "symlink-generated": "Unsafe timing file",
    "symlink-generated-parent": "unsafe-parent",
    "unmanaged-generated": "generated timing",
    "edited-generated": "generated timing",
    "missing-stock-copy": "generated timing",
    "tampered-stock-copy": "generated timing",
    "removed-scoped-policy": "generated timing",
    "invalid-producer": "positive integer",
}
READER_BOUNDARIES = {
    "reader-unreadable": "Cannot read selected config",
    "reader-include": "Unsupported config include",
    "reader-ambiguous": "exactly one explicit main config",
    "reader-missing-value": "No explicit video_refresh_rate",
    "reader-invalid-number": "not numeric",
    "reader-route-mismatch": "stock-resolved configfile route",
}
REFUSAL_STEPS = (*REFUSAL_BOUNDARIES, *READER_BOUNDARIES)
SAME_RATE_STARTUPS = 2
ACTION_ARGV_COUNT = 2
SCOPED_RESTARTS = (120, 144)
BASE_POLICY = b"# protected operator settings\nsystem.language=fr_FR\n"
STOCK_POLICY = b"global.gfxbackend=gl\nmrboom.bezel=none\nmrboom.shaderset=none\n"
STOCK_ROM = Path("/usr/share/batocera/datainit/roms/mrboom/MrBoom.libretro")
GENERATED = Path("/userdata/system/configs/retroarch/retroarchcustom.cfg")
STOCK_COPY = GENERATED.parent / "config/remaps/common/common.rmp"
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


class TimingObservationError(StateComparisonError):
    """Carry acquired failure operands until the child publishes before cleanup."""

    def __init__(self, observed: dict[str, object], error: BaseException) -> None:
        """Keep bounded changed operands and the independently expected refusal."""
        super().__init__(
            object_record(observed.get("before")), object_record(observed.get("after"))
        )
        self.args = (str(error),)
        self.operands["expected_refusal"] = observed.get("original_failure")
        self.operands["control_failure"] = observed.get("control_failure")
        self.operands["diagnostic_failures"] = {
            side: {
                path: object_record(record)["diagnostic_failure"]
                for path, record in object_record(observed.get(side)).items()
                if "diagnostic_failure" in object_record(record)
            }
            for side in ("before", "after")
        }
        self.observed: dict[str, object] = observed


def _refusal_records(paths: tuple[Path, ...]) -> dict[str, object]:
    observed: dict[str, object] = {}
    for path in paths:
        try:
            observed[str(path)] = file_record(path)
        except (OSError, RuntimeError) as error:
            observed[str(path)] = {
                "kind": "unavailable",
                "byte_limit": MAX_FILE_BYTES,
                "diagnostic_failure": failure(error),
            }
    return observed


def _publish_control(response: Path, action: Callable[[], dict[str, object]]) -> None:
    try:
        observed = action()
    except TimingObservationError as error:
        try:
            publish_json(response, error.observed)
        except (OSError, ValueError, TypeError) as publication_error:
            error.add_note(
                "Timing failure publication also failed: " + str(publication_error)
            )
        raise
    publish_json(response, observed)


def _require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def _bytes(record: object) -> bytes:
    value = object_record(record)
    payload = value.get("bytes_base64")
    if value.get("kind") != "file" or not isinstance(payload, str):
        message = "Timing policy/file evidence absent"
        raise ValueError(message)
    return base64.b64decode(payload, validate=True)


def _record(path: Path) -> dict[str, object]:
    observed = file_record(path)
    if observed["kind"] == "file":
        observed["xattrs"] = {
            name: base64.b64encode(os.getxattr(path, name)).decode("ascii")
            for name in os.listxattr(path)
        }
    return observed


def _metadata(record: dict[str, object]) -> dict[str, object]:
    return {key: record[key] for key in ("mode", "uid", "gid", "xattrs")}


def _inspection(value: TimingInspection) -> dict[str, object]:
    return {
        "generated_config_selected": value.generated_config_selected,
        "config_files": [str(path) for path in value.config_files],
        "configured_refresh": (
            str(value.configured_refresh)
            if value.configured_refresh is not None
            else None
        ),
        "refresh_source": str(value.refresh_source) if value.refresh_source else None,
        "problems": list(value.problems),
        "agrees": value.agrees,
    }


def timing_steps(identifier: str) -> tuple[str, ...]:
    """Return the finite named controls owned by one selectable timing leaf."""
    try:
        return {
            "system/timing/ownership": OWNERSHIP_STEPS,
            "system/timing/precedence": PRECEDENCE_STEPS,
            "system/timing/refusals": REFUSAL_STEPS,
        }[identifier]
    except KeyError as error:
        message = "Unknown timing system leaf"
        raise ValueError(message) from error


def _owned_state(home: Path, refresh: int) -> dict[str, object]:
    result = supply_timing_default(home=home, producer_refresh=refresh)
    system = home / "userdata/system"
    return {
        "producer_refresh": refresh,
        "supplier": asdict(result),
        "policy": _record(system / "batocera.conf"),
        "journal": _record(system / MARKER),
    }


def _ownership(name: str, home: Path) -> dict[str, object]:
    system = home / "userdata/system"
    system.mkdir(parents=True)
    policy = system / "batocera.conf"
    newline = b"\r\n" if name == "ownership-crlf" else b"\n"
    original = BASE_POLICY.replace(b"\n", newline)
    if name == "equal-user":
        original += KEY + b"=120\n"
    policy.write_bytes(original)
    policy.chmod(0o640)
    xattrs = "supported"
    try:
        os.setxattr(policy, "user.gow-timing-probe", b"preserve")
    except OSError as error:
        if error.errno not in (errno.ENOTSUP, errno.EOPNOTSUPP):
            raise
        xattrs = "filesystem-unsupported"
    metadata = _metadata(_record(policy))
    protected = home / "protected-save"
    protected.write_bytes(b"owned saved game\x00\xff\n")
    protected.chmod(0o600)
    os.utime(protected, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
    before = records((protected,))
    states: list[dict[str, object]] = []
    if name in ("ownership-lf", "ownership-crlf"):
        states.extend(_owned_state(home, rate) for rate in (60, 60, 120))
        _require(
            states[0]["policy"] == states[1]["policy"], "Repeated owned policy changed"
        )
        _require(
            states[0]["journal"] == states[1]["journal"], "Repeated journal changed"
        )
    elif name == "equal-user":
        states.extend(_owned_state(home, rate) for rate in (120, 144))
        _require(policy.read_bytes() == original, "Equal-valued user policy changed")
    else:
        states.append(_owned_state(home, 60))
        edited = BASE_POLICY + (KEY + b"=107\n" if name == "edited-user" else b"")
        policy.write_bytes(edited)
        states.extend(_owned_state(home, rate) for rate in (120, 144))
        _require(policy.read_bytes() == edited, "Relinquished user policy changed")
    for state in states:
        _require(
            _metadata(object_record(state["policy"])) == metadata,
            "Timing policy metadata changed",
        )
    after = records((protected,))
    _require(before == after, "Protected save changed")
    observed: dict[str, object] = {
        "scope": "nominal-policy-fixture",
        "name": name,
        "states": states,
        "initial_policy_base64": base64.b64encode(original).decode("ascii"),
        "metadata": metadata,
        "xattr_support": xattrs,
        "protected_before": before,
        "protected_after": after,
    }
    validate_timing_observation(name, observed)
    return observed


def _refusal(name: str, home: Path) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915 - fixed independent filesystem faults retain named original refusal boundaries.
    system = home / "userdata/system"
    system.mkdir(parents=True)
    policy = system / "batocera.conf"
    journal = system / MARKER
    generated = system / "configs/retroarch/retroarchcustom.cfg"
    stock_copy = generated.parent / "config/remaps/common/common.rmp"
    outside = home / "outside"
    outside.write_bytes(b"outside must not change\n")
    policy.write_bytes(BASE_POLICY)
    if name != "unmanaged-generated":
        supply_timing_default(home=home, producer_refresh=60)
    generated.parent.mkdir(parents=True)
    generated.write_bytes(b'video_refresh_rate = "60"\n')
    if name == "pending-journal":
        data = object_record(json.loads(journal.read_bytes()))
        data["pending"] = True
        journal.write_text(json.dumps(data), encoding="utf-8")
    elif name == "invalid-journal":
        journal.write_text('{"schema": 2}', encoding="utf-8")
    elif name == "duplicate-global":
        with policy.open("ab") as stream:
            stream.write(KEY + b"=60\n")
    elif name in ("symlink-policy", "symlink-journal", "symlink-generated"):
        target = {
            "symlink-policy": policy,
            "symlink-journal": journal,
            "symlink-generated": generated,
        }[name]
        target.unlink()
        target.symlink_to(outside)
    elif name == "symlink-generated-parent":
        generated.unlink()
        generated.parent.rmdir()
        generated.parent.symlink_to(outside)
    elif name in (
        "edited-generated",
        "missing-stock-copy",
        "tampered-stock-copy",
        "removed-scoped-policy",
    ):
        generated.write_bytes(b'video_refresh_rate = "117"\n')
        if name != "edited-generated":
            with policy.open("ab") as stream:
                stream.write(b"mrboom.retroarch.video_refresh_rate=117\n")
            if name != "missing-stock-copy":
                stock_copy.parent.mkdir(parents=True)
                stock_copy.write_bytes(generated.read_bytes())
                if name == "tampered-stock-copy":
                    with stock_copy.open("ab") as stream:
                        stream.write(b"# edited full stock copy\n")
            if name == "removed-scoped-policy":
                policy.write_bytes(BASE_POLICY + KEY + b"=60\n")
    paths: tuple[Path, ...] = (
        policy,
        journal,
        generated.parent,
        generated,
        stock_copy,
        outside,
    )
    # A redirected ancestor is itself recorded without dereferencing its children.
    if name == "symlink-generated-parent":
        paths = (policy, journal, generated.parent, outside)
    before = _refusal_records(paths)
    try:
        supply_timing_default(
            home=home, producer_refresh=0 if name == "invalid-producer" else 120
        )
    except (OSError, RuntimeError, ValueError) as error:
        original_failure = failure(error)
    else:
        original_failure = failure(
            RuntimeError("Timing supplier admitted the deliberate refusal control")
        )
    after = _refusal_records(paths)
    observed: dict[str, object] = {
        "scope": "nominal-policy-fixture",
        "name": name,
        "before": before,
        "after": after,
        "original_failure": original_failure,
    }
    try:
        validate_timing_observation(name, observed)
    except ValueError as error:
        observed.update(status="failed", control_failure=failure(error))
        raise TimingObservationError(observed, error) from error
    return observed


def _reader(name: str, home: Path) -> dict[str, object]:
    home.mkdir(parents=True)
    main = home / "main.cfg"
    main.write_bytes(b'video_refresh_rate = "120"\n')
    argv = ["retroarch", "--config", str(main)]
    if name == "reader-unreadable":
        main.unlink()
    elif name == "reader-include":
        main.write_bytes(b'#include "other.cfg"\nvideo_refresh_rate = "120"\n')
    elif name == "reader-ambiguous":
        argv.extend(("-c", str(main)))
    elif name == "reader-missing-value":
        main.write_bytes(b"# deliberately no rate\n")
    elif name == "reader-invalid-number":
        main.write_bytes(b'video_refresh_rate = "auto"\n')
    before = records((main,))
    inspected = inspect_retroarch_timing(
        argv=argv,
        producer_refresh=120,
        generated_config=main,
        resolved_configfile=str(home / "different.cfg")
        if name == "reader-route-mismatch"
        else None,
        cwd=home,
    )
    observed: dict[str, object] = {
        "scope": "nominal-policy-fixture",
        "name": name,
        "before": before,
        "after": records((main,)),
        "inspection": _inspection(inspected),
    }
    validate_timing_observation(name, observed)
    return observed


def run_policy_control(*, name: str, root: Path) -> dict[str, object]:
    """Run one allowlisted control below a fresh app-owned fixture directory.

    The caller supplies an owned disposable root. Production supplier and reader
    APIs enforce their real path/ownership rules; errors are not mocked.
    """
    if name not in (*OWNERSHIP_STEPS, *REFUSAL_STEPS):
        message = "Unknown timing policy control"
        raise ValueError(message)
    home = root / "profile"
    if name in OWNERSHIP_STEPS:
        return _ownership(name, home)
    if name in READER_BOUNDARIES:
        return _reader(name, home)
    return _refusal(name, home)


def _stock_module(name: str, contract: StockContract) -> ModuleType:
    loaded = importlib.import_module(name)
    origin = Path(str(loaded.__file__)).resolve(strict=True)
    _require(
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
    _require(
        sys.version_info[:2] == selection.python_minor,
        "Actual selected stock interpreter required for generation",
    )
    _require(STOCK_ROM.is_file(), "Shipped stock MrBoom marker missing")
    policy = Path("/userdata/system/batocera.conf")
    before = _record(policy)
    argv, route, refresh = (
        _generate43(contract) if contract.legacy else asyncio.run(_generate44(contract))
    )
    _require(_record(policy) == before, "Stock configure rewrote user policy")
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
        "inspection": _inspection(inspected),
        "policy_before": before,
        "policy_after": _record(policy),
        "generated": _record(GENERATED),
        "stock_copy": _record(STOCK_COPY),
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
            _require(after == before, "Scoped generated timing changed during startup")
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


def _validate_ownership(name: str, observed: dict[str, object]) -> None:  # noqa: C901 - finite ownership transitions compare bytes, journal and protected metadata together.
    if observed.get("protected_before") != observed.get(
        "protected_after"
    ) or not observed.get("protected_before"):
        message = "Timing protected state changed or absent"
        raise ValueError(message)
    states = observed.get("states")
    if not isinstance(states, list) or len(states) != (
        2 if name == "equal-user" else 3
    ):
        message = "Timing policy transitions missing"
        raise ValueError(message)
    expected_dispositions = (
        ["installed", "unchanged", "updated"]
        if name.startswith("ownership-")
        else ["preserved-user", "preserved-user"]
        if name == "equal-user"
        else ["installed", "preserved-user", "preserved-user"]
    )
    for index, raw in enumerate(states):
        state = object_record(raw)
        supplier = object_record(state.get("supplier"))
        policy = object_record(state.get("policy"))
        data = _bytes(policy)
        journal = object_record(json.loads(_bytes(state.get("journal"))))
        if (
            supplier.get("disposition") != expected_dispositions[index]
            or journal.get("pending") is not False
            or _metadata(policy) != observed.get("metadata")
        ):
            message = "Timing policy disposition/journal/metadata differs"
            raise ValueError(message)
        owned = name.startswith("ownership-") or (
            name in ("edited-user", "deleted-user") and index == 0
        )
        if journal.get("owned") is not owned:
            message = "Timing policy ownership journal differs"
            raise ValueError(message)
        newline = b"\r\n" if name == "ownership-crlf" else b"\n"
        base = BASE_POLICY.replace(b"\n", newline)
        rate = 60 if index < SAME_RATE_STARTUPS else 120
        expected = base + KEY + b"=" + str(rate).encode() + newline
        if name == "equal-user":
            expected = BASE_POLICY + KEY + b"=120\n"
        elif name == "edited-user" and index > 0:
            expected = BASE_POLICY + KEY + b"=107\n"
        elif name == "deleted-user" and index > 0:
            expected = BASE_POLICY
        if data != expected:
            message = "Timing policy bytes differ"
            raise ValueError(message)
        if (
            owned
            and journal.get("line")
            != (KEY + b"=" + str(rate).encode() + newline).decode()
        ):
            message = "Timing policy journal line differs"
            raise ValueError(message)
    if (
        name.startswith("ownership-")
        and object_record(states[0])["policy"] != object_record(states[1])["policy"]
    ):
        message = "Repeated timing policy metadata changed"
        raise ValueError(message)


def _validate_refusal(name: str, observed: dict[str, object]) -> None:
    if observed.get("before") != observed.get("after") or not observed.get("before"):
        message = "Timing refusal changed protected state"
        raise ValueError(message)
    if any(
        object_record(record).get("kind") == "unavailable"
        for side in ("before", "after")
        for record in object_record(observed.get(side)).values()
    ):
        message = "Timing refusal protected-state diagnostic acquisition failed"
        raise ValueError(message)
    if name in READER_BOUNDARIES:
        inspection = object_record(observed.get("inspection"))
        problems = inspection.get("problems")
        if (
            inspection.get("agrees") is not False
            or inspection.get("configured_refresh") is not None
            or not isinstance(problems, list)
            or not any(READER_BOUNDARIES[name] in str(problem) for problem in problems)
        ):
            message = "Timing reader missed intended boundary"
            raise ValueError(message)
    else:
        error = object_record(observed.get("original_failure"))
        boundary = REFUSAL_BOUNDARIES[name]
        if boundary == "unsafe-parent":
            valid = error.get("errno") in (errno.ELOOP, errno.ENOTDIR)
        else:
            valid = boundary in str(error.get("message"))
        if not valid:
            message = "Timing supplier missed intended boundary"
            raise ValueError(message)


def _validate_precedence(name: str, observed: dict[str, object]) -> None:  # noqa: C901 - generated, explicit-main and scoped-reuse routes require different original operands.
    selection = ImageSelection.from_record(object_record(observed.get("selection")))
    if (
        observed.get("scope") != "installed-stock-configure-only"
        or observed.get("python_minor") != list(selection.python_minor)
        or observed.get("game_executed") is not False
    ):
        message = "Actual selected-stock configure evidence absent"
        raise ValueError(message)
    row = object_record(observed.get("row"))
    inspection = object_record(row.get("inspection"))
    expected = {
        "global": "119",
        "system": "117",
        "folder": "115",
        "game": "113",
        "reused-generated": "107",
        "explicit-main-ordered-appends": "99",
        "scoped-system-reuse": "117",
        "scoped-folder-reuse": "115",
        "scoped-game-reuse": "113",
    }[name]
    if (
        inspection.get("configured_refresh") != expected
        or inspection.get("problems") != []
        or row.get("policy_before") != row.get("policy_after")
    ):
        message = "Actual stock timing precedence differs"
        raise ValueError(message)
    explicit = name == "explicit-main-ordered-appends"
    if inspection.get("generated_config_selected") is not (not explicit):
        message = "Actual stock main configuration route differs"
        raise ValueError(message)
    if explicit:
        files = inspection.get("config_files")
        if not isinstance(files, list) or [Path(str(path)).name for path in files] != [
            "timing-user-main.cfg",
            "mrboom.cfg",
            "MrBoom.libretro.cfg",
        ]:
            message = "Actual stock append order differs"
            raise ValueError(message)
    if observed.get("protected_before") != observed.get("protected_after"):
        message = "Stock configuration changed protected files"
        raise ValueError(message)
    if name.startswith("scoped-"):
        suppliers = observed.get("suppliers")
        repeated = observed.get("repeated")
        if (
            not isinstance(suppliers, list)
            or [object_record(item).get("disposition") for item in suppliers]
            != ["installed", "unchanged", "updated"]
            or not isinstance(repeated, list)
            or len(repeated) != len(SCOPED_RESTARTS)
        ):
            message = "Scoped stock reuse transitions absent"
            raise ValueError(message)
        for item in suppliers[1:]:
            if not object_record(item).get("problems"):
                message = "Scoped timing disagreement was hidden"
                raise ValueError(message)
        for item in [row, *[object_record(value) for value in repeated]]:
            if (
                _bytes(item.get("generated")) != _bytes(item.get("stock_copy"))
                or object_record(item.get("inspection")).get("configured_refresh")
                != expected
            ):
                message = "Full stock generated copy/reuse differs"
                raise ValueError(message)


def validate_timing_observation(name: str, observed: dict[str, object]) -> None:
    """Admit retained operands, never a disposition or arbitrary nonzero alone."""
    if observed.get("status", "passed") != "passed":
        message = "Timing observation retains a failed control"
        raise ValueError(message)
    if observed.get("name") != name:
        message = "Timing observation origin differs"
        raise ValueError(message)
    if name in OWNERSHIP_STEPS:
        _validate_ownership(name, observed)
    elif name in REFUSAL_STEPS:
        _validate_refusal(name, observed)
    elif name in PRECEDENCE_STEPS:
        _validate_precedence(name, observed)
    else:
        message = "Unknown timing observation"
        raise ValueError(message)


def timing_cases(
    setup: SystemSetup,
    step: Callable[[str, Callable[[], dict[str, object]]], None],
    identifier: str,
) -> None:
    """Reuse actual system initialization, bounded app exec and shared reporting."""
    setup.evidence.run("timing-home-prerequisite", lambda: initialize(setup))
    for name in timing_steps(identifier):

        def action(name: str = name) -> dict[str, object]:
            response = HOME / f".system-timing-{name}.json"
            _require(
                not response.exists() and not response.is_symlink(),
                "Timing response destination already exists",
            )
            original: BaseException | None = None
            observed: dict[str, object] = {}
            try:
                child = setup.command(
                    [
                        "/usr/bin/python3",
                        "-m",
                        "batocera_gow.runtime.system_timing",
                        name,
                    ],
                    app=True,
                    timeout=30,
                    environment={
                        **setup.environment,
                        "GOW_SYSTEM_TIMING_RESULT": str(response),
                    },
                )
                _require(
                    child.returncode == 0,
                    "Installed timing control child failed: " + name,
                )
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                original = error
            finally:
                # A nonzero child may have acquired the only remaining operands.
                # Publish independently before deleting its response or fixtures.
                try:
                    info = response.lstat()
                    _require(
                        stat.S_ISREG(info.st_mode)
                        and info.st_uid == setup.uid
                        and not info.st_mode & 0o077
                        and info.st_size <= MAX_RESPONSE_BYTES,
                        "Unsafe or oversized timing response",
                    )
                    observed = object_record(json.loads(response.read_bytes()))
                    publish_json(
                        setup.evidence.directory / f"system-timing-{name}.json",
                        observed,
                    )
                    response.unlink()
                except (OSError, RuntimeError, ValueError, TypeError) as evidence_error:
                    if original is None:
                        raise
                    original.add_note(
                        "Timing response retention also failed: " + str(evidence_error)
                    )
            if original is not None:
                if observed:
                    raise TimingObservationError(observed, original) from original
                raise original
            validate_timing_observation(name, observed)
            return observed

        step(name, action)


def main() -> int:
    """Expose only fixed installed controls to SystemSetup's app exec boundary."""
    if len(sys.argv) != ACTION_ARGV_COUNT or os.geteuid() == 0:
        message = "One fixed timing action under the actual app is required"
        raise ValueError(message)
    name = sys.argv[1]
    response = HOME / f".system-timing-{name}.json"
    _require(
        os.environ.get("GOW_SYSTEM_TIMING_RESULT") == str(response),
        "Owned timing response destination required",
    )
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    if name in PRECEDENCE_STEPS:
        with redirect_stdout(sys.stderr):
            _publish_control(
                response, lambda: run_precedence_control(name=name, selection=selection)
            )
    else:
        with tempfile.TemporaryDirectory(
            prefix="gow-system-timing-", dir=HOME
        ) as temporary:
            _publish_control(
                response, lambda: run_policy_control(name=name, root=Path(temporary))
            )
    sys.stdout.write(json.dumps({"action": name, "response": str(response)}) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
