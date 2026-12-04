"""Host-only native selection and complete backend coverage accounting.

The coordinator validates native observations and retained captures. This module
aggregates those validated dispositions; it never supplies native proof itself.
"""

import json
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from batocera_gow.host.media_qualification import CaseIdentity, load_cases
from batocera_gow.host.native_remote import NativeError, number, record, sequence, text
from batocera_gow.host.native_transport import validate_native_transport
from batocera_gow.runtime.media_catalog import (
    MRBOOM_CONTENT,
    emulator_case,
    emulator_cases,
    load_catalog,
)
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

RECEIVER_CASES = (
    "stock_combo_exit_held_and_pointer_reset",
    "stock_context_pointer_button",
    "context_switch_without_shortcut_leakage",
    "held_graceful_source_removal_and_recreation",
    "stock_command_once_per_stock_release",
)
PARENT_INPUT_CASES = tuple(
    name + "[" + backend + "]"
    for name in (
        "test_parent_keyboard_press_release_and_modifiers_once",
        "test_parent_pointer_button_and_scroll_once",
        "test_parent_absolute_and_relative_pointer_coordinates_once",
        "test_parent_held_key_is_neutral_after_focus_return",
        "test_parent_locked_relative_motion_and_absolute_return",
        "test_parent_and_stock_gamepad_menu_exit_without_reflection",
    )
    for backend in ("wayland", "x11")
)
OUTCOMES = (
    "passed",
    "failed",
    "skipped-no-media",
    "blocked",
    "interrupted",
    "not-run",
)
NO_MEDIA = "Skipped: no compatible mounted media"
MRBOOM_CAPTURES = (
    "mrboom-title.png",
    "mrboom-menu-open-1.png",
    "mrboom-menu-open-2.png",
    "mrboom-menu-closed.png",
)
XENIA_CASE = "xbox360-xenia-canary"
MAX_XENIA_REVIEW_DESCRIPTION = 1024
XENIA_CAPTURES = (
    "xenia-fresh-before-input.png",
    "xenia-fresh-after-input.png",
    "xenia-cold-before-input.png",
    "xenia-cold-after-input.png",
)
XEMU_CASE = "xbox-xemu"
XEMU_CAPTURES = ("emulator-before-exit.png",)
MAX_XEMU_REVIEW_DESCRIPTION = 1024
LEGACY_VISUAL_CASES = ("mrboom-mrboom", XENIA_CASE)
VISUAL_CASES = (*LEGACY_VISUAL_CASES, XEMU_CASE)
MRBOOM_COMPATIBILITY = "actual stock-dispatched owned gameStop metadata refresh"
NODE_IDENTITY_FIELDS = 3
MRBOOM_CHORD_RECEIPTS = 3
CONTEXT_FIELDS = 2
MRBOOM_EXIT_SECONDS = 10.0
MRBOOM_HOOK_SECONDS = 4.0
LEGACY_RESET_HELPER_SECONDS = 3
LEGACY_FINAL_DEVICE_FIELDS = 5
INPUT_DEVICE_MAJOR = 13
_DEFAULT_MRBOOM_SELECTION = ImageSelection("44", "v3", "stock-labwc")


def visual_cases(selection: ImageSelection) -> tuple[str, ...]:
    """Require selected-guest review for native44 xemu, not the legacy route."""
    return (
        VISUAL_CASES
        if selection.display_backend == "stock-labwc"
        else LEGACY_VISUAL_CASES
    )


def validate_native_final_route(consumption: Mapping[str, object]) -> None:
    """Require the sole final keyboard's actual LabWC FD admission.

    Wayland clients receive compositor keyboard events, not direct evdev reads.
    The application pad must still be opened independently by the emulator.
    """
    route = record(consumption.get("final_route"))
    device = record(route.get("device"))
    final = sequence(consumption.get("final_device"))
    node = sequence(device.get("node_identity"))
    admission = [record(item) for item in sequence(route.get("admission"))]
    source = record(consumption.get("final_source"))
    creator = record(device.get("creator"))
    devt = device.get("devt")
    if (
        route.get("route") != "stock-final-keyboard-to-LabWC-libinput"
        or consumption.get("display_protocol") not in ("wayland", "x11")
        or type(devt) is not int
        or not isinstance(devt, int)
        or devt < 0
        or final != [os.major(devt), os.minor(devt)]
        or len(node) != NODE_IDENTITY_FIELDS
        or node[-1] != devt
        or not admission
        or any(
            sequence(item.get("node_identity")) != node
            or type(item.get("fd")) is not int
            or number(item.get("fd")) < 0
            for item in admission
        )
        or len({item["fd"] for item in admission}) != len(admission)
        or creator.get("pid") != source.get("pid")
        or creator.get("start") != source.get("start")
        or type(device.get("creator_fd")) is not int
        or number(device.get("creator_fd")) < 0
    ):
        msg = "Native final keyboard LabWC admission evidence incomplete"
        raise NativeError(msg)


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


