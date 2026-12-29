"""Owned emulator cleanup operations."""

import os
import select
import signal
import subprocess
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import PROFILE
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.input.process_pins import live

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Cleanup:
    """Borrow the probe lifetime for cleanup operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def stop_owned_processes(self, failures: list[str]) -> None:
        """Stop only the pinned emulator and this probe's launcher during teardown."""
        # Only teardown sends signals. Its use is explicit and cannot satisfy exit.
        if self.probe.emulator_fd is not None and live(
            self.probe.emulator_descriptor()
        ):
            self.probe.forced = True
            try:
                signal.pidfd_send_signal(
                    self.probe.emulator_descriptor(), signal.SIGTERM
                )
                if not select.select([self.probe.emulator_fd], [], [], 3)[0]:
                    signal.pidfd_send_signal(
                        self.probe.emulator_descriptor(), signal.SIGKILL
                    )
                if not select.select([self.probe.emulator_fd], [], [], 2)[0]:
                    failures.append("Pinned emulator teardown timed out")
            except OSError:
                failures.append("Pinned emulator teardown failed")
        self.stop_launcher(failures)

    def stop_launcher(self, failures: list[str]) -> None:
        """Stop the stock child or ask the test-only reaper to clean its scope."""
        child = self.probe.launcher
        if isinstance(child, SourceLogLauncher):
            try:
                if not child.stop():
                    failures.append("Owned stock launch supervisor settlement failed")
            except OSError:
                failures.append("Owned stock launch supervisor teardown failed")
            return
        if child is not None and child.poll() is None:
            try:
                child.terminate()
                try:
                    child.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                failures.append("Owned launcher teardown failed")

    def close_launcher_output(self, failures: list[str]) -> None:
        """Retain final launcher settlement before closing its private reader."""
        if self.probe.launcher_output is not None:
            try:
                self.probe.publication.retain_launcher_output(settled=True)
            except (OSError, RuntimeError, ValueError, TypeError):
                failures.append("Private stock launcher settlement retention failed")
            try:
                self.probe.launcher_output.close()
            except (OSError, RuntimeError):
                failures.append("Private stock launcher observation close failed")

    def close_process_observers(self, failures: list[str]) -> None:
        """Close private launcher bytes and owned process or log descriptors."""
        self.close_launcher_output(failures)
        for name, fd in (
            ("emulator_fd", self.probe.emulator_fd),
            ("final_fd", self.probe.final_fd),
            ("final_event_fd", self.probe.final_event_fd),
            ("duckstation_log_fd", self.probe.duckstation_log_fd),
        ):
            if fd is not None:
                try:
                    os.close(fd)
                    setattr(self.probe, name, None)
                except OSError:
                    failures.append("Owned process descriptor close failed")
        if isinstance(self.probe.launcher, SourceLogLauncher):
            evidence = self.probe.duckstation_logs.duckstation_source_exit_evidence(
                self.probe.launcher
            )
            if evidence:
                self.probe.result["source_log_exit_evidence"] = evidence
            try:
                self.probe.launcher.close()
            except OSError:
                failures.append("Stock launch supervisor observation close failed")
        if (
            self.probe.case.backend == "xenia-canary"
            and self.probe.xenia_sessions
            and not failures
        ):
            self.probe.xenia_sessions[-1]["process_observers_closed"] = True

    def close_native_input(self, failures: list[str]) -> None:
        """Retire the SDL reader before destroying its owned uinput controller."""
        try:
            if self.probe.joystick is not None:
                self.probe.active_sdl().SDL_JoystickClose(self.probe.joystick)
            if self.probe.sdl is not None:
                self.probe.active_sdl().SDL_QuitSubSystem(
                    self.probe.active_sdl().SDL_INIT_JOYSTICK
                )
        except (OSError, RuntimeError):
            failures.append("Owned SDL discovery close failed")
        try:
            if self.probe.pad is not None:
                self.probe.active_pad().close()
        except (OSError, RuntimeError):
            failures.append("Owned native gamepad close failed")

    def record_final_integrity(self, failures: list[str]) -> None:
        """Record unchanged suite profile and stock binaries after owned teardown."""
        try:
            if (
                self.probe.profile_seeded
                and PROFILE.read_text(encoding="utf-8") != self.probe.profile_mapping
            ):
                failures.append("Suite ES profile changed during case")
        except OSError:
            failures.append("Suite ES profile identity unavailable")
        try:
            self.probe.integrity.record_final_stock()
            self.probe.result["stock_integrity"] = self.probe.integrity.result.get(
                "stock_integrity", {}
            )
        except (OSError, RuntimeError):
            failures.append("Stock input integrity changed or unavailable")
