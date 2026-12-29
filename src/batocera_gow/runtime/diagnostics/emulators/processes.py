"""Owned emulator processes operations."""

import contextlib
import filecmp
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    LAUNCH_ROMS,
    MAX_LEADER_STAT_BYTES,
    MAX_PROCFS_BYTES,
    MAX_XENIA_CANDIDATE_OBSERVATIONS,
)
from batocera_gow.runtime.diagnostics.emulators.metadata.identity import (
    backend_versions,
    duckstation_identity,
)
from batocera_gow.runtime.diagnostics.emulators.records import record, records
from batocera_gow.runtime.diagnostics.emulators.renderer.actor import actor_receipt
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.emulators.xenia import observer as xenia
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.xenia import install as xenia_install
from batocera_gow.runtime.emulators.xenia import process as xenia_process
from batocera_gow.runtime.input.process_pins import OwnedProcess, live, process_stat
from batocera_gow.runtime.input.processes import ArgumentsPendingError, command_line
from batocera_gow.runtime.resources import publish_json

if TYPE_CHECKING:
    from collections.abc import Callable

    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Processes:
    """Borrow the probe lifetime for processes operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def record_backend_identity(self) -> None:
        """Publish stock binary and core identities only after process pinning."""
        previous_boundary = self.probe.boundary
        self.probe.boundary = "backend-metadata"
        if self.probe.case.backend == "libretro":
            self.probe.result["backend_identity"] = {
                "executable": self.probe.case.executable,
                "core_path": str(self.probe.core_path),
                "core": self.probe.case.core,
                "core_info": str(self.probe.info_path),
                **backend_versions(self.probe.case, directory=self.probe.directory),
            }
        elif self.probe.case.backend == "duckstation":
            self.probe.result["backend_identity"] = duckstation_identity(
                self.probe.stock.selection,
                directory=self.probe.directory,
            )
        elif self.probe.case.backend == "xenia-canary":
            require(
                filecmp.cmp(
                    self.probe.case.executable, xenia_process.CANARY, shallow=False
                ),
                "Copied Xenia PE differs from stock",
            )
            self.probe.result["backend_identity"] = {
                "variant": "xenia-canary",
                "executable": self.probe.case.executable,
                "wine": self.probe.stock.wine,
                "wine_loader": self.probe.stock.wine_preloader,
                "wine_server_parented": process_stat(self.probe.pinned_emulator().pid)[
                    0
                ]
                == 1,
                "copied_pe_matches_stock": True,
                "stock_source": self.probe.stock.emulator_sources(
                    self.probe.case.backend
                ),
            }
            if self.probe.stock.legacy:
                pinned = self.probe.pinned_emulator()
                backend = record(self.probe.result["backend_identity"])
                backend["process"] = {
                    "pid": pinned.pid,
                    "start": pinned.start,
                    "parent": process_stat(pinned.pid)[0],
                    "uid": os.getuid(),
                    "prefix": xenia_process.process_environment(pinned.pid).get(
                        "WINEPREFIX"
                    ),
                    "argv": command_line(pinned.pid),
                }
        self.probe.boundary = previous_boundary

    def pin_emulator_descriptor(
        self, path: Path, pid: int, parent: int, start: int
    ) -> None:
        """Transfer one verified emulator pidfd, closing it on admission failure."""
        fd = os.pidfd_open(pid)
        try:
            require(
                live(fd) and process_stat(pid) == (parent, start),
                "Emulator identity raced pinning",
            )
            self.probe.launcher_runtime.validate_emulator_command(path)
            require(
                xenia_process.selected_process(
                    pid,
                    str(LAUNCH_ROMS / self.probe.selection.entry),
                    selection=self.probe.stock.selection,
                )
                if self.probe.case.backend == "xenia-canary"
                else (path / "exe").resolve()
                == Path(self.probe.case.executable).resolve(),
                "Actual emulator executable, prefix or selected PE differs",
            )
            if self.probe.case.backend == "xenia-canary":
                require(
                    self.probe.emulator_pinned_at is None,
                    "Original Xenia emulator was already pinned",
                )
                # Identity collection and first-use work consume rendering time.
                self.probe.emulator_pinned_at = time.monotonic()
            self.probe.emulator_fd = fd
            self.probe.emulator_identity = ProcessIdentity(pid, start)
            if self.probe.case.backend == "duckstation":
                self.retain_duckstation_actor(pid=pid, parent=parent, descriptor=fd)
            self.record_backend_identity()
        except BaseException:
            if self.probe.case.backend == "xenia-canary":
                self.record_xenia_candidate(path, "descriptor-failure")
            if self.probe.emulator_fd != fd:
                os.close(fd)
            raise

    def retain_duckstation_actor(
        self, *, pid: int, parent: int, descriptor: int
    ) -> None:
        """Bind the provider receipt to the same live stock launcher pidfd."""
        launcher = self.probe.active_launcher()
        if (
            not isinstance(launcher, SourceLogLauncher)
            or launcher.identity is None
            or launcher.pidfd is None
            or not live(launcher.pidfd)
            or process_stat(launcher.pid)
            != (launcher.owner.pid, launcher.identity.start)
            or parent != launcher.pid
        ):
            message = "DuckStation emulator lacks original stock launcher ancestry"
            raise ProbeError(message)
        provider_actor = actor_receipt(
            pid=pid,
            launcher=launcher.pid,
            media=str(LAUNCH_ROMS / self.probe.selection.entry),
            media_identity=self.probe.selection.identity,
            renderer=self.probe.case.renderer,
            legacy=self.probe.stock.legacy,
        )
        require(
            live(launcher.pidfd) and live(descriptor),
            "DuckStation actor changed during provider attribution",
        )
        publish_json(
            self.probe.directory / "duckstation-provider-actor.json", provider_actor
        )

    def record_xenia_candidate(self, path: Path, stage: str) -> None:
        """Retain bounded predicate resamples, never alternate admission authority."""
        observation: dict[str, object] = {
            "pid": int(path.name),
            "stage": stage,
            "observed": time.monotonic(),
        }
        checks: dict[str, Callable[[], bool]] = {
            "selected_command": lambda: xenia_install.selected_canary_command(
                command_line(int(path.name)),
                str(LAUNCH_ROMS / self.probe.selection.entry),
                selection=self.probe.stock.selection,
            ),
            "application_uid": lambda: path.stat().st_uid == os.getuid(),
            "wine64_preloader": lambda: (path / "exe").samefile(
                self.probe.stock.wine_preloader
            ),
            "owned_prefix": lambda: (
                xenia_process.process_environment(int(path.name)).get("WINEPREFIX")
                == str(xenia_process.PREFIX)
            ),
        }
        for name, read in checks.items():
            try:
                observation[name] = read()
            except (OSError, ValueError) as error:
                observation[name] = {
                    "error": type(error).__name__,
                    "errno": error.errno if isinstance(error, OSError) else None,
                }
        rows = records(self.probe.result.get("xenia_candidate_observations", []))
        self.probe.result["xenia_candidate_observations"] = [
            *rows[-(MAX_XENIA_CANDIDATE_OBSERVATIONS - 1) :],
            observation,
        ]

    def selected_process_candidate(self, path: Path) -> bool:
        """Match the selected guest or stock ELF before pinning its launcher route."""
        if self.probe.case.backend == "xenia-canary":
            # Unrelated processes need no executable/environment inspection.
            with (path / "cmdline").open("rb") as stream:
                payload = stream.read(MAX_PROCFS_BYTES + 1)
            require(len(payload) <= MAX_PROCFS_BYTES, "Process command exceeds bound")
            command = [os.fsdecode(item) for item in payload.split(b"\0") if item]
            rom = str(LAUNCH_ROMS / self.probe.selection.entry)
            if not xenia_install.selected_canary_command(
                command, rom, selection=self.probe.stock.selection
            ):
                return False
            # Stock env/nice and bin/wine can expose the selected PE/ROM argv
            # before Wine creates its final actor. They are launch stages, not
            # emulator candidates; descriptor admission repeats this full check.
            try:
                selected = xenia_process.selected_process(
                    int(path.name), rom, selection=self.probe.stock.selection
                )
            except (OSError, ValueError):
                self.record_xenia_candidate(path, "candidate-error")
                raise
            if not selected:
                self.record_xenia_candidate(path, "candidate-rejected")
            return selected
        if (path / "comm").read_text(encoding="utf-8").strip() != Path(
            self.probe.case.executable
        ).name:
            return False
        if self.probe.case.backend == "duckstation":
            return self.duckstation_candidate(path)
        return True

    def duckstation_candidate(self, path: Path) -> bool:
        """Match argv and executable on one live discovery candidate."""
        candidate = OwnedProcess(int(path.name))
        try:
            try:
                command = command_line(candidate.pid)
            except ValueError as error:
                if candidate.valid():
                    raise
                raise ProcessLookupError(candidate.pid) from error
            # Stock's simultaneous -version child is metadata, not the game.
            return (
                command[-4:]
                == [
                    "-batch",
                    "-nogui",
                    "--",
                    str(LAUNCH_ROMS / self.probe.selection.entry),
                ]
                and (path / "exe").resolve() == Path(self.probe.case.executable)
                and candidate.valid()
            )
        finally:
            candidate.close()

    def pin_emulator(self) -> None:
        """Pin the stock ELF child with expected command and start ticks."""
        if self.probe.emulator_fd is not None or (
            isinstance(self.probe.launcher, SourceLogLauncher)
            and self.probe.launcher_start is None
        ):
            return
        if self.probe.case.backend == "xenia-canary":
            self.probe.result["xenia_processes"] = xenia.process_observations(
                str(LAUNCH_ROMS / self.probe.selection.entry),
                selection=self.probe.stock.selection,
            )
        for path in Path("/proc").iterdir():
            if not path.name.isdecimal():
                continue
            try:
                pid = int(path.name)
                if not self.selected_process_candidate(path):
                    continue
                parent, start = process_stat(pid)
                if parent != self.probe.active_launcher().pid and not (
                    self.probe.case.backend == "xenia-canary"
                    and not self.probe.stock.legacy
                    and parent == 1
                    and self.probe.launcher_start is not None
                    and start >= self.probe.launcher_start
                ):
                    continue
                self.pin_emulator_descriptor(path, pid, parent, start)
            except ArgumentsPendingError:
                # Do not select another actor from this incomplete discovery pass.
                return
            except (FileNotFoundError, ProcessLookupError):
                continue
            else:
                return

    def record_process_failure(
        self,
        role: str,
        pid: int,
        expected_start: int | None,
        descriptor: int | None,
        error: OSError | ProbeError,
    ) -> None:
        """Attribute a failed process read without retaining exception or comm text.

        These best-effort numeric/state samples diagnose a failed observation.
        They neither replace the original error nor authorize an exit result.

        Args:
            role: Fixed emulator or final-source attribution.
            pid: Numeric process whose operation raised.
            expected_start: Previously pinned procfs start ticks, when available.
            descriptor: Borrowed pidfd for that original process, when pinned.
            error: Original failure, retaining numeric errno only for OS errors.
        """
        pidfd_live = None
        if descriptor is not None:
            with contextlib.suppress(OSError, ValueError):
                pidfd_live = live(descriptor)
        state = "unavailable"
        current_start = None
        try:
            with Path(f"/proc/{pid}/stat").open(encoding="utf-8") as stream:
                value = stream.read(4097)
            if len(value) <= MAX_LEADER_STAT_BYTES:
                fields = value[value.rindex(")") + 2 :].split()
                if len(fields[0]) == 1 and fields[0] in "RSDZTtXxKWPI":
                    state = fields[0]
                else:
                    state = "unknown"
                current_start = int(fields[19])
        except (OSError, ValueError, IndexError):
            pass
        self.probe.process_observation_failure = {
            "role": role,
            "pid": pid,
            "expected_start": expected_start,
            "pidfd_live": pidfd_live,
            "proc_state": state,
            "current_start": current_start,
            "errno": error.errno if isinstance(error, OSError) else None,
        }