def _mrboom_display_protocol(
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
    if _mrboom_display_protocol(probe, selection) != display or (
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


def validate_legacy_stock_completion(probe: Mapping[str, object]) -> None:
    """Require full defaults and a real helper strictly after original stock exit."""
    completion = record(probe.get("legacy_stock_completion"))
    baseline = record(probe.get("legacy_default_context"))
    helper = record(completion.get("helper"))
    source = record(completion.get("helper_source"))
    device = sequence(completion.get("device_before"))
    consumption = record(probe.get("native_device_consumption"))
    final_source = record(consumption.get("final_source"))
    emulator = record(record(probe.get("transition")).get("emulator"))
    termination = record(probe.get("termination_observation"))
    launcher = record(termination.get("launcher"))
    ended = record(termination.get("emulator"))
    display = record(record(probe.get("transition")).get("stock_launch_display"))
    window = record(display.get("window"))
    observer = record(completion.get("observer"))
    reader = record(completion.get("event_reader"))
    reader_node = sequence(reader.get("node_identity"))
    times = [
        number(completion.get(key))
        for key in (
            "original_window_absent_observed_monotonic",
            "original_emulator_dead_observed_monotonic",
            "original_return_observed_monotonic",
            "started_monotonic",
            "completed_monotonic",
        )
    ]
    requested = ["/usr/bin/python3", "/usr/bin/hotkeygen", "--send", "menu"]
    observed = sequence(helper.get("observed_argv"))
    if (
        completion.get("status") != "passed"
        or completion.get("kind") != "live default-context check"
        or completion.get("post_original_launcher_return") is not True
        or completion.get("emulator") != emulator
        or termination.get("mechanism") != "pidfd-and-stock-launcher"
        or termination.get("launcher_source")
        != StockContract(LEGACY_SELECTION).launcher_source
        or any(ended.get(key) != emulator.get(key) for key in ("pid", "start"))
        or ended.get("live") is not False
        or display.get("protocol") != "x11"
        or completion.get("window") != window.get("window")
        or any(window.get(key) != emulator.get(key) for key in ("pid", "start"))
        or window.get("active") is not True
        or window.get("listener")
        != {
            "authentication": "inherited-XAUTHORITY-cookie",
            "display": ":0",
        }
        or any(
            record(completion.get("launcher")).get(key) != launcher.get(key)
            for key in ("pid", "start", "code")
        )
        or type(record(completion.get("launcher")).get("code")) is not int
        or record(completion.get("launcher")).get("code") != 0
        or type(completion.get("window")) is not int
        or number(completion.get("window")) <= 0
        or any(
            type(actor.get(key)) is not int or number(actor.get(key)) <= 1
            for actor in (emulator, launcher)
            for key in ("pid", "start")
        )
        or emulator.get("pid") == launcher.get("pid")
        or type(observer.get("pid")) is not int
        or number(observer.get("pid")) <= 1
        or helper.get("parent") != observer.get("pid")
        or helper.get("uid") != observer.get("uid")
        or any(
            type(helper.get(key)) is not int or number(helper.get(key)) < 0
            for key in ("executable_device", "pid_namespace_device")
        )
        or any(
            type(helper.get(key)) is not int or number(helper.get(key)) <= 0
            for key in ("executable_inode", "pid_namespace_inode")
        )
        or not all(0 < value < float("inf") for value in times)
        or not times[0] <= times[1] <= times[2] < times[3] < times[4]
        or times[4] - times[3] > LEGACY_RESET_HELPER_SECONDS
        or not isinstance(baseline.get("name"), str)
        or not baseline.get("name")
        or record(baseline.get("keys")).get("menu") not in (57, [57])
        or completion.get("baseline_context") != baseline
        or completion.get("reset_context") != baseline
        or len(device) != LEGACY_FINAL_DEVICE_FIELDS
        or device != sequence(completion.get("device_after"))
        or device[:2] != [final_source.get("pid"), final_source.get("start")]
        or type(device[-1]) is not int
        or number(device[-1]) < 0
        or os.major(int(number(device[-1]))) != INPUT_DEVICE_MAJOR
        or consumption.get("final_device")
        != [os.major(int(number(device[-1]))), os.minor(int(number(device[-1])))]
        or type(reader.get("fd")) is not int
        or number(reader.get("fd")) < 0
        or len(reader_node) != NODE_IDENTITY_FIELDS
        or any(type(value) is not int or number(value) < 0 for value in reader_node)
        or number(reader_node[1]) <= 0
        or reader_node[-1] != device[-1]
        or completion.get("injection_kind") != "stock43-helper-virtual-keyboard"
        or completion.get("events") != [[1, 57, 1], [1, 57, 0]]
        or completion.get("neutral") is not True
        or completion.get("service_retired") is not False
        or completion.get("not_gameplay_or_physical_forwarding_proof") is not True
        or helper.get("requested_argv") != requested
        or observed != requested
        or type(helper.get("returncode")) is not int
        or helper.get("returncode") != 0
        or any(
            type(helper.get(key)) is not int or number(helper.get(key)) <= 1
            for key in ("pid", "start", "parent")
        )
        or type(helper.get("uid")) is not int
        or number(helper.get("uid")) <= 0
        or source.get("source_pid") != helper.get("pid")
        or source.get("name") != "virtual keyboard"
        or source.get("role") != "shortcut"
        or re.fullmatch(r"input[0-9]+", text(source.get("sysname"))) is None
        or not Path(text(source.get("node"))).is_absolute()
        or consumption.get("final_route") is not None
    ):
        msg = (
            "Legacy original stock completion or independent live default "
            "check incomplete"
        )
        raise NativeError(msg)


def validate_stock_game_stop(
    probe: Mapping[str, object],
    receipt: Mapping[str, object],
    *,
    arguments: list[str],
) -> None:
    """Require the independent callback, original actors and unchanged final route."""
    transition = record(probe.get("transition"))
    emulator = record(transition.get("emulator"))
    launcher = record(record(probe.get("termination_observation")).get("launcher"))
    receipt_emulator = record(receipt.get("emulator"))
    receipt_launcher = record(receipt.get("launcher"))
    notification = record(receipt.get("notification_observed"))
    baseline_context = sequence(receipt.get("baseline_context"))
    if (
        receipt.get("status") != "passed"
        or receipt.get("event") != "gameStop"
        or sequence(receipt.get("arguments")) != arguments
        or any(
            receipt.get(key) is not True
            for key in (
                "effective_executable",
                "request_accepted",
                "metadata_change",
                "emulator_exited",
                "default_context_reset",
                "stock_dispatched",
                "independent",
            )
        )
        or not 0 <= number(receipt.get("request_seconds")) <= MRBOOM_HOOK_SECONDS
        or len(baseline_context) != CONTEXT_FIELDS
        or not isinstance(baseline_context[0], str)
        or not baseline_context[0]
        or not record(baseline_context[1])
        or any(
            not (
                type(value) is int
                or isinstance(value, str)
                or (
                    isinstance(value, list)
                    and bool(value)
                    and all(type(code) is int for code in value)
                )
            )
            for value in record(baseline_context[1]).values()
        )
        or receipt.get("baseline_context") != receipt.get("reset_context")
        or not record(receipt.get("device_before"))
        or receipt.get("device_before") != receipt.get("device_after")
        or not sequence(receipt.get("admission_before"))
        or receipt.get("admission_before") != receipt.get("admission_after")
        or any(
            receipt_emulator.get(key) != emulator.get(key)
            or receipt_launcher.get(key) != launcher.get(key)
            or type(receipt_emulator.get(key)) is not int
            or number(receipt_emulator.get(key)) <= 1
            or type(receipt_launcher.get(key)) is not int
            or number(receipt_launcher.get(key)) <= 1
            for key in ("pid", "start")
        )
        or receipt_emulator.get("pid") == receipt_launcher.get("pid")
        or notification.get("action") != "change"
        or type(notification.get("monotonic_ns")) is not int
        or number(notification.get("monotonic_ns")) <= 0
    ):
        msg = "Independent stock gameStop receipt refused or incomplete"
        raise NativeError(msg)
    consumption = record(probe.get("native_device_consumption"))
    validate_native_final_route(consumption)
    route = record(consumption.get("final_route"))
    if (
        receipt.get("device_before") != route.get("device")
        or receipt.get("admission_before") != route.get("admission")
        or notification.get("node")
        != record(record(route.get("device")).get("source")).get("node")
    ):
        msg = "Stock hook changed the observed final device or LabWC admission"
        raise NativeError(msg)


def review_mrboom_report(
    report: Mapping[str, object],
    *,
    reviewer: str,
    accepted: Sequence[str],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Accept explicitly reviewed title/menu/title images, preserving raw outcome.

    The caller independently checks retained private files. Producer pass flags
    never supply the human content judgments.
    """
    return _review_native_report(
        report=report,
        name="mrboom-mrboom",
        reviewer=reviewer,
        judgments={
            "mrboom-title.png": "MrBoom title",
            "mrboom-menu-open-1.png": "RetroArch Quick Menu",
            "mrboom-menu-open-2.png": "RetroArch Quick Menu",
            "mrboom-menu-closed.png": "MrBoom title returned",
        }
        if len(accepted) == len(MRBOOM_CAPTURES)
        and set(accepted) == set(MRBOOM_CAPTURES)
        else {},
        captures_required=MRBOOM_CAPTURES,
        artifacts=artifacts,
    )


def review_xenia_report(
    report: Mapping[str, object],
    *,
    reviewer: str,
    judgments: Mapping[str, object],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Require an independent description of both selected guest input responses.

    Each fresh/cold judgment names the observed before/after state and response,
    with literal true render and controller-response decisions. These are review
    inputs, never conclusions supplied by Windows discovery or raster changes.
    The artifact caller must first revalidate the complete native machine proof.
    """
    health = record(report.get("service_health", {}))
    if (
        set(judgments) != {"fresh", "cold"}
        or re.fullmatch(r"[a-f0-9]{64}", str(health.get("wolf_id"))) is None
        or not isinstance(health.get("wolf_started"), str)
        or not str(health["wolf_started"]).strip()
        or health.get("wolf_running") is not True
        or health.get("pulse_socket") is not True
        or any(
            type(health.get(key)) is not int or number(health[key]) <= 0
            for key in ("pulse_sinks", "pulse_sources")
        )
    ):
        msg = "Xenia review requires fresh/cold judgments and healthy host services"
        raise NativeError(msg)
    for value in judgments.values():
        decision = record(value)
        if (
            set(decision)
            != {
                "rendered_content",
                "controller_response",
                "before",
                "after",
                "response",
            }
            or decision.get("rendered_content") is not True
            or decision.get("controller_response") is not True
            or any(
                not isinstance(decision.get(key), str)
                or not str(decision[key]).strip()
                or len(str(decision[key])) > MAX_XENIA_REVIEW_DESCRIPTION
                for key in ("before", "after", "response")
            )
        ):
            msg = (
                "Xenia review requires actual guest rendering "
                "and defined input response"
            )
            raise NativeError(msg)
    return _review_native_report(
        report=report,
        name=XENIA_CASE,
        reviewer=reviewer,
        judgments=dict(judgments),
        captures_required=XENIA_CAPTURES,
        artifacts=artifacts,
    )


def review_xemu_report(
    report: Mapping[str, object],
    *,
    reviewer: str,
    judgments: Mapping[str, object],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Require an independent selected-guest description, never BIOS animation."""
    description = judgments.get("description")
    if (
        ImageSelection.from_record(report).display_backend != "stock-labwc"
        or set(judgments) != {"selected_guest", "bios_only", "description"}
        or judgments.get("selected_guest") is not True
        or judgments.get("bios_only") is not False
        or not isinstance(description, str)
        or not description.strip()
        or len(description) > MAX_XEMU_REVIEW_DESCRIPTION
    ):
        msg = "Xemu review requires actual selected guest, not BIOS-only output"
        raise NativeError(msg)
    return _review_native_report(
        report=report,
        name=XEMU_CASE,
        reviewer=reviewer,
        judgments=dict(judgments),
        captures_required=XEMU_CAPTURES,
        artifacts=artifacts,
    )


def _review_native_report(  # noqa: PLR0913 - explicit case, judgment and retained-artifact authorities.
    *,
    report: Mapping[str, object],
    name: str,
    reviewer: str,
    judgments: dict[str, object],
    captures_required: Sequence[str],
    artifacts: Mapping[str, str],
) -> dict[str, object]:
    """Apply only visual judgments; preserve every native and host failure."""
    rows = [record(row) for row in sequence(report.get("cases"))]
    matches = [row for row in rows if row.get("name") == name]
    machine_passed = report.get("status") == "passed"
    selection = ImageSelection.from_record(report)
    if report.get("tier") == "regression":
        pending = aggregate_regression(
            cases=[
                {**row, "visual_acceptance": "accepted"}
                if row.get("name") in visual_cases(selection)
                else row
                for row in rows
            ],
            receivers=sequence_rows(report.get("receiver_checks")),
            evidence_complete=report.get("evidence_complete") is True,
            cleanup_complete=report.get("cleanup_complete") is True,
            interrupted=bool(report.get("interruption")),
            selection=selection,
            parent_input=(
                record(report.get("parent_input"))
                if selection.display_backend == "stock-labwc"
                else None
            ),
            image=text(report.get("image")),
            build_id=text(report.get("build_id")),
        )
        machine_passed = pending.get("full_regression_gate") is True
    if (
        len(matches) != 1
        or not machine_passed
        or report.get("evidence_complete") is not True
        or report.get("cleanup_complete") is not True
        or report.get("errors")
        or report.get("interruption")
        or report.get("publication_error")
        or report.get("diagnostic_only") is True
        or report.get("experimental_overlay")
        or report.get("qualification_eligible") is False
        or (
            report.get("service_health") is not None
            and (
                record(report["service_health"]).get("wolf_running") is not True
                or record(report["service_health"]).get("pulse_socket") is not True
            )
        )
        or not reviewer.strip()
        or not judgments
    ):
        msg = "Native review requires successful machine evidence and all judgments"
        raise NativeError(msg)
    row = matches[0]
    captures = record(row.get("captures"))
    cleanup = record(row.get("cleanup"))
    if (
        row.get("status") != "passed"
        or row.get("errors")
        or cleanup.get("status") != "passed"
        or any(
            cleanup.get(key) is not True
            for key in ("lobby_absent", "container_absent", "state_removed")
        )
        or record(row.get("evidence")).get("assertions_validated") is not True
        or not captures
        or any(
            artifact != path or artifacts.get(artifact) != path
            for artifact, path in captures.items()
        )
        or any(name + "-" + capture not in captures for capture in captures_required)
    ):
        msg = "Reviewed artifacts differ or machine/cleanup outcome failed"
        raise NativeError(msg)
    visual: dict[str, object] = {
        "status": "accepted",
        "case": name,
        "reviewer": text(reviewer),
        "captures": {
            capture: captures[name + "-" + capture] for capture in captures_required
        },
        "judgments": judgments,
    }
    reviewed = dict(report)
    reviewed["visual_acceptance"] = visual
    reviewed["cases"] = [
        {**item, "visual_acceptance": "accepted", "visual_review": visual}
        if item.get("name") == name
        else item
        for item in rows
    ]
    if report.get("tier") == "regression":
        reviewed.update(
            aggregate_regression(
                cases=sequence_rows(reviewed["cases"]),
                receivers=sequence_rows(report.get("receiver_checks")),
                evidence_complete=True,
                cleanup_complete=True,
                selection=selection,
                parent_input=(
                    record(report.get("parent_input"))
                    if selection.display_backend == "stock-labwc"
                    else None
                ),
                image=text(report.get("image")),
                build_id=text(report.get("build_id")),
            )
        )
    else:
        reviewed["acceptance_complete"] = all(
            item.get("name") not in visual_cases(selection)
            or item.get("visual_acceptance") == "accepted"
            for item in sequence_rows(reviewed["cases"])
        )
    return reviewed


def sequence_rows(value: object) -> list[dict[str, object]]:
    """Validate retained matrix row objects at the JSON boundary."""
    return [record(item) for item in sequence(value)]


def outcome_counts(rows: Sequence[dict[str, object]]) -> dict[str, int]:
    """Count dispositions without conflating eligibility with passing coverage."""
    return {
        status: sum(row.get("status") == status for row in rows) for status in OUTCOMES
    }


def native_transport_complete(
    receiver: Mapping[str, object], *, selection: ImageSelection
) -> bool:
    """Revalidate the same-case raw proof, capture paths and owned identities.

    Args:
        receiver: Complete retained receiver case, not five check summaries.
        selection: Selected release/backend whose raw transport proof is required.

    Returns:
        Whether the independent root/app proof and all capture/ownership joins
        agree. A NativeError validation refusal returns False.
    """
    try:
        evidence = record(receiver.get("native_transport"))
        checked = validate_native_transport(
            evidence, expected=record(evidence.get("expected"))
        )
        root = record(evidence.get("root"))
        reference = record(record(receiver.get("report")).get("native_transport"))
        captures = record(receiver.get("captures"))
        ownership = record(receiver.get("ownership"))
        expected = record(evidence.get("expected"))
        if (expected.get("release") == "43.1" and expected.get("backend") == "x11") != (
            selection.display_backend == "xwayland-openbox"
        ):
            return False
        consumer_raw_key = (
            text(receiver.get("name")) + "-native-transport-consumers-raw.json"
        )
        return (
            evidence.get("checks") == checked
            and captures.get(text(root.get("raw_path"))) == root.get("raw_path")
            and reference.get("path") == "native-transport-consumers.json"
            and reference.get("status")
            == (
                "terminal-fault"
                if selection.display_backend == "xwayland-openbox"
                else "passed"
            )
            and reference.get("binding") == evidence.get("binding")
            and captures.get(consumer_raw_key) == consumer_raw_key
            and ownership.get("case_id") == expected.get("run_id")
            and ownership.get("container_id") == expected.get("container_id")
        )
    except NativeError:
        return False


def parent_input_complete(
    parent_input: Mapping[str, object] | None,
    *,
    image: str | None,
    build_id: str | None,
) -> bool:
    """Require all exact normal-candidate parent cases and independent cleanup."""
    if parent_input is None:
        return False
    parent_rows = sequence_rows(parent_input.get("cases"))
    return (
        parent_input.get("status") == "passed"
        and image is not None
        and build_id is not None
        and parent_input.get("image") == image
        and parent_input.get("build_id") == build_id
        and parent_input.get("normal_candidate") is True
        and parent_input.get("experimental_overlay") is False
        and parent_input.get("evidence_complete") is True
        and parent_input.get("cleanup_complete") is True
        and type(parent_input.get("exit_code")) is int
        and parent_input.get("exit_code") == 0
        and len(parent_rows) == len(PARENT_INPUT_CASES)
        and {row.get("name") for row in parent_rows} == set(PARENT_INPUT_CASES)
        and all(row.get("status") == "passed" for row in parent_rows)
    )


def required_dispositions(
    cases: Sequence[dict[str, object]],
    expected: Sequence[str],
    errors: list[str],
) -> dict[str, dict[str, object]]:
    """Index exact case identities while preserving every independent refusal."""
    indexed: dict[str, dict[str, object]] = {}
    for row in cases:
        name = row.get("name")
        if not isinstance(name, str) or name not in expected or name in indexed:
            errors.append("Unknown or duplicate case disposition")
            continue
        indexed[name] = row
        if row.get("status") not in OUTCOMES:
            errors.append("Unknown case outcome: " + name)
        if row.get("status") == "skipped-no-media" and (
            name in ("frontend", "receivers") or row.get("reason") != NO_MEDIA
        ):
            errors.append("Unexplained or non-media skip: " + name)
    for name in expected:
        if name not in indexed:
            errors.append("Missing required case: " + name)
            indexed[name] = {
                "name": name,
                "status": "not-run",
                "reason": "Missing required case disposition",
            }
    return indexed


def aggregate_regression(  # noqa: PLR0913 - source selection and independent evidence/cleanup/interruption gates remain explicit.
    cases: Sequence[dict[str, object]],
    receivers: Sequence[dict[str, object]],
    *,
    evidence_complete: bool,
    cleanup_complete: bool,
    interrupted: bool = False,
    selection: ImageSelection = LEGACY_SELECTION,
    parent_input: Mapping[str, object] | None = None,
    image: str | None = None,
    build_id: str | None = None,
) -> dict[str, object]:
    """Evaluate the selected release's exact required backend and renderer rows.

    Args:
        cases: Coordinator-validated dispositions, including frontend/receivers.
        receivers: Independently validated receiver assertions, not emulator proof.
        evidence_complete: Run-level publication and transfer acceptance.
        cleanup_complete: Independent owned-resource cleanup acceptance.
        interrupted: Whether isolation/discovery or operator interruption occurred.
        selection: Exact stock release/backend declarations required by the gate.
        parent_input: Validated normal producer/consumer process evidence on44.
        image: Exact selected immutable image required by native44 parent proof.
        build_id: Exact selected build required by native44 parent proof.

    Returns:
        Gate outcome, eight backend rows, separate case counts and exit coverage.
        Missing, duplicate, unknown or unexplained skipped rows fail closed.
    """
    required_receivers = set(RECEIVER_CASES)
    declarations = emulator_cases(selection)
    expected = ["frontend", "receivers", *(case.identifier for case in declarations)]
    errors: list[str] = []
    indexed = required_dispositions(cases, expected, errors)
    receiver_names = [row.get("name") for row in receivers]
    receiver_ok = (
        len(receiver_names) == len(required_receivers)
        and all(isinstance(name, str) for name in receiver_names)
        and set(receiver_names) == required_receivers
        and all(row.get("status") == "passed" for row in receivers)
    )
    if not native_transport_complete(indexed["receivers"], selection=selection):
        errors.append("Eight independent native input diagnostics incomplete")
        receiver_ok = False
    parent_ok = selection.display_backend != "stock-labwc"
    if not parent_ok:
        parent_ok = parent_input_complete(parent_input, image=image, build_id=build_id)
    if not parent_ok:
        errors.append("Exact normal parent keyboard/pointer regression incomplete")
    matrix: list[dict[str, object]] = []
    groups: dict[tuple[str, str, str], list[dict[str, object]]] = {}
    for case in declarations:
        groups.setdefault((case.system, case.backend, case.core), []).append(
            indexed[case.identifier]
        )
    for (system, backend, core), variants in groups.items():
        statuses = [row.get("status") for row in variants]
        status = (
            "passed"
            if all(value == "passed" for value in statuses)
            else "skipped-no-media"
            if all(value == "skipped-no-media" for value in statuses)
            else next(
                (
                    value
                    for value in ("failed", "interrupted", "blocked", "not-run")
                    if value in statuses
                ),
                "failed",
            )
        )
        matrix.append(
            {
                "system": system,
                "backend": backend,
                "core": core,
                "status": status,
                "variants": variants,
                "reason": NO_MEDIA
                if status == "skipped-no-media"
                else "See independent variant observations",
            }
        )
    ordered = [indexed[name] for name in expected]
    passing_emulators = [
        case.identifier
        for case in declarations
        if indexed[case.identifier].get("status") == "passed"
    ]
    passed = (
        not errors
        and not interrupted
        and evidence_complete
        and cleanup_complete
        and receiver_ok
        and all(
            indexed[name].get("status") == "passed"
            for name in ("frontend", "receivers")
        )
        and all(row.get("status") == "passed" for row in matrix)
    )
    visual_ok = all(
        name not in indexed or indexed[name].get("visual_acceptance") == "accepted"
        for name in visual_cases(selection)
    )
    return {
        "status": "passed" if passed and visual_ok else "failed",
        "full_regression_gate": passed and visual_ok,
        "acceptance_complete": passed and visual_ok,
        "parent_input_gate": parent_ok,
        "regression_matrix": matrix,
        "counts": outcome_counts(ordered),
        "backend_counts": outcome_counts(matrix),
        "aggregation_errors": errors,
        "evidence_complete": evidence_complete,
        "cleanup_complete": cleanup_complete,
        "emulator_exit_cases": passing_emulators,
        "emulator_exit_coverage": (
            "Native Guide+Start observed exit: " + ", ".join(passing_emulators)
            if passing_emulators
            else "No emulator exit coverage"
        ),
    }


@dataclass(frozen=True)
class QualifiedInput:
    """A privately retained, validated exact-input qualification and replay record."""

    identity: CaseIdentity
    selection: dict[str, object]
    probe: dict[str, object]
    proof_path: str


def canonical_identity(value: object) -> str:
    """Serialize an exact backend or prerequisite identity deterministically."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def case_identity(
    name: str,
    probe: Mapping[str, object],
    image: str,
    *,
    selection: ImageSelection,
    build_id: str,
) -> CaseIdentity:
    """Derive private qualification identity from already-validated native evidence.

    Args:
        name: Exact implemented backend/renderer case.
        probe: Validated final emulator report, never a public case template.
        image: Inspected immutable image ID.
        build_id: Exact unique build identity from packaged build evidence.
        selection: Verified packaged release, CPU variant and display backend.

    Returns:
        Identity compatible with the retained selected-run qualification format.
    """
    case = emulator_case(name)
    profile = probe.get("profile")
    media = probe.get("media")
    prerequisites = probe.get("prerequisites")
    if not isinstance(profile, dict) or not isinstance(media, dict):
        msg = "Validated profile/media identity required"
        raise TypeError(msg)
    if case.backend == "duckstation":
        if not isinstance(prerequisites, dict) or not isinstance(
            prerequisites.get("bios"), dict
        ):
            msg = "Validated BIOS identity required"
            raise TypeError(msg)
        firmware = canonical_identity(prerequisites["bios"])
        variant = "duckstation-qt/" + case.renderer
    else:
        firmware = (
            canonical_identity(prerequisites)
            if case.backend in ("xemu", "xenia-canary")
            else "stock-"
            + case.system
            + (
                "-shipped-datainit-no-external-firmware"
                if case.system == "mrboom"
                else "-cartridge-route-no-external-firmware-declared"
            )
        )
        variant = canonical_identity(probe.get("backend_identity"))
        if case.system == "mrboom":
            variant = canonical_identity(
                {
                    "backend": probe.get("backend_identity"),
                    "display_protocol": _mrboom_display_protocol(probe, selection),
                }
            )
    return CaseIdentity(
        name,
        case.system,
        case.backend,
        case.core,
        variant,
        str(media.get("catalog_id")),
        image,
        str(media.get("identity")),
        canonical_identity(profile),
        str(probe.get("assertions")),
        firmware,
        image_profile=selection.profile,
        build_id=build_id,
    )


def advertised_coverage(
    qualified: Sequence[str],
    selected: Sequence[str],
    *,
    project_root: Path = Path(),
    selection: ImageSelection = LEGACY_SELECTION,
) -> dict[str, object]:
    """Expose advertised mappings without inflating qualification.

    Args:
        qualified: Exact definitions with validated current-input proof.
        selected: Definitions selected for this run, not passing results.
        project_root: Explicit root containing the declared catalog and case assets.
        selection: Verified packaged selection whose stock catalog is advertised.

    Returns:
        All stock systems/mappings, declared variants, rights/prerequisite gaps
        and independent inventory/selection counts. No private identity is emitted.
    """
    catalog_path = (
        project_root / "tests/assets/media" / StockContract(selection).catalog_asset
    )
    catalog = load_catalog(catalog_path, selection=selection)
    definitions = load_cases(
        project_root / "tests/assets/media/cases.json",
        catalog_path=catalog_path,
        selection=selection,
    )
    mappings: list[dict[str, object]] = []
    systems: list[dict[str, object]] = []
    for system in catalog.systems:
        systems.append(
            {
                "system": system.system,
                "directory": system.directory,
                "formats": list(system.extensions),
                "mapping_count": len(system.backends),
                "disposition": "advertised-not-native-proof"
                if system.backends
                else "non-ROM-category",
            }
        )
        for backend, core in system.backends:
            cases = [
                case
                for case in definitions
                if (case.system, case.backend, case.core)
                == (system.system, backend, core)
            ]
            mappings.append(
                {
                    "system": system.system,
                    "backend": backend,
                    "core": core,
                    "status": "qualified-selected"
                    if any(
                        case.identifier in qualified and case.identifier in selected
                        for case in cases
                    )
                    else "qualified-not-selected"
                    if any(case.identifier in qualified for case in cases)
                    else "unqualified"
                    if cases
                    else "no-executable-definition",
                    "definitions": [
                        {
                            "case": case.identifier,
                            "variant": case.variant,
                            "required": case.required,
                            "route": case.route,
                            "rights": case.rights,
                            "prerequisites": case.firmware,
                            "gaps": list(case.gaps),
                            "qualification": "qualified-exact-input"
                            if case.identifier in qualified
                            else "unqualified",
                            "selected": case.identifier in selected,
                        }
                        for case in cases
                    ],
                }
            )
    return {
        "catalog_id": catalog.catalog_id,
        "inventory_counts": dict(
            zip(
                ("systems", "emulators", "backend_core_pairs", "mappings"),
                catalog.counts(),
                strict=True,
            )
        ),
        "qualified_definition_count": len(qualified),
        "selected_definition_count": len(selected),
        "unqualified_mapping_count": sum(
            row["status"] in ("unqualified", "no-executable-definition")
            for row in mappings
        ),
        "systems": systems,
        "mappings": mappings,
    }
