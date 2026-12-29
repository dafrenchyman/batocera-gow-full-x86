"""Validate MrBoom's original stock interaction, display and shipped media."""

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.reports.matrix_contracts import MRBOOM_CAPTURES
from batocera_gow.host.native.validation.stock_completion import (
    CONTEXT_FIELDS,
    validate_legacy_stock_completion,
    validate_stock_game_stop,
)
from batocera_gow.runtime.emulators.media.catalog import MRBOOM_CONTENT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

MRBOOM_COMPATIBILITY = "actual stock-dispatched owned gameStop metadata refresh"
MRBOOM_CHORD_RECEIPTS = 3
MRBOOM_EXIT_SECONDS = 10.0
_DEFAULT_MRBOOM_SELECTION = ImageSelection("44", "v3", "stock-labwc")


def _validate_mrboom_forwarding(
    probe: Mapping[str, object], *, selection: ImageSelection
) -> None:
    """Require ordinary pad forwarding receipts, never shortcut-API assertions."""
    consumption = record(probe.get("native_device_consumption"))
    route = (
        record(consumption.get("final_route"))
        if selection.display_backend == "stock-labwc"
        else {}
    )
    chord = record(probe.get("chord"))
    receipts = [
        record(chord.get("ordinary_forwarding")),
        *[record(value) for value in sequence(probe.get("menu_chords"))],
    ]
    if len(receipts) != MRBOOM_CHORD_RECEIPTS:
        msg = "MrBoom ordinary exit and both menu forwarding receipts are required"
        raise NativeError(msg)
    for receipt, action, keys in zip(
        receipts,
        ("exit", "menu", "menu"),
        ([42, 1], [42, 59], [42, 59]),
        strict=True,
    ):
        context = sequence(receipt.get("context"))
        if len(context) != CONTEXT_FIELDS:
            msg = "MrBoom ordinary forwarding context is missing"
            raise NativeError(msg)
        configured = record(context[1]).get(action)
        if type(configured) is int:
            configured = [configured]
        if (
            receipt.get("status") != "passed"
            or receipt.get("action") != action
            or receipt.get("route")
            != (
                "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final"
                if selection.display_backend == "stock-labwc"
                else "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
            )
            or receipt.get("shortcut_api_used") is not False
            or receipt.get("neutral") is not True
            or receipt.get("expected_keys") != keys
            or configured != keys
            or receipt.get("events")
            != [[1, key, value] for value in (1, 0) for key in keys]
            or (
                selection.display_backend == "stock-labwc"
                and (
                    receipt.get("device") != route.get("device")
                    or receipt.get("admission") != route.get("admission")
                )
            )
            or (
                selection.display_backend == "xwayland-openbox"
                and (
                    receipt.get("device")
                    != record(probe.get("legacy_stock_completion")).get("device_before")
                    or receipt.get("admission") is not None
                    or receipt.get("event_reader")
                    != record(probe.get("legacy_stock_completion")).get("event_reader")
                    or any(
                        action != "exit"
                        or sequence(event)[:2] not in ([2, 0], [2, 1])
                        or sequence(event)[2:] != [-10000]
                        for event in sequence(receipt.get("non_key_events"))
                    )
                )
            )
        ):
            msg = "MrBoom ordinary controller forwarding evidence incomplete"
            raise NativeError(msg)


def _validate_mrboom_timing(
    probe: Mapping[str, object],
    *,
    geometry: tuple[int, int],
    refresh: float,
) -> None:
    """Bind actual selected config timing to this run's fresh producer."""
    timing = record(probe.get("session_timing"))
    producer = record(timing.get("producer"))
    inspection = record(timing.get("inspection"))
    paths = sequence(inspection.get("config_files"))
    try:
        configured = Decimal(text(inspection.get("configured_refresh")))
    except InvalidOperation as error:
        msg = "MrBoom selected refresh is not numeric"
        raise NativeError(msg) from error
    if (
        (producer.get("width"), producer.get("height")) != geometry
        or number(producer.get("refresh")) != refresh
        or inspection.get("generated_config_selected") is not True
        or inspection.get("agrees") is not True
        or sequence(inspection.get("problems")) != []
        or not paths
        or any(not Path(text(path)).is_absolute() for path in paths)
        or inspection.get("refresh_source") not in paths
        or not configured.is_finite()
        or configured != Decimal(str(refresh))
    ):
        msg = "MrBoom fresh producer and actual selected config timing differ"
        raise NativeError(msg)


