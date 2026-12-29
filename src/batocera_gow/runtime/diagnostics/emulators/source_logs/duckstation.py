"""Owned emulator duckstation logs operations."""

import base64
import contextlib
import os
import select
import stat
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    DUCKSTATION_SETTINGS,
    MAX_METADATA_BYTES,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import ExitBudgets
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.duckstation.backend import active_backend
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.source_logs import (
    settled_source_log,
    source_log_exit_admitted,
    validate_duckstation_logs,
)
from batocera_gow.runtime.input.process_pins import live, process_stat
from batocera_gow.runtime.resources import publish_json

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class DuckstationLogs:
    """Borrow the probe lifetime for duckstation logs operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def duckstation_log_writer(self, pid: int, info: os.stat_result) -> bool:
        """Distinguish an actual writable log descriptor from this observer."""
        opened = False
        for item in Path(f"/proc/{pid}/fd").iterdir():
            try:
                other = item.stat()
                if (other.st_dev, other.st_ino) != (info.st_dev, info.st_ino):
                    continue
                fields = (
                    Path(f"/proc/{pid}/fdinfo/{item.name}")
                    .read_text(encoding="ascii")
                    .splitlines()
                )
                flags = next(
                    (row.split()[1] for row in fields if row.startswith("flags:")),
                    None,
                )
                require(flags is not None, "DuckStation log writer flags unavailable")
                if flags is not None and int(flags, 8) & os.O_ACCMODE != os.O_RDONLY:
                    opened = True
            except FileNotFoundError:
                continue
        return opened

    def duckstation_renderer(self) -> bool:
        """Bind the private log inode while alive.

        Buffered renderer records are deliberately not required at this barrier.
        """
        self.probe.duckstation.validate_duckstation_fixture()
        pinned = self.probe.emulator_identity
        if pinned is None:
            message = "Pinned DuckStation process missing"
            raise ProbeError(message)
        require(
            live(self.probe.emulator_descriptor())
            and process_stat(pinned.pid)[1] == pinned.start,
            "Original DuckStation writer identity unavailable",
        )
        if self.probe.duckstation_log_fd is not None:
            return True
        path = DUCKSTATION_SETTINGS.parent / "duckstation.log"
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return False
        try:
            info = os.fstat(descriptor)
            if not (
                stat.S_ISREG(info.st_mode)
                and info.st_nlink == 1
                and info.st_dev == DUCKSTATION_SETTINGS.parent.stat().st_dev
                and info.st_uid == os.getuid()
            ):
                message = "Unsafe DuckStation backend log"
                raise ProbeError(message)
            opened = self.duckstation_log_writer(pinned.pid, info)
            require(
                live(self.probe.emulator_descriptor())
                and process_stat(pinned.pid)[1] == pinned.start,
                "DuckStation writer changed during descriptor acquisition",
            )
            if not opened:
                return False
            self.probe.duckstation_log_fd = descriptor
            descriptor = -1
        finally:
            if descriptor != -1:
                os.close(descriptor)
        return True

    def natural_duckstation_settlement(
        self,
        *,
        launcher: SourceLogLauncher,
        first: dict[str, object],
        deadline: float | None,
        poll: float,
    ) -> dict[str, object] | None:
        """Join only the original reaper, with no signals or new exit budget."""
        if deadline is None or time.monotonic() >= deadline:
            return None
        proof = first
        while True:
            if self.admit_duckstation_exit_sample(launcher, proof):
                self.probe.permission()
                return proof if time.monotonic() < deadline else None
            if not self.await_duckstation_exit_sample(proof):
                break
            self.probe.permission()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            # After EOF only the original Popen can report the reaper's exit.
            # Reopening its numeric PID can race with the original child dying.
            watch = [] if proof.get("report_eof") is True else [launcher.channel]
            select.select(watch, [], [], min(poll, remaining))
            if time.monotonic() >= deadline:
                break
            proof = launcher.observation()
        return None

    def admit_duckstation_exit_sample(
        self, launcher: SourceLogLauncher, proof: dict[str, object]
    ) -> bool:
        """Admit only the original launcher's already sampled settlement."""
        evidence = (
            self.duckstation_source_exit_evidence(launcher)
            if self.probe.stock.legacy and proof.get("status") == "abnormal-descendant"
            else None
        )
        return source_log_exit_admitted(
            proof, mapper_exit=evidence, emulator_pid=self.probe.pinned_emulator().pid
        )

    def await_duckstation_exit_sample(self, proof: dict[str, object]) -> bool:
        """Wait only while the original supervisor can still complete its report."""
        status = proof.get("status")
        return status in ("unsettled", "terminal-pending") or (
            self.probe.stock.legacy
            and status == "abnormal-descendant"
            and (
                proof.get("report_eof") is not True
                or record(proof["supervisor"]).get("code") is None
            )
        )

    def publish_duckstation_source_log(self, descriptor: int, payload: bytes) -> None:
        """Retain the pinned bytes and timeline in the existing private receipt."""
        pinned = self.probe.pinned_emulator()
        publication = {
            "schema": 1,
            "pid": pinned.pid,
            "start": pinned.start,
            "stdout_base64": base64.b64encode(payload[:65536]).decode("ascii"),
            "sample_bytes": min(len(payload), 65536),
            "sample_truncated": os.fstat(descriptor).st_size > MAX_METADATA_BYTES,
            "settlement": self.probe.result["source_log_settlement"],
        }
        if isinstance(self.probe.launcher, SourceLogLauncher):
            evidence = self.duckstation_source_exit_evidence(self.probe.launcher)
            if evidence:
                publication["source_log_exit_evidence"] = evidence
        publish_json(
            self.probe.directory / "duckstation-source-log-private.json", publication
        )

    def duckstation_source_exit_evidence(
        self, launcher: SourceLogLauncher
    ) -> dict[str, object]:
        """Join an observed mapper to its wait without classifying the exit."""
        evidence = launcher.exit_evidence()
        mapper = self.probe.result.get("legacy_mapper_before_chord")
        if evidence and isinstance(mapper, dict):
            evidence["legacy_mapper_before_chord"] = mapper
            chord = self.probe.result.get("chord")
            if (
                isinstance(chord, dict)
                and chord.get("pressed") is True
                and chord.get("released") is True
            ):
                evidence["chord_started_ns"] = chord.get("started_ns")
            reaps = evidence.get("abnormal_reaps")
            if isinstance(reaps, list) and mapper.get("status") == "observed":
                evidence["legacy_mapper_wait_match"] = any(
                    isinstance(reap, dict)
                    and reap["pid"] == mapper["pid"]
                    and reap["start"] == mapper["start"]
                    for reap in reaps
                )
        return evidence

    def duckstation_source_boundary(
        self, descriptor: int, *, allow_forced: bool = False
    ) -> tuple[SourceLogLauncher, tuple[ProcessIdentity, int], dict[str, object]]:
        """Verify the original launcher, writer mount and pinned log descriptor."""
        containment = validate_duckstation_logs(
            DUCKSTATION_SETTINGS.parent,
            expected_mount=record(self.probe.result["source_log_containment"]),
        )
        launcher = self.probe.active_launcher()
        if (
            not isinstance(launcher, SourceLogLauncher)
            or launcher.identity is None
            or launcher.pidfd is None
            or (self.probe.forced and not allow_forced)
        ):
            message = "Original source-log lifecycle boundary missing"
            raise ProbeError(message)
        fdinfo = Path(f"/proc/self/fdinfo/{descriptor}").read_text(encoding="ascii")
        require(
            f"mnt_id:\t{containment['mount_id']}" in fdinfo.splitlines(),
            "Pinned DuckStation log is outside the original bounded mount",
        )
        return launcher, (launcher.identity, launcher.pidfd), containment

    def publish_duckstation_log_after_error(
        self, descriptor: int, payload: bytes, error: Exception
    ) -> None:
        """Keep a publication failure secondary to the original collection error."""
        try:
            self.publish_duckstation_source_log(descriptor, payload)
        except (
            OSError,
            RuntimeError,
            ValueError,
            LookupError,
            TypeError,
        ) as publication_error:
            error.add_note(
                "Private DuckStation source-log publication failed: "
                f"{type(publication_error).__name__}, "
                f"errno={getattr(publication_error, 'errno', None)}"
            )

    def retain_refused_duckstation_log(
        self, descriptor: int, unsettled: dict[str, object]
    ) -> None:
        """Recheck containment and retain the partial bytes without waiting for EOF."""
        payload = b""
        try:
            payload = os.pread(descriptor, 65536, 0)
            _, _, containment = self.duckstation_source_boundary(
                descriptor, allow_forced=True
            )
            unsettled["partial_containment"] = containment
        except (OSError, RuntimeError, ValueError, LookupError, TypeError) as error:
            unsettled["partial_failure"] = {
                "operation": "recheck-source-log",
                "class": type(error).__name__,
                "errno": getattr(error, "errno", None),
            }
            self.publish_duckstation_log_after_error(descriptor, payload, error)
            raise
        self.publish_duckstation_source_log(descriptor, payload)

    def finalize_duckstation_renderer(
        self, *, deadline: float | None = None, poll: float = ExitBudgets().poll
    ) -> None:
        """Retain a checked partial sample or require timely terminal settlement."""
        descriptor = self.probe.duckstation_log_fd
        pinned = self.probe.emulator_identity
        if pinned is None:
            message = "Pinned DuckStation process missing"
            raise ProbeError(message)
        if descriptor is None:
            message = "Pinned DuckStation backend log missing"
            raise ProbeError(message)
        termination = record(self.probe.result.get("termination_observation", {}))
        first = record(termination.get("source_log_supervision", {}))
        failed: dict[str, object] = {
            "status": "failed",
            "writer_settled": False,
            "read_eof": False,
            "exit_deadline": deadline,
            "initial_supervision": termination.get("source_log_supervision"),
        }
        self.probe.result["source_log_settlement"] = failed
        if deadline is None and (
            (self.probe.control == "pre-chord-death" and self.probe.forced)
            or isinstance(self.probe.result.get("expected_refusal"), dict)
        ):
            self.retain_refused_duckstation_log(descriptor, failed)
            return
        payload = b""
        try:
            # Retain the original inode even if quota/path acquisition fails later.
            payload = os.pread(descriptor, 65536, 0)
            launcher, writer, mount = self.duckstation_source_boundary(descriptor)
            proof = self.natural_duckstation_settlement(
                launcher=launcher, first=first, deadline=deadline, poll=poll
            )
            if proof is not None:
                failed["supervision"] = proof
            payload, settlement = settled_source_log(
                descriptor=descriptor,
                directory=DUCKSTATION_SETTINGS.parent,
                writers=((pinned, self.probe.emulator_descriptor()), writer),
                supervisor=proof or {},
                mapper_exit=(
                    self.duckstation_source_exit_evidence(launcher)
                    if self.probe.stock.legacy
                    else None
                ),
            )
            validate_duckstation_logs(
                DUCKSTATION_SETTINGS.parent,
                expected_mount=record(self.probe.result["source_log_containment"]),
            )
            if proof is not None:
                self.probe.permission()
            completed = time.monotonic()
            if proof is None:
                del settlement["supervision"]
            if deadline is not None and completed >= deadline:
                settlement.update(status="failed", read_eof=False, late=True)
            self.probe.result["source_log_settlement"] = {
                **failed,
                **mount,
                **settlement,
                "completed_monotonic": completed,
            }
            require(
                settlement["status"] == "passed",
                "DuckStation source-log writer did not settle",
            )
        except (OSError, RuntimeError, ValueError, LookupError, TypeError) as error:
            self.publish_duckstation_log_after_error(descriptor, payload, error)
            raise
        self.publish_duckstation_source_log(descriptor, payload)
        self.admit_duckstation_renderer(payload, pinned)

    def admit_duckstation_renderer(
        self, payload: bytes, pinned: ProcessIdentity
    ) -> None:
        """Require actual backend activation in the original settled log."""
        selected = self.probe.case.renderer
        mode = active_backend(payload)
        if mode is None:
            message = "Actual DuckStation active backend evidence missing"
            raise ProbeError(message)
        if mode not in (
            ("OpenGL", "OpenGLES") if selected == "OpenGL" else ("Vulkan",)
        ):
            message = "Actual DuckStation active backend differs from variant"
            raise ProbeError(message)
        self.probe.result["renderer"] = {
            "selected": selected,
            "active": mode,
            "activation": "pinned-open-file-device-context-hw-framebuffer",
            "pid": pinned.pid,
            "start": pinned.start,
            "visual_argument": self.probe.result.get("qt_visual"),
            "discovery": (
                "live-egl-x11"
                if selected == "OpenGL"
                and self.probe.result.get("qt_platform") != "wayland"
                else "not-run"
            ),
            "qt_platform": self.probe.result.get("qt_platform", "xcb"),
            "qt_platform_plugin": self.probe.result.get("qt_platform_plugin"),
        }

    def retain_partial_duckstation_log(self) -> None:
        """Retain pinned bytes without reopening the acceptance checkpoint."""
        if (
            self.probe.duckstation_log_fd is None
            or "source_log_settlement" in self.probe.result
        ):
            return
        with contextlib.suppress(
            OSError, RuntimeError, ValueError, LookupError, TypeError
        ):
            self.finalize_duckstation_renderer()
