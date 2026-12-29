"""Effect-free exit evidence validation shared by live and retained readers."""

import re

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.input import DEVICE_ID_FIELDS
from batocera_gow.runtime.emulators.media.catalog import EmulatorCase
from batocera_gow.runtime.stock_contract import StockContract

INPUT_DEVICE_MAJOR = 13

MIN_EMULATOR_LIVE_SECONDS = 2


def validate_native_exit(
    case: NativeCase,
    report: dict[str, object],
    selected_case: EmulatorCase,
    *,
    settings: ValidationSettings,
) -> None:
    """Require causal native input, pinned exit and successful launcher."""
    transition = record(report.get("transition"))
    consumption = record(report.get("native_device_consumption"))
    profile = record(report.get("profile"))
    chord = record(report.get("chord"))
    emulator = record(transition.get("emulator"))
    libretro = selected_case.backend == "libretro"
    final_device = sequence(consumption.get("final_device")) if libretro else []
    pad = sequence(consumption.get("pad_device"))
    opened = sequence(consumption.get("opened_devices"))
    display = record(transition.get("stock_launch_display"))
    termination = record(report.get("termination_observation"))
    launcher = record(termination.get("launcher"))
    ended = record(termination.get("emulator"))
    if (
        transition.get("native_guide_start") is not True
        or transition.get("same_emulator_exited") is not True
        or type(transition.get("launcher_code")) is not int
        or transition.get("launcher_code") != 0
        or termination.get("mechanism") != "pidfd-and-stock-launcher"
        or ended.get("pid") != emulator.get("pid")
        or ended.get("start") != emulator.get("start")
        or ended.get("live") is not False
        or type(launcher.get("code")) is not int
        or launcher.get("code") != 0
        or termination.get("launcher_source")
        != StockContract(settings.image_selection).launcher_source
        or launcher.get("pid") == emulator.get("pid")
        or transition.get("forced_teardown") is not False
        or number(transition.get("live_before_chord_seconds"))
        < MIN_EMULATOR_LIVE_SECONDS
        or display.get("active_pid") != emulator.get("pid")
        or any(
            display.get(key) is not True
            for key in (
                "exact_core_loaded" if libretro else "exact_backend_loaded",
                "rendered_content",
                "live",
            )
        )
        or profile.get("stock_controller_config_consumed") is not True
        or not sequence(profile.get("qualified_controls"))
        or sequence(profile.get("event_device")) != pad
        or not re.fullmatch(r"[a-f0-9]{32}", text(profile.get("guid")))
        or consumption.get("status") != "passed"
        or len(pad) != DEVICE_ID_FIELDS
        or any(
            type(value) is not int or number(value) < 0
            for value in [*final_device, *pad]
        )
        or pad[0] != INPUT_DEVICE_MAJOR
        or pad not in opened
        or chord.get("route")
        != (
            "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final"
            if settings.image_selection.display_backend == "stock-labwc"
            else "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
        )
        or chord.get("pressed") is not True
        or chord.get("released") is not True
        or record(report.get("cleanup")).get("status") != "passed"
        or record(report.get("cleanup")).get("forced_emulator_teardown") is not False
        or record(report.get("stock_integrity")).get("unchanged") is not True
        or case.name + "-selection.json" not in case.captures
    ):
        msg = "Stock emulator native launch/observed-exit evidence incomplete"
        raise NativeError(msg)
    for identity in (emulator, launcher):
        if (
            type(identity.get("pid")) is not int
            or type(identity.get("start")) is not int
        ):
            msg = "Pinned emulator/launcher identity missing"
            raise NativeError(msg)
        pid, start = identity["pid"], identity["start"]
        if (
            not isinstance(pid, int)
            or pid <= 1
            or not isinstance(start, int)
            or start <= 0
        ):
            msg = "Pinned emulator/launcher identity invalid"
            raise NativeError(msg)
