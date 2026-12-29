"""Effect-free duckstation evidence validation shared by live and retained readers."""

import re
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.validation.captures import UINT32_MAX
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.runtime.emulators.media.catalog import (
    DUCKSTATION_PACKAGE_SOURCE,
    emulator_case,
)
from batocera_gow.runtime.stock_contract import StockContract

BIOS_REGION_PATH_FIELDS = 2


def validate_duckstation(
    report: dict[str, object],
    profile: dict[str, object],
    consumption: dict[str, object],
    display: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Require actual Qt/SDL observations, not libretro's driver/FD contract."""
    backend = record(report.get("backend_identity"))
    version = record(backend.get("reported_version"))
    tag, branch = version.get("tag"), version.get("branch")
    if (
        backend.get("variant") != "duckstation-qt"
        or backend.get("executable") != "/usr/bin/duckstation-qt"
        or backend.get("package_source")
        != (
            DUCKSTATION_PACKAGE_SOURCE
            if StockContract(settings.image_selection).legacy
            else None
        )
        or version.get("argument") != "-version"
        or version.get("exit_code") != 1
        or not isinstance(tag, str)
        or not isinstance(branch, str)
        or re.fullmatch(r"[A-Za-z0-9._+-]{0,80}", tag) is None
        or re.fullmatch(r"[A-Za-z0-9._+-]{0,80}", branch) is None
        or version.get("output") != f"DuckStation Version {tag} ({branch})"
    ):
        msg = "Actual DuckStation version/source observation missing"
        raise NativeError(msg)
    renderer = record(report.get("renderer"))
    expected_renderer = emulator_case(text(report.get("case"))).renderer
    visual = renderer.get("visual_argument")
    pinned = record(record(report.get("transition")).get("emulator"))
    visual_valid = (
        (
            isinstance(visual, str)
            and re.fullmatch(r"0x[0-9a-f]+", visual) is not None
            and 0 < int(visual, 16) <= UINT32_MAX
        )
        if expected_renderer == "OpenGL"
        and settings.image_selection.display_backend != "stock-labwc"
        else visual is None
    )
    if (
        renderer.get("selected") != expected_renderer
        or renderer.get("active")
        not in (
            ("OpenGL", "OpenGLES") if expected_renderer == "OpenGL" else ("Vulkan",)
        )
        or renderer.get("activation")
        != "pinned-open-file-device-context-hw-framebuffer"
        or renderer.get("discovery")
        != (
            "live-egl-x11"
            if expected_renderer == "OpenGL"
            and settings.image_selection.display_backend != "stock-labwc"
            else "not-run"
        )
        or not visual_valid
        or renderer.get("pid") != pinned.get("pid")
        or renderer.get("start") != pinned.get("start")
    ):
        msg = "DuckStation selected/active renderer or Qt correction evidence differs"
        raise NativeError(msg)
    if settings.image_selection.display_backend == "stock-labwc" and (
        renderer.get("qt_platform") != "wayland"
        or renderer.get("qt_platform_plugin")
        != "/usr/lib/qt6/plugins/platforms/libqwayland.so"
        or display.get("protocol") != "wayland"
        or display.get("active_toplevel_count") != 1
    ):
        msg = "Actual native DuckStation Qt platform/surface evidence missing"
        raise NativeError(msg)
    bios = record(record(report.get("prerequisites")).get("bios"))
    bios_files = [sequence(value) for value in sequence(bios.get("identity"))]
    topology = record(consumption.get("consumer_topology"))
    environment = record(consumption.get("environment"))
    mapping = record(consumption.get("generated_mapping"))
    index = profile.get("sdl_index")
    if (
        bios.get("status") != "available"
        or not bios_files
        or (
            not StockContract(settings.image_selection).legacy
            and bios.get("fast_boot") is not True
        )
        or any(
            len(row) != BIOS_REGION_PATH_FIELDS
            or not isinstance(row[0], str)
            or not row[0]
            or not isinstance(row[1], str)
            or not Path(row[1]).is_relative_to("/userdata/bios")
            or ".." in Path(row[1]).parts
            for row in bios_files
        )
        or consumption.get("input_source") != "SDL"
        or consumption.get("stock_exit_context") != "duckstation"
        or type(index) is not int
        or index != 0
        or topology.get("discovered_joysticks") != 1
        or topology.get("configured_player_index") != 0
        or topology.get("index_basis") != "single-observed-suite-pad"
        or sequence(topology.get("opened_joysticks"))
        != [sequence(consumption.get("pad_device"))]
        or environment.get("sdl_mapping_guid") != profile.get("guid")
        or environment.get("SDL_JOYSTICK_HIDAPI") != "0"
        or environment.get("XDG_CONFIG_HOME") != "/userdata/system/configs"
        or environment.get("suite_mapping_consumed") is not True
        or bios.get("stock_configured_route") is not True
        or any(
            mapping.get("InputSources." + key) != value
            for key, value in (
                ("SDL", "true"),
                ("Evdev", "false"),
                ("XInput", "false"),
                ("RawInput", "false"),
            )
        )
        or mapping.get("Pad1.Type") != "DigitalController"
        or mapping.get("Pad1.Start") != f"SDL-{index}/Start"
        or mapping.get("Pad1.Cross") != f"SDL-{index}/A"
        or any(
            display.get(key) is not True
            for key in ("selected_disc_open", "render_window", "non_dialog")
        )
    ):
        msg = "DuckStation disc/render/firmware/SDL evidence incomplete"
        raise NativeError(msg)
