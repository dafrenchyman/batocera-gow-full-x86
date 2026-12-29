"""Effect-free xemu evidence validation shared by live and retained readers."""

import re

from batocera_gow.common.records import NativeError, number, record, text
from batocera_gow.host.native.validation.captures import UINT32_MAX
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.stock_completion import (
    validate_native_final_route,
)
from batocera_gow.runtime.emulators.media.catalog import (
    XEMU_HDD_USE,
    XEMU_PACKAGE_SOURCE,
)
from batocera_gow.runtime.emulators.media.xiso import (
    XISO_SECTOR_SIZE,
    XISO_VOLUME_OFFSET,
)
from batocera_gow.runtime.stock_contract import StockContract

MAX_GAMEPADS = 64

_XEMU_CONFIG_PATH = "/userdata/system/configs/xemu/xemu.toml"


def validate_native_xemu_display(
    report: dict[str, object],
    consumption: dict[str, object],
    display: dict[str, object],
    version: dict[str, object],
) -> None:
    """Require authenticated native surface, actor and owned boot evidence."""
    actor = record(display.get("actor"))
    emulator = record(record(report.get("transition")).get("emulator"))
    compositor = record(display.get("compositor"))
    discovery = record(consumption.get("production_discovery"))
    discovered_actor = record(discovery.get("emulator"))
    if (
        display.get("protocol") != "wayland"
        or display.get("app_id") != "app.xemu.xemu"
        or display.get("title") != "xemu | v" + text(version.get("version"))
        or any(
            type(display.get(key)) is not int or display.get(key) != 1
            for key in (
                "toplevel_count",
                "active_toplevel_count",
                "fullscreen_toplevel_count",
            )
        )
        or display.get("unique_active_fullscreen") is not True
        or display.get("actor_unchanged") is not True
        or actor != emulator
        or consumption.get("display_protocol") != "wayland"
        or discovery.get("status") != "passed"
        or discovery.get("diagnostic_registration") is not False
        or any(discovered_actor.get(key) != actor.get(key) for key in ("pid", "start"))
        or any(
            type(compositor.get(key)) is not int or number(compositor.get(key)) <= 1
            for key in ("pid", "start")
        )
        or display.get("listener_authentication")
        != "SO_PEERCRED-owned-compositor-listener"
        or display.get("pid_window_join") != "not provided by foreign-toplevel protocol"
        or display.get("modal_transient_ancestry")
        != "not provided by foreign-toplevel protocol"
        or "non_dialog" in display
    ):
        msg = "Native xemu surface or independent actor evidence incomplete"
        raise NativeError(msg)
    validate_native_final_route(consumption)
    if consumption.get("boot_fixture") != {
        "setting": "xbox.xemu_bootanim",
        "generated_skip_boot_anim": True,
        "scope": "private disposable userdata only",
    }:
        msg = "Native xemu owned stock fast-boot fixture is missing"
        raise NativeError(msg)


