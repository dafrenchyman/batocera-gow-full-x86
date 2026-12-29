"""Owned emulator xenia input operations."""

import base64
import os
import signal
import subprocess
import time
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import MAX_METADATA_BYTES
from batocera_gow.runtime.diagnostics.emulators.process_metadata import (
    opened_input_devices,
)
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.stock import validate_exit_context
from batocera_gow.runtime.diagnostics.emulators.xenia import observer as xenia
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.diagnostics.input.receiver.polling import wait_for
from batocera_gow.runtime.diagnostics.system.winebus.commands import checked_readiness
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.emulators.xenia import process as xenia_process
from batocera_gow.runtime.input.process_pins import live, process_stat
from batocera_gow.runtime.resources import publish_json

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class XeniaInput:
    """Borrow the probe lifetime for xenia input operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def xenia_consumption(self) -> bool:
        """Bind stock SDL policy and prefix-owned Winebus readers, not guest input."""
        pinned = self.probe.pinned_emulator()
        environment = xenia_process.process_environment(pinned.pid)
        require(
            environment.get("WINEPREFIX") == str(xenia_process.PREFIX)
            and environment.get("WINEARCH") == "win64"
            and environment.get("SDL_JOYSTICK_HIDAPI") == "0",
            "Actual selected Xenia Wine environment differs",
        )
        mappings = [
            row.split(",")
            for row in environment.get("SDL_GAMECONTROLLERCONFIG", "").splitlines()
            if row.startswith(self.probe.guid + ",")
        ]
        require(len(mappings) == 1, "Generated Xenia suite SDL mapping missing")
        bindings = dict(
            field.split(":", 1) for field in mappings[0][2:] if ":" in field
        )
        for key, value in (
            ("a", "b0"),
            ("b", "b1"),
            ("start", "b7"),
            ("back", "b6"),
            ("leftx", "a0"),
            ("lefty", "a1"),
            ("dpup", "h0.1"),
        ):
            require(
                bindings.get(key) == value, "Generated Xenia suite SDL binding differs"
            )
        with (xenia_process.PREFIX / "xenia-canary/xenia-canary.config.toml").open(
            "rb"
        ) as stream:
            payload = stream.read(MAX_METADATA_BYTES + 1)
        require(
            len(payload) <= MAX_METADATA_BYTES, "Xenia generated settings exceed bound"
        )
        generated = tomllib.loads(payload.decode("utf-8"))
        require(
            record(generated.get("HID")).get("hid") == "sdl",
            "Generated Xenia HID differs",
        )
        processes = xenia_process.prefix_processes()
        opened: set[tuple[int, int]] = set()
        readers = []
        expected = (os.major(self.probe.pad_device), os.minor(self.probe.pad_device))
        for pid in processes:
            try:
                devices = opened_input_devices(pid)
            except (FileNotFoundError, ProcessLookupError):
                continue
            opened.update(devices)
            if expected in devices:
                readers.append({"pid": pid, "start": process_stat(pid)[1]})
        if expected not in opened:
            return False
        validate_exit_context(
            observed=self.probe.input_route.stock_context(),
            expected=self.probe.stock.hotkey_context(self.probe.case.backend),
            backend=self.probe.case.backend,
            numeric=not self.probe.stock.legacy,
        )
        window = self.probe.active_desktop().cardinal(
            self.probe.active_desktop().root, "_NET_ACTIVE_WINDOW"
        )
        if window and self.probe.original_x11_window is None:
            self.probe.original_x11_window = window
        self.probe.result["display_protocol"] = "x11"
        self.probe.result["native_device_consumption"] = {
            "status": "passed",
            "input_source": "stock-Winebus-Windows-SDL",
            "pad_device": list(expected),
            "opened_devices": [list(item) for item in sorted(opened)],
            "prefix_pad_readers": readers,
            "stock_exit_context": "xenia",
            "environment": {
                "sdl_mapping_guid": self.probe.guid,
                "suite_mapping_consumed": True,
                "SDL_JOYSTICK_HIDAPI": "0",
                "WINEARCH": "win64",
                "WINEPREFIX": str(xenia_process.PREFIX),
            },
            "windows_samples": "not-yet-observed",
            "guest_response": "pending-visual-review",
        }
        record(self.probe.result["profile"])["stock_controller_config_consumed"] = True
        self.probe.input_route.record_native_final_route(require_discovery=True)
        if self.probe.stock.legacy:
            final_device = self.probe.input_route.pin_final(
                self.probe.input_route.input_status()
            )
            final = self.probe.final_identity
            require(final is not None, "Legacy Xenia final source is not pinned")
            if final is None:
                message = "Legacy Xenia final identity is missing"
                raise ProbeError(message)
            consumption = record(self.probe.result["native_device_consumption"])
            consumption["final_device"] = [
                os.major(final_device),
                os.minor(final_device),
            ]
            consumption["final_source"] = {
                "pid": final[0],
                "start": final[1],
                "pinned_live": True,
            }
        return True

    def xenia_wait(self, seconds: float) -> None:
        """Observe the same guest and lease during a finite sampling interval."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.probe.permission()
            require(
                live(self.probe.emulator_descriptor()),
                "Xenia died during guest observation",
            )
            time.sleep(min(0.05, max(0, end - time.monotonic())))

    def xenia_live_environment(self) -> dict[str, str]:
        """Observe warm readiness and inherited stock/NVIDIA policy before input."""
        environment = xenia.observer_environment(self.probe.pinned_emulator().pid)
        readiness = checked_readiness(
            prefix=xenia_process.PREFIX,
            wine=Path(self.probe.stock.wine),
            environment=environment,
            directory=self.probe.directory,
            label=f"{self.probe.xenia_phase}-warm",
        )
        require(readiness == "ready", "Actual warm Xenia prefix readiness refused")
        self.probe.result["warm_readiness"] = {
            "status": readiness,
            "guest_live": live(self.probe.emulator_descriptor()),
        }
        libraries = xenia.gpu_libraries(self.probe.pinned_emulator().pid)
        require(
            environment.get("LD_LIBRARY_PATH")
            == "/usr/lib:/lib32:/usr/wine/wine-proton/lib/wine"
            and any(
                token.endswith("/injected-cuda/$LIB/libcuda.so.1")
                for token in environment.get("LD_PRELOAD", "").split(":")
            ),
            "Xenia stock Wine lookup or injected CUDA preload differs",
        )
        self.probe.result["gpu_libraries"] = {
            **libraries,
            "pid": self.probe.pinned_emulator().pid,
            "start": self.probe.pinned_emulator().start,
            "stock_library_path_replaced": True,
            "cuda_preload": True,
        }
        return environment

    def xenia_input_sequence(self) -> None:
        """Apply the defined held A/left-X and Start sequence with neutral releases."""
        self.xenia_wait(0.25)
        self.probe.active_pad().write(
            self.probe.evdev.ecodes.EV_KEY, self.probe.definition["buttons"][0], 1
        )
        self.probe.active_pad().write(
            self.probe.evdev.ecodes.EV_ABS, self.probe.definition["axes"][0], -24000
        )
        self.probe.active_pad().syn()
        try:
            self.xenia_wait(0.75)
        finally:
            self.probe.chords.release_input()
        self.xenia_wait(0.5)
        self.probe.active_pad().write(
            self.probe.evdev.ecodes.EV_KEY, self.probe.definition["start_code"], 1
        )
        self.probe.active_pad().syn()
        try:
            self.xenia_wait(0.25)
        finally:
            self.probe.chords.release_input()
        self.xenia_wait(2)

    def finish_windows_observer(
        self,
        *,
        observer: subprocess.Popen[bytes],
        output: PrivateOutput,
        errors: PrivateOutput,
        complete_payload: bytes | None,
    ) -> None:
        """Stop the Windows observer, retain original output, then close readers."""
        try:
            if observer.poll() is None:
                os.killpg(observer.pid, signal.SIGTERM)
                try:
                    observer.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(observer.pid, signal.SIGKILL)
                    observer.wait(timeout=2)
        finally:
            try:
                sampled, state = output.snapshot_original()
                retained = complete_payload if complete_payload is not None else sampled
                error_bytes, error_state = errors.snapshot_original()
                publish_json(
                    self.probe.directory
                    / ("xenia-" + self.probe.xenia_phase + "-windows-observer.json"),
                    {
                        "schema": 1,
                        "returncode": observer.returncode,
                        "output_state": state,
                        "bytes": len(retained),
                        "truncated": (
                            complete_payload is None and state["truncated"] is True
                        )
                        or len(retained) > xenia.MAX_BYTES,
                        "stdout_base64": base64.b64encode(
                            retained[: xenia.MAX_BYTES]
                        ).decode("ascii"),
                        "stderr_state": error_state,
                        "stderr_bytes": len(error_bytes),
                        "stderr_base64": base64.b64encode(error_bytes).decode("ascii"),
                        "stdout_eof": state["eof"] is True,
                        "stderr_eof": error_state["eof"] is True,
                        "exit_observed": observer.returncode is not None,
                    },
                )
            finally:
                try:
                    output.close()
                finally:
                    errors.close()

    def xenia_guest_input(self) -> None:
        """Sample real Windows input and retain independent before/action captures.

        Captures need a separate title/response review. Pixel differences never
        become input or guest-success evidence by themselves.
        """
        self.xenia_wait(15)
        self.probe.capture.checkpoint(
            "xenia-" + self.probe.xenia_phase + "-before-input"
        )
        environment = self.xenia_live_environment()
        output, stdout_writer = PrivateOutput.open_pipe()
        try:
            errors, stderr_writer = PrivateOutput.open_pipe()
        except BaseException:
            os.close(stdout_writer)
            output.close()
            raise
        try:
            observer = subprocess.Popen(  # noqa: S603 - exact installed diagnostic asset under stock Wine.
                [self.probe.stock.wine, str(xenia.OBSERVER), "--duration-ms", "10000"],
                env=environment,
                stdout=stdout_writer,
                stderr=stderr_writer,
                start_new_session=True,
            )
        except BaseException:
            output.close()
            errors.close()
            raise
        finally:
            os.close(stdout_writer)
            os.close(stderr_writer)
        complete_payload: bytes | None = None
        try:

            def discovered() -> bool:
                self.probe.permission()
                payload, _state = output.snapshot_available()
                records = xenia.observer_records(payload or b"", complete=False)
                return any(row.get("event") == "state" for row in records)

            wait_for("real Windows controller discovery", discovered, 5)
            self.xenia_input_sequence()
            self.probe.capture.checkpoint(
                "xenia-" + self.probe.xenia_phase + "-after-input"
            )
            observer.wait(timeout=10)
            output_deadline = time.monotonic() + 1
            complete_payload = output.read_complete(timeout=1)
            remaining = output_deadline - time.monotonic()
            complete_errors = (
                errors.read_complete(timeout=remaining) if remaining > 0 else None
            )
            require(
                complete_payload is not None and complete_errors is not None,
                "Windows observer output incomplete",
            )
            self.probe.result["windows_observer"] = xenia.observed_input(
                complete_payload or b"", observer.returncode
            )
            record(self.probe.result["native_device_consumption"])[
                "windows_samples"
            ] = "raw-and-mapped-press-axis-release"
            self.probe.result["guest_response"] = {
                "status": "pending-visual-review",
                "actions": [
                    "A-plus-left-X",
                    "neutral-release",
                    "Start",
                    "neutral-release",
                ],
                "before": "xenia-" + self.probe.xenia_phase + "-before-input.png",
                "after": "xenia-" + self.probe.xenia_phase + "-after-input.png",
                "physical_client": "not-tested",
            }
        finally:
            try:
                self.probe.chords.release_input()
            finally:
                self.finish_windows_observer(
                    observer=observer,
                    output=output,
                    errors=errors,
                    complete_payload=complete_payload,
                )
