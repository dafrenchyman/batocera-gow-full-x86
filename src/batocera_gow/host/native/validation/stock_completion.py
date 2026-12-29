"""Validate original stock completion and unchanged final input ownership."""

import os
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.runtime.selection import LEGACY_SELECTION
from batocera_gow.runtime.stock_contract import StockContract

NODE_IDENTITY_FIELDS = 3
CONTEXT_FIELDS = 2
MRBOOM_HOOK_SECONDS = 4.0
LEGACY_RESET_HELPER_SECONDS = 3
LEGACY_FINAL_DEVICE_FIELDS = 5
INPUT_DEVICE_MAJOR = 13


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
