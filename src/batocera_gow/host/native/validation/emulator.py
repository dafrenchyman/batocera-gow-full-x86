"""Effect-free emulator evidence validation shared by live and retained readers."""

import re

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.duckstation import validate_duckstation
from batocera_gow.host.native.validation.exit import INPUT_DEVICE_MAJOR
from batocera_gow.host.native.validation.input import DEVICE_ID_FIELDS
from batocera_gow.host.native.validation.source_logs import admit_source_log_settlement
from batocera_gow.host.native.validation.stock_completion import (
    validate_native_final_route,
)
from batocera_gow.host.native.validation.xemu import validate_xemu
from batocera_gow.host.native.validation.xenia import validate_xenia
from batocera_gow.runtime.emulators.media.catalog import EmulatorCase
from batocera_gow.runtime.stock_contract import StockContract


def validate_pad_discovery(
    report: dict[str, object], *, settings: ValidationSettings
) -> None:
    """Require actual pad classification and mapped stock libraries."""
    profile = record(report.get("profile"))
    discovery = record(report.get("pad_discovery"))
    publication = record(discovery.get("publication"))
    if (
        sequence(discovery.get("event_device")) != sequence(profile.get("event_device"))
        or discovery.get("discovery_mode") != {"udev_selected": True}
        or record(publication.get("properties")).get("ID_INPUT") != "1"
        or record(publication.get("properties")).get("ID_INPUT_JOYSTICK") != "1"
        or publication.get("classifier_path") != "/usr/bin/udevadm"
    ):
        msg = "Stock suite-pad classification/discovery evidence missing"
        raise NativeError(msg)
    for key, path in (
        ("sdl_object", StockContract(settings.image_selection).sdl2),
        ("udev_object", "/lib/libudev.so.1.6.3"),
    ):
        loaded = record(discovery.get(key))
        if loaded.get("status") != "mapped" or loaded.get("inventory_path") != path:
            msg = "Loaded discovery library differs from stock inventory"
            raise NativeError(msg)


def validate_native_input(
    report: dict[str, object],
    selected_case: EmulatorCase,
    *,
    settings: ValidationSettings,
) -> None:
    """Validate backend-specific consumption of the actual native input devices."""
    transition = record(report.get("transition"))
    consumption = record(report.get("native_device_consumption"))
    profile = record(report.get("profile"))
    display = record(transition.get("stock_launch_display"))
    libretro = selected_case.backend == "libretro"
    final_device = sequence(consumption.get("final_device")) if libretro else []
    pad = sequence(consumption.get("pad_device"))
    opened = sequence(consumption.get("opened_devices"))
    if libretro:
        source = record(consumption.get("final_source"))
        if (
            consumption.get("input_driver") != "udev"
            or consumption.get("input_joypad_driver") != "udev"
            or record(consumption.get("final_udev")).get("ID_INPUT_KEYBOARD") != "1"
            or source.get("pinned_live") is not True
            or len(final_device) != DEVICE_ID_FIELDS
            or final_device == pad
            or final_device[0] != INPUT_DEVICE_MAJOR
            or (
                settings.image_selection.display_backend != "stock-labwc"
                and final_device not in opened
            )
            or any(
                type(source.get(key)) is not int or number(source.get(key)) <= 1
                for key in ("pid", "start")
            )
        ):
            msg = "RetroArch native final-device evidence missing"
            raise NativeError(msg)
        if settings.image_selection.display_backend == "stock-labwc":
            validate_native_final_route(consumption)
    elif selected_case.backend == "xemu":
        validate_xemu(
            report=report, consumption=consumption, display=display, settings=settings
        )
    elif selected_case.backend == "xenia-canary":
        validate_xenia(
            report=report, consumption=consumption, display=display, settings=settings
        )
    else:
        validate_duckstation(
            report=report,
            profile=profile,
            consumption=consumption,
            display=display,
            settings=settings,
        )


def validate_suite_inputs(
    report: dict[str, object], *, settings: ValidationSettings
) -> None:
    """Bind controller and selected media identities to inspected suite assets."""
    profile = record(report.get("profile"))
    for key, path in (
        ("definition", "/opt/gow-full-x86/suite-gamepad.json"),
        ("template", "/opt/gow-full-x86/suite-es-input.cfg"),
    ):
        if profile.get(key) != path:
            msg = "Suite asset path differs from the selected package"
            raise NativeError(msg)
    if record(report.get("media")).get("catalog_id") != settings.catalog.catalog_id:
        msg = "Selected media stock catalog identity differs"
        raise NativeError(msg)
    media_reference = record(report.get("media")).get("identity")
    if (
        not isinstance(media_reference, str)
        or re.fullmatch(r"[a-f0-9]{32}", media_reference) is None
    ):
        msg = "Opaque selected media reference missing or invalid"
        raise NativeError(msg)


def validate_backend_image(
    report: dict[str, object],
    selected_case: EmulatorCase,
    *,
    settings: ValidationSettings,
) -> None:
    """Match observed binaries, cores and versions to stock inventory."""
    backend = record(report.get("backend_identity"))
    libretro = selected_case.backend == "libretro"
    identities = [("executable", selected_case.executable)]
    if libretro:
        identities.extend(
            [
                ("core_path", selected_case.core_path),
                ("core_info", selected_case.info_path),
            ]
        )
        if (
            backend.get("core") != selected_case.core
            or backend.get("core_library") != selected_case.library
            or not re.fullmatch(
                r"[A-Za-z0-9._+-]{1,64}", text(backend.get("retroarch_version"))
            )
            or not re.fullmatch(
                r"[A-Za-z0-9 ._+()/-]{1,80}", text(backend.get("core_version"))
            )
        ):
            msg = "Actual RetroArch/core version observation missing"
            raise NativeError(msg)
    elif selected_case.backend == "duckstation":
        admit_source_log_settlement(
            report, legacy=settings.image_selection.release == "43.1"
        )
    for key, path in identities:
        if backend.get(key) != path or path not in settings.inventory:
            msg = "Actual backend differs from inspected stock inventory"
            raise NativeError(msg)


def validate_media_absence(
    case: NativeCase,
    report: dict[str, object],
    selected_case: EmulatorCase,
    *,
    settings: ValidationSettings,
) -> None:
    """Require truthful media absence with retained integrity and cleanup."""
    if selected_case.system == "mrboom":
        msg = "Shipped MrBoom is required and cannot be a media skip"
        raise NativeError(msg)
    if case.name in settings.qualified_inputs:
        msg = "Qualified exact-input execution cannot become a media skip"
        raise NativeError(msg)
    if (
        report.get("reason") != "Skipped: no compatible mounted media"
        or record(report.get("native_device_consumption")).get("status") != "untested"
        or record(report.get("cleanup")).get("status") != "passed"
        or record(report.get("stock_integrity")).get("unchanged") is not True
        or case.name + "-selected.log" not in case.captures
    ):
        msg = "Media absence must retain untested consumption and integrity"
        raise NativeError(msg)


def emulator_identity_matches(
    report: dict[str, object],
    selected_case: EmulatorCase,
    *,
    control: str,
    settings: ValidationSettings,
) -> bool:
    """Bind a report to the exact consuming emulator recipe and image."""
    return (
        report.get("case") == selected_case.identifier
        and report.get("system") == selected_case.system
        and report.get("backend") == selected_case.backend
        and report.get("core") == selected_case.core
        and report.get("assertions") == "stock-native-observed-exit-v3"
        and report.get("negative_control") == control
        and report.get("image_selection") == settings.image_selection.record()
    )