def validate_xemu(
    report: dict[str, object],
    consumption: dict[str, object],
    display: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Require stock Xbox files and independently observed SDL3 consumption."""
    backend = record(report.get("backend_identity"))
    version = record(backend.get("reported_version"))
    if (
        backend.get("variant") != "xemu"
        or backend.get("executable") != "/usr/bin/xemu"
        or backend.get("package_source")
        != (
            XEMU_PACKAGE_SOURCE
            if StockContract(settings.image_selection).legacy
            else None
        )
        or version.get("argument") != "-version"
        or type(version.get("exit_code")) is not int
        or version.get("exit_code") != 0
        or version.get("disposable_config") is not True
        or tuple(version.get(key) for key in ("version", "revision", "date"))
        != StockContract(settings.image_selection).xemu_version
    ):
        msg = "Actual xemu metadata/helper observation missing"
        raise NativeError(msg)
    disc_format = record(display.get("disc_format"))
    image_size = disc_format.get("image_size")
    root_sector = disc_format.get("root_directory_sector")
    root_size = disc_format.get("root_directory_size")
    media_identity = disc_format.get("media_identity")
    if (
        disc_format.get("format") != "xdvdfs"
        or type(disc_format.get("sector_size")) is not int
        or disc_format.get("sector_size") != XISO_SECTOR_SIZE
        or type(disc_format.get("volume_offset")) is not int
        or disc_format.get("volume_offset") != XISO_VOLUME_OFFSET
        or type(image_size) is not int
        or type(root_sector) is not int
        or type(root_size) is not int
        or not isinstance(media_identity, str)
        or media_identity != record(report.get("media")).get("identity")
    ):
        msg = "Selected xemu XISO structure evidence incomplete"
        raise NativeError(msg)
    if (
        image_size < XISO_VOLUME_OFFSET + XISO_SECTOR_SIZE
        or not 0 <= root_sector <= UINT32_MAX
        or not 0 <= root_size <= UINT32_MAX
        or root_sector * XISO_SECTOR_SIZE + root_size > image_size
    ):
        msg = "Selected xemu XISO descriptor/root extent invalid"
        raise NativeError(msg)
    prerequisites = record(report.get("prerequisites"))
    for key, path in (
        ("mcpx", "/userdata/bios/mcpx_1.0.bin"),
        ("bios", "/userdata/bios/Complex_4627.bin"),
    ):
        firmware = record(prerequisites.get(key))
        if (
            firmware.get("status") != "available"
            or firmware.get("readonly") is not True
            or firmware.get("path") != path
        ):
            msg = "Eligible Xbox disc requires read-only firmware"
            raise NativeError(msg)
    hdd = record(prerequisites.get("hdd"))
    state = record(report.get("disposable_state"))
    expected_state = {
        "hdd": "/userdata/saves/xbox/xbox_hdd.qcow2",
        "eeprom": "/userdata/saves/xbox/xemu_eeprom.bin",
        "config": _XEMU_CONFIG_PATH,
        "saves": "/userdata/saves/xbox",
        "cache": "/userdata/system/cache",
    }
    if (
        hdd.get("status") != "available"
        or hdd.get("route") != "stock"
        or hdd.get("source_identity") != "/usr/share/xemu/data/xbox_hdd.qcow2"
        or hdd.get("source_readonly") is not True
        or hdd.get("use_disposition") != XEMU_HDD_USE
        or hdd.get("owned_copy") is not True
        or state.get("identity_verified") is not True
        or state.get("production_state_copied") is not False
        or any(state.get(key) != path for key, path in expected_state.items())
    ):
        msg = "Qualified stock HDD/disposable Xbox state missing"
        raise NativeError(msg)
    environment = record(consumption.get("environment"))
    mapping = record(consumption.get("generated_mapping"))
    files = record(consumption.get("configured_files"))
    sdl = record(consumption.get("sdl_object"))
    topology = record(consumption.get("consumer_topology"))
    gamepads = topology.get("discovered_gamepads")
    guid = environment.get("sdl_mapping_guid")
    native = settings.image_selection.display_backend == "stock-labwc"
    if native:
        validate_native_xemu_display(
            report=report,
            consumption=consumption,
            display=display,
            version=version,
        )
    if (
        consumption.get("input_source") != "SDL3"
        or consumption.get("stock_exit_context") != "xemu"
        or consumption.get("config_path") != expected_state["config"]
        or sdl.get("status") != "mapped"
        or sdl.get("inventory_path") != StockContract(settings.image_selection).sdl3
        or not re.fullmatch(r"[a-f0-9]{32}", text(guid))
        or mapping.get("input.bindings.port1") != guid
        or topology.get("guid") != guid
        or type(gamepads) is not int
        or not 1 <= gamepads <= MAX_GAMEPADS
        or topology.get("matching_guid_gamepads") != 1
        or topology.get("suite_device_matched") is not True
        or environment.get("suite_mapping_consumed") is not True
        or environment.get("XDG_CONFIG_HOME") != "/userdata/system/configs"
        or environment.get("LC_NUMERIC") != "C"
        or files.get("flashrom_path") != "/userdata/bios/Complex_4627.bin"
        or files.get("bootrom_path") != "/userdata/bios/mcpx_1.0.bin"
        or files.get("hdd_path") != expected_state["hdd"]
        or files.get("eeprom_path") != expected_state["eeprom"]
        or files.get("dvd_identity") != record(report.get("media")).get("identity")
        or any(
            display.get(key) is not True
            for key in (
                ("selected_disc_open", "render_window")
                if native
                else ("selected_disc_open", "render_window", "non_dialog")
            )
        )
    ):
        msg = "xemu stock TOML/disc/SDL3 consumer evidence incomplete"
        raise NativeError(msg)