def _validate_mrboom_display(
    probe: Mapping[str, object],
    *,
    selected: str,
    geometry: tuple[int, int],
    selection: ImageSelection,
) -> None:
    """Require actual surface or authenticated original-window observations."""
    transition = record(probe.get("transition"))
    emulator = record(transition.get("emulator"))
    display = record(transition.get("stock_launch_display"))
    if (
        display.get("protocol") != selected
        or (display.get("width"), display.get("height")) != geometry
        or display.get("rendered_content") is not True
        or display.get("live") is not True
    ):
        msg = "MrBoom actual display geometry or protocol is missing"
        raise NativeError(msg)
    if selected == "wayland":
        toplevel = display.get("active_toplevel")
        if (
            display.get("observed_gl_context") != "wayland"
            or not isinstance(toplevel, str)
            or not toplevel.startswith("com.libretro.RetroArch: ")
            or "Mr.Boom" not in toplevel
        ):
            msg = "MrBoom native Wayland surface/backend is unobserved"
            raise NativeError(msg)
        return
    window = record(display.get("window"))
    listener = record(window.get("listener"))
    title = display.get("title")
    if (
        selected != "x11"
        or display.get("observed_gl_context") != "gl_sdl"
        or window.get("pid") != emulator.get("pid")
        or window.get("start") != emulator.get("start")
        or number(window.get("window")) <= 0
        or window.get("active") is not True
        or not isinstance(title, str)
        or not title
        or (
            selection.display_backend == "stock-labwc"
            and (
                listener.get("executable") != "/usr/bin/labwc"
                or listener.get("authentication")
                != "SO_PEERCRED-owned-compositor-listener"
                or number(listener.get("pid")) <= 0
                or number(listener.get("start")) <= 0
            )
        )
        or (
            selection.display_backend == "xwayland-openbox"
            and listener
            != {
                "authentication": "inherited-XAUTHORITY-cookie",
                "display": ":0",
            }
        )
    ):
        msg = "MrBoom original authenticated X11 window/backend is unobserved"
        raise NativeError(msg)


def mrboom_display_protocol(
    probe: Mapping[str, object], selection: ImageSelection
) -> object:
    """Select the actual producer contract, never a missing-field fallback."""
    if selection.display_backend == "xwayland-openbox":
        return probe.get("display_protocol")
    return record(probe.get("native_device_consumption")).get("display_protocol")


def validate_mrboom_evidence(  # noqa: PLR0913 - independent stock, geometry, refresh and actual backend are required evidence inputs.
    probe: Mapping[str, object],
    receipt: Mapping[str, object],
    *,
    stock_inventory: Mapping[str, object],
    geometry: tuple[int, int],
    refresh: float = 60,
    display: str = "wayland",
    selection: ImageSelection = _DEFAULT_MRBOOM_SELECTION,
) -> list[dict[str, object]]:
    """Reduce final observations, not readiness or raster changes.

    The receipt must be collected independently from the root input service.
    Returned captures still need independent human review before acceptance.
    """
    _validate_mrboom_timing(probe, geometry=geometry, refresh=refresh)
    _validate_mrboom_forwarding(probe, selection=selection)
    _validate_mrboom_display(
        probe, selected=display, geometry=geometry, selection=selection
    )
    if mrboom_display_protocol(probe, selection) != display or (
        selection.display_backend == "xwayland-openbox" and display != "x11"
    ):
        msg = "MrBoom actual display protocol differs from the selected route"
        raise NativeError(msg)
    transition = record(probe.get("transition"))
    interaction = record(transition.get("interaction"))
    opened = record(interaction.get("menu_open"))
    closed = record(interaction.get("menu_closed"))
    captures = [record(value) for value in sequence(transition.get("captures"))]
    media = record(probe.get("media"))
    if (
        interaction.get("passed") is not True
        or interaction.get("observer_error") is not None
        or "observer_error" not in interaction
        or interaction.get("visual_acceptance") != "unreviewed"
        or opened.get("delivered") is not True
        or closed.get("delivered") is not True
        or [item.get("path") for item in captures] != list(MRBOOM_CAPTURES)
        or sequence(opened.get("captures")) != captures[1:3]
        or record(closed.get("capture")) != captures[3]
        or any(
            (capture.get("width"), capture.get("height")) != geometry
            for capture in captures
        )
        or (
            selection.display_backend == "xwayland-openbox"
            and any(
                capture.get("mechanism")
                != "authenticated-libX11-XGetImage-stock-Pillow"
                for capture in captures
            )
        )
        or not 0 <= number(interaction.get("exit_seconds")) <= MRBOOM_EXIT_SECONDS
        or interaction.get("window_absent") is not True
        or interaction.get("default_context_reset") is not True
        or interaction.get("compatibility_path")
        != (
            MRBOOM_COMPATIBILITY
            if selection.display_backend == "stock-labwc"
            else "unchanged synchronous stock launcher"
        )
        or interaction.get("autonomous_launcher_exit")
        is not (selection.display_backend == "xwayland-openbox")
        or transition.get("same_emulator_exited") is not True
        or type(transition.get("launcher_code")) is not int
        or transition.get("launcher_code") != 0
        or transition.get("forced_teardown") is not False
        or media.get("origin") != "stock-datainit"
        or media.get("catalog_id") != StockContract(selection).catalog_id
        or media.get("stock_path") != MRBOOM_CONTENT
        or MRBOOM_CONTENT not in stock_inventory
        or media.get("entry") != "mrboom/MrBoom.libretro"
        or re.fullmatch(r"[a-f0-9]{32}", text(media.get("identity"))) is None
        or (
            selection.display_backend == "stock-labwc"
            and dict(receipt) != record(interaction.get("hook_receipt"))
        )
    ):
        msg = "MrBoom final interaction, shipped content or exit evidence incomplete"
        raise NativeError(msg)
    if selection.display_backend == "xwayland-openbox":
        validate_legacy_stock_completion(probe)
        if receipt or interaction.get("hook_receipt") is not None or display != "x11":
            msg = "Legacy MrBoom cannot claim native hook completion or Wayland"
            raise NativeError(msg)
    else:
        validate_stock_game_stop(
            probe,
            receipt,
            arguments=[
                "gameStop",
                "mrboom",
                "libretro",
                "mrboom",
                "/userdata/roms/mrboom/MrBoom.libretro",
            ],
        )
    return captures
