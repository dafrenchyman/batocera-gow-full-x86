"""Owned emulator input route operations."""

import os
import stat
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import LINUX_INPUT_MAJOR
from batocera_gow.runtime.diagnostics.emulators.gamepad.api import stock_udev
from batocera_gow.runtime.diagnostics.emulators.gamepad.assets import (
    profile_button,
    suite_profile,
)
from batocera_gow.runtime.diagnostics.emulators.process_metadata import (
    opened_input_devices,
)
from batocera_gow.runtime.diagnostics.emulators.records import (
    integer,
    record,
    records,
    text,
)
from batocera_gow.runtime.diagnostics.emulators.stock import (
    hotkeys,
    stock_libretro_generator,
    stock_sources,
    validate_exit_context,
)
from batocera_gow.runtime.diagnostics.frontend.identity import native_status
from batocera_gow.runtime.diagnostics.input.inspection.legacy import transport_ready
from batocera_gow.runtime.diagnostics.input.receiver.context import (
    CONTEXT as LEGACY_CONTEXT,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.input.process_pins import live, process_stat
from batocera_gow.runtime.input.shortcut.client import request as native_request
from batocera_gow.runtime.input.sources import node_identity

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class InputRoute:
    """Borrow the probe lifetime for input route operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def input_status(self) -> dict[str, object] | None:
        """Read the selected final route without treating native input as XTEST."""
        path = Path("/run/gow-full-x86-input-transport.json")
        if self.probe.stock.legacy:
            return transport_ready(path)
        status = native_status(path)
        if status is not None:
            return {**status, "final": records(status["sources"])[0]}
        return None

    def stock_context(self) -> dict[str, object]:
        """Read actual service context, never grant the app access to root state."""
        if self.probe.stock.legacy:
            return hotkeys(LEGACY_CONTEXT)
        self.probe.native_state = native_request({"command": "stock-state"})
        self.probe.result["stock_context_observation"] = {
            "live": self.probe.native_state.get("context"),
            "persisted": self.probe.native_state.get("persisted_context"),
            "default_context_reset": self.probe.native_state.get(
                "default_context_reset"
            ),
            "hook_observed": bool(self.probe.native_state.get("hook")),
            "emulator_pinned": self.probe.native_state.get("emulator") is not None,
            "launcher_pinned": self.probe.native_state.get("launcher") is not None,
        }
        return record(self.probe.native_state["context"])

    def shortcut_sources(self) -> list[dict[str, object]]:
        """Observe the selected ordinary stock generation, not API injection."""
        if self.probe.stock.legacy:
            return stock_sources(self.probe.integrity)
        state = self.probe.native_state
        if state is None:
            state = native_request({"command": "stock-state"})
            self.probe.native_state = state
        shortcut = record(state["shortcut"])
        source = shortcut.get("source")
        return [record(source)] if source is not None else []

    def pin_final(self, ready: dict[str, object] | None) -> int:
        """Keep the approved stock final source alive and identical across the case."""
        if ready is None or ready["app_uid"] != os.getuid():
            message = "Owned native transport is not ready"
            raise ProbeError(message)
        final = record(ready["final"])
        pid = integer(final["source_pid"])
        if self.probe.stock.legacy:
            approved = ready["approved_process_ids"]
            if not isinstance(approved, list):
                message = "Approved native process list malformed"
                raise ProbeError(message)
            require(
                pid in approved,
                "Final source is not an approved app descendant",
            )
        node = Path(text(final["node"])).stat()
        require(
            stat.S_ISCHR(node.st_mode) and os.major(node.st_rdev) == LINUX_INPUT_MAJOR,
            "Final event node identity invalid",
        )
        try:
            identity = (
                pid,
                process_stat(pid)[1],
                text(final["sysname"]),
                text(final["node"]),
                node.st_rdev,
            )
            if self.probe.final_fd is None:
                self.probe.final_fd = os.pidfd_open(pid)
                self.probe.final_identity = identity
            require(
                live(self.probe.final_fd)
                and identity == self.probe.final_identity
                and process_stat(pid)[1] == identity[1],
                "Pinned final source changed or died",
            )
        except OSError as error:
            self.probe.processes.record_process_failure(
                "final-source",
                pid,
                self.probe.final_identity[1]
                if self.probe.final_identity is not None
                else None,
                self.probe.final_fd,
                error,
            )
            raise
        return node.st_rdev

    def legacy_final_reader(self) -> int:
        """Retain an evdev reader separately from the final creator's pidfd."""
        require(
            self.probe.stock.legacy, "Legacy final reader requested for a native image"
        )
        self.pin_final(self.input_status())
        identity = self.probe.final_identity
        require(identity is not None, "Legacy final process is not pinned")
        if identity is None:
            message = "Legacy final process identity is missing"
            raise ProbeError(message)
        path = Path(identity[3])
        before = path.lstat()
        require(
            stat.S_ISCHR(before.st_mode) and before.st_rdev == identity[4],
            "Legacy final event node changed",
        )
        if self.probe.final_event_fd is None:
            descriptor = os.open(
                path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
            )
            try:
                require(
                    node_identity(os.fstat(descriptor)) == node_identity(before),
                    "Legacy final event node changed during open",
                )
            except BaseException:
                os.close(descriptor)
                raise
            self.probe.final_event_fd = descriptor
            self.probe.final_event_identity = node_identity(before)
        require(
            node_identity(before) == self.probe.final_event_identity
            and node_identity(os.fstat(self.probe.final_event_fd))
            == self.probe.final_event_identity,
            "Legacy retained final event identity changed",
        )
        return self.probe.final_event_fd

    def retroarch_mapping(self) -> tuple[dict[str, str], dict[str, str]]:
        """Validate actual stock-generated suite bindings and native input drivers."""
        config = {}
        for line in (
            Path("/userdata/system/configs/retroarch/retroarchcustom.cfg")
            .read_text(encoding="utf-8")
            .splitlines()
        ):
            key, separator, value = line.partition("=")
            if separator:
                config[key.strip()] = value.strip().strip('"')
        require(
            config.get("input_driver") == "udev"
            and config.get("input_joypad_driver") == "udev",
            "Actual RetroArch input backend is not native udev",
        )
        profile = suite_profile()
        expected_mapping = {}
        for name in ("b", "a", "start", "select"):
            expected_mapping[f"input_player1_{name}_btn"] = profile_button(
                profile, name
            )
        for key, value in expected_mapping.items():
            require(
                config.get(key) == value,
                "Stock configgen did not consume suite button mapping",
            )
        require(
            config.get("input_player1_up_btn") == "h0up",
            "Stock configgen did not consume suite hat mapping",
        )
        require(
            config.get("input_player1_l_x_minus_axis") == "-0",
            "Stock configgen did not consume suite axis mapping",
        )
        require(
            config.get("input_player1_joypad_index") == str(self.probe.pad_index),
            "Stock configgen selected wrong native pad",
        )
        return config, expected_mapping

    def native_consumption(self) -> bool:
        """Require generated mapping, stock context, udev and opened device nodes."""
        ready = self.input_status()
        final_device = self.pin_final(ready)
        if self.probe.case.backend == "duckstation":
            return self.probe.duckstation.duckstation_consumption()
        if self.probe.case.backend == "xemu":
            return self.probe.xemu.xemu_consumption()
        if self.probe.case.backend == "xenia-canary":
            return self.probe.xenia_input.xenia_consumption()
        pyudev = stock_udev()
        device = pyudev.Devices.from_device_number(
            pyudev.Context(), "char", final_device
        )
        classification = {
            key: value
            for key, value in device.properties.items()
            if key.startswith("ID_INPUT")
        }
        require(
            classification.get("ID_INPUT_KEYBOARD") == "1",
            "Final device is not classified as keyboard",
        )
        opened = [
            list(device)
            for device in opened_input_devices(self.probe.pinned_emulator().pid)
        ]
        expected_final = [os.major(final_device), os.minor(final_device)]
        expected_pad = [
            os.major(self.probe.pad_device),
            os.minor(self.probe.pad_device),
        ]
        if expected_pad not in opened or (
            self.probe.stock.legacy and expected_final not in opened
        ):
            return False
        config, expected_mapping = self.retroarch_mapping()
        context = self.stock_context()
        expected = (
            stock_libretro_generator().LibretroGenerator().getHotkeysContext()
            if self.probe.stock.legacy
            else self.probe.stock.hotkey_context("libretro")
        )
        validate_exit_context(
            context,
            expected,
            self.probe.case.backend,
            numeric=not self.probe.stock.legacy,
        )
        require(
            any(source["name"] == "evmapy" for source in self.shortcut_sources()),
            "Stock launcher evmapy was not forwarded",
        )
        record(self.probe.result["profile"])["stock_controller_config_consumed"] = True
        final_identity = self.probe.final_identity
        if final_identity is None:
            message = "Pinned final source identity missing"
            raise ProbeError(message)
        self.probe.result["native_device_consumption"] = {
            "status": "passed",
            "input_driver": config["input_driver"],
            "input_joypad_driver": config["input_joypad_driver"],
            "final_udev": classification,
            "final_device": expected_final,
            "pad_device": expected_pad,
            "opened_devices": opened,
            "final_source": {
                "pid": final_identity[0],
                "start": final_identity[1],
                "pinned_live": True,
            },
            "generated_mapping": expected_mapping,
            "stock_exit_context": context["name"],
        }
        if not self.probe.stock.legacy:
            self.record_native_final_route(
                require_discovery=self.probe.case.system == "mrboom"
            )
        return True

    def record_native_final_route(self, *, require_discovery: bool) -> None:
        """Observe the same final and production discovery, never register a target."""
        if self.probe.stock.legacy:
            return
        state = self.probe.native_state
        final = self.probe.final_identity
        if state is None or final is None:
            message = "Independent native final keyboard observation missing"
            raise ProbeError(message)
        consumption = record(self.probe.result["native_device_consumption"])
        devt = integer(record(state["device"])["devt"])
        consumption.update(
            display_protocol=self.probe.result.get("display_protocol"),
            final_device=[os.major(devt), os.minor(devt)],
            final_source={"pid": final[0], "start": final[1], "pinned_live": True},
            final_route={
                "route": "stock-final-keyboard-to-LabWC-libinput",
                "device": state["device"],
                "admission": state["admission"],
            },
        )
        if require_discovery:
            self.probe.observation.observe_production_emulator()
