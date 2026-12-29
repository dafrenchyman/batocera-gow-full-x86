"""Effect-free xenia evidence validation shared by live and retained readers."""

import base64
import re

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.host.native.validation.stock_completion import (
    CONTEXT_FIELDS,
    validate_legacy_stock_completion,
    validate_native_final_route,
)
from batocera_gow.runtime.diagnostics.emulators.xenia.observer import observed_input
from batocera_gow.runtime.emulators.xenia.install import selected_canary_command
from batocera_gow.runtime.stock_contract import StockContract


def validate_xenia(
    report: dict[str, object],
    consumption: dict[str, object],
    display: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Keep Winebus/Linux discovery distinct from real Windows and guest proof."""
    if (
        consumption.get("input_source") != "stock-Winebus-Windows-SDL"
        or consumption.get("stock_exit_context") != "xenia"
        or not sequence(consumption.get("prefix_pad_readers"))
        or consumption.get("windows_samples") != "raw-and-mapped-press-axis-release"
        or record(consumption.get("environment")).get("suite_mapping_consumed")
        is not True
        or record(consumption.get("environment")).get("WINEARCH") != "win64"
        or record(report.get("windows_observer")).get("sampled_press_axis_release")
        is not True
        or any(
            display.get(key) is not True
            for key in ("selected_disc_open", "render_window", "non_dialog")
        )
    ):
        msg = "Xenia selected guest or real Windows sampling evidence incomplete"
        raise NativeError(msg)
    if settings.image_selection.display_backend == "stock-labwc":
        validate_native_final_route(consumption)
    else:
        validate_legacy_stock_completion(report)


def validate_legacy_wine_process(
    report: dict[str, object],
    selected: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Reject source-only43 PE ancestry and cross-release Wine identities."""
    stock = StockContract(settings.image_selection)
    backend = record(report.get("backend_identity"))
    process = record(backend.get("process"))
    emulator = record(record(report.get("transition")).get("emulator"))
    launcher = record(record(report.get("termination_observation")).get("launcher"))
    observer = record(record(report.get("legacy_stock_completion")).get("observer"))
    argv = sequence(process.get("argv"))
    # Wine's in-place procfs argv rewrite can leave trailing NUL padding.
    while argv and argv[-1] == "":
        argv.pop()
    if (
        backend.get("variant") != "xenia-canary"
        or backend.get("executable") != "/usr/xenia-canary/xenia_canary.exe"
        or backend.get("wine") != stock.wine
        or backend.get("wine_loader") != stock.wine_preloader
        or backend.get("wine_server_parented") is not False
        or backend.get("copied_pe_matches_stock") is not True
        or sequence(backend.get("stock_source"))
        != list(stock.emulator_sources("xenia-canary"))
        or any(process.get(key) != emulator.get(key) for key in ("pid", "start"))
        or process.get("parent") != launcher.get("pid")
        or type(process.get("uid")) is not int
        or process.get("uid") != observer.get("uid")
        or number(process.get("uid")) <= 0
        or process.get("prefix") != "/userdata/system/wine-bottles/xbox360"
        or not all(isinstance(value, str) for value in argv)
        or not selected_canary_command(
            command=[text(value) for value in argv],
            rom="/userdata/roms/" + text(selected.get("entry")),
            selection=settings.image_selection,
        )
    ):
        msg = (
            "Selected43 original Wine PE process identity or launcher ancestry differs"
        )
        raise NativeError(msg)


def validate_xenia_session(
    case: NativeCase,
    combined: dict[str, object],
    session: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Bind actual session observations to retained captures and Windows samples."""
    phase = text(session.get("phase"))
    response = record(session.get("guest_response"))
    readiness = record(session.get("prefix_readiness"))
    gpu = record(session.get("gpu_libraries"))
    emulator = record(record(session.get("transition")).get("emulator"))
    completion = record(session.get("stock_completion"))
    forwarding = record(record(session.get("chord")).get("ordinary_forwarding"))
    legacy = StockContract(settings.image_selection).legacy
    route = (
        record(record(session.get("native_device_consumption")).get("final_route"))
        if not legacy
        else {}
    )
    context = sequence(forwarding.get("context"))
    expected = [
        "xenia-" + phase + "-" + point + "-input.png" for point in ("before", "after")
    ]
    if (
        response.get("status") != "pending-visual-review"
        or response.get("actions")
        != ["A-plus-left-X", "neutral-release", "Start", "neutral-release"]
        or [response.get("before"), response.get("after")] != expected
        or readiness.get("before_launch") != ("absent" if phase == "fresh" else "ready")
        or readiness.get("warm") != "ready"
        or readiness.get("cold_after_exit") is not True
        or session.get("process_observers_closed") is not True
        or completion.get("window_absent") is not True
        or completion.get("default_context_reset") is not True
        or completion.get("autonomous_launcher_exit") is not legacy
        or forwarding.get("status") != "passed"
        or forwarding.get("action") != "exit"
        or forwarding.get("route")
        != (
            "owned-uinput-stock-evmapy-adapter-stock-hotkeygen"
            if legacy
            else "session-owned-pad-stock-evmapy-stock-hotkeygen-same-final"
        )
        or forwarding.get("shortcut_api_used") is not False
        or forwarding.get("neutral") is not True
        or forwarding.get("expected_keys") != [56, 62]
        or forwarding.get("events")
        != [[1, key, value] for value in (1, 0) for key in (56, 62)]
        or len(context) != CONTEXT_FIELDS
        or context[0] != "xenia"
        or record(context[1]).get("exit") != [56, 62]
        or forwarding.get("device")
        != (
            record(session.get("legacy_stock_completion")).get("device_before")
            if legacy
            else route.get("device")
        )
        or forwarding.get("admission") != (None if legacy else route.get("admission"))
        or (
            legacy
            and forwarding.get("event_reader")
            != record(session.get("legacy_stock_completion")).get("event_reader")
        )
        or gpu.get("status") != "passed"
        or gpu.get("stock_library_path_replaced") is not True
        or gpu.get("cuda_preload") is not True
        or any(gpu.get(key) != emulator.get(key) for key in ("pid", "start"))
        or any(
            not isinstance(gpu.get(key), str)
            or re.fullmatch(r"lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*", str(gpu[key]))
            is None
            for key in ("cuda", "vulkan_driver")
        )
        or not sequence(gpu.get("injected_dependencies"))
        or any(
            not isinstance(value, str)
            or re.fullmatch(r"lib[A-Za-z0-9_.+-]+\.so(?:\.[0-9]+)*", value) is None
            for value in sequence(gpu.get("injected_dependencies"))
        )
    ):
        msg = "Xenia guest, prefix, GPU or process-lifetime observations incomplete"
        raise NativeError(msg)
    captures = [record(value) for value in sequence(combined.get("captures"))]
    for name in expected:
        matches = [capture for capture in captures if capture.get("path") == name]
        if (
            len(matches) != 1
            or matches[0].get("width") != settings.requested_mode.width
            or matches[0].get("height") != settings.requested_mode.height
            or case.name + "-" + name not in case.captures
        ):
            msg = "Xenia selected before/after frame evidence incomplete"
            raise NativeError(msg)
    observer_name = case.name + "-xenia-" + phase + "-windows-observer.json"
    if observer_name not in case.captures:
        msg = "Xenia retained real Windows observer evidence missing"
        raise NativeError(msg)


def validate_windows_observer(
    observer: dict[str, object], session: dict[str, object]
) -> None:
    """Match complete original Windows samples to their retained summary."""
    payload = base64.b64decode(text(observer.get("stdout_base64")), validate=True)
    state = record(observer.get("output_state"))
    code = observer.get("returncode")
    # The original stream snapshot records byte counts, not the live sample's
    # `available` flag. Require complete accounting against the decoded bytes.
    size = len(payload)
    counts = (
        observer.get("bytes"),
        state.get("observed_bytes"),
        state.get("retained_bytes"),
        state.get("snapshot_bytes"),
    )
    if (
        observer.get("schema") != 1
        or observer.get("truncated") is not False
        or not 0 < size <= 1024 * 1024
        or any(type(count) is not int or count != size for count in counts)
        or type(code) is not int
        or any(
            state.get(key) is not False
            for key in (
                "overflow",
                "read_failed",
                "cancelled",
                "truncated",
                "draining",
            )
        )
        or state.get("eof") is not True
    ):
        msg = "Xenia real Windows observer capture is incomplete"
        raise NativeError(msg)
    if observed_input(payload, code) != session.get("windows_observer"):
        msg = "Xenia Windows observer summary differs from retained real samples"
        raise NativeError(msg)
