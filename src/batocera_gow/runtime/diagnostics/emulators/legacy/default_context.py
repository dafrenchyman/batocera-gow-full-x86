"""Owned emulator legacy default operations."""

import contextlib
import os
import runpy
import signal
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    HOTKEYGEN,
    MAX_DAEMON_READER_SAMPLES,
    MAX_RESET_HELPER_ARGV_BYTES,
)
from batocera_gow.runtime.diagnostics.emulators.legacy.reader import (
    observe_legacy_daemon_reader,
)
from batocera_gow.runtime.diagnostics.emulators.records import record, records, text
from batocera_gow.runtime.diagnostics.input.receiver.context import (
    CONTEXT as LEGACY_CONTEXT,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.events import drain_input_events
from batocera_gow.runtime.input.process_pins import OwnedProcess, live
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import node_identity

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class LegacyDefault:
    """Borrow the probe lifetime for legacy default operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def prepare_legacy_default_context(self) -> None:
        """Capture unchanged43 default files without claiming live daemon state."""
        require(
            self.probe.stock.legacy and not LEGACY_CONTEXT.exists(),
            "Legacy launch did not begin with the stock default context",
        )
        namespace = runpy.run_path(str(HOTKEYGEN))
        reader = namespace.get("get_context")
        require(callable(reader), "Stock43 effective context reader is unavailable")
        if not callable(reader):
            message = "Stock43 effective context reader is missing"
            raise ProbeError(message)
        self.probe.legacy_context_reader = reader
        context = record(reader())
        require(
            isinstance(context.get("name"), str)
            and bool(context["name"])
            and record(context.get("keys")).get("menu") in (57, [57]),
            "Stock43 default context does not map menu to SPACE",
        )
        self.probe.legacy_default_context = context
        self.probe.legacy_reset_receipt = None
        self.probe.result["legacy_default_context"] = context

    @contextlib.contextmanager
    def legacy_reset_sender(
        self, argv: Sequence[str]
    ) -> Iterator[tuple[subprocess.Popen[bytes], OwnedProcess, dict[str, object]]]:
        """Pin one unchanged stock reset child and close it on every outcome."""
        helper = subprocess.Popen(  # noqa: S603 - Unchanged stock helper and fixed action admitted by the caller.
            argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        pin: OwnedProcess | None = None
        receipt: dict[str, object] = {
            "status": "failed",
            "pid": helper.pid,
            "requested_argv": list(argv),
            "expected_parent": os.getpid(),
            "expected_uid": os.getuid(),
            "expected_executable": sys.executable,
            "terminated_for_cleanup": False,
        }
        self.probe.result["legacy_reset_helper"] = receipt
        try:
            pin = OwnedProcess(helper.pid)
            receipt.update(process_receipt(pin))
            receipt["uid"] = Path(f"/proc/{pin.pid}").stat().st_uid
            receipt["executable"] = str(
                Path(f"/proc/{pin.pid}/exe").resolve(strict=True)
            )
            with Path(f"/proc/{pin.pid}/cmdline").open("rb") as stream:
                command = stream.read(MAX_RESET_HELPER_ARGV_BYTES + 1)
            require(
                len(command) <= MAX_RESET_HELPER_ARGV_BYTES,
                "Stock reset helper argv exceeds bound",
            )
            receipt["observed_argv"] = [
                item.decode("utf-8") for item in command.rstrip(b"\0").split(b"\0")
            ]
            receipt["returncode_before_identity_check"] = helper.poll()
            require(
                pin.parent == os.getpid()
                and receipt["uid"] == os.getuid()
                and Path(f"/proc/{pin.pid}/exe").samefile(sys.executable),
                "Stock reset helper is not this app's original child",
            )
            yield helper, pin, receipt
        finally:
            if helper.poll() is None:
                receipt["terminated_for_cleanup"] = True
                if pin is not None:
                    pin.send(signal.SIGTERM)
                else:
                    helper.terminate()
                try:
                    helper.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    if pin is not None:
                        pin.send(signal.SIGKILL)
                    else:
                        helper.kill()
                    helper.wait(timeout=1)
            receipt["returncode"] = helper.poll()
            if pin is not None:
                pin.close()

    def sample_legacy_default_reader(
        self,
        partial: dict[str, object],
        helper: subprocess.Popen[bytes],
        pin: OwnedProcess,
        deadline: float,
    ) -> None:
        """Retain at most three instant snapshots inside the original challenge."""
        for row in self.probe.input_route.shortcut_sources():
            if row.get("source_pid") == pin.pid:
                partial["observed_helper_source"] = row
                require(
                    row.get("name") == "virtual keyboard"
                    and row.get("role") == "shortcut"
                    and (
                        partial["helper_source"] is None
                        or row == partial["helper_source"]
                    ),
                    "Stock reset helper source changed identity",
                )
                partial["helper_source"] = row
        samples = records(partial["daemon_reader_samples"])
        source, final = partial["helper_source"], self.probe.final_identity
        if not isinstance(source, dict):
            return
        if not samples:
            reason = "first-helper-source"
        elif helper.poll() is not None and len(samples) == 1:
            reason = "helper-return"
        elif time.monotonic() >= deadline and len(samples) < MAX_DAEMON_READER_SAMPLES:
            reason = "deadline"
        else:
            return
        sample: dict[str, object] = {
            "reason": reason,
            "status": "partial",
            "readable_helper_descriptor": None,
        }
        if final is not None and self.probe.final_fd is not None:
            sample.update(
                observe_legacy_daemon_reader(
                    final[0],
                    final[1],
                    self.probe.final_fd,
                    Path(text(source["node"])),
                    helper_sysname=text(source["sysname"]),
                )
            )
        samples.append(sample)
        partial["daemon_reader_samples"] = samples

    def legacy_live_default_check(self) -> dict[str, object]:
        """After original return, observe live stock menu-to-SPACE on SAME final."""
        baseline = self.probe.legacy_default_context
        reader = self.probe.legacy_context_reader
        require(
            self.probe.stock.legacy and baseline is not None and reader is not None,
            "Legacy default-context baseline is missing",
        )
        if baseline is None or reader is None:
            message = "Legacy default-context baseline is unavailable"
            raise ProbeError(message)
        require(
            self.probe.result.get("display_protocol") == "x11"
            and self.probe.desktop is not None
            and self.probe.original_x11_window is not None
            and self.probe.desktop.cardinal(
                self.probe.original_x11_window, "_NET_WM_PID"
            )
            is None,
            "Live default-context check requires original window disappearance",
        )
        window_gone = time.monotonic()
        self.probe.chords.require_original_emulator()
        require(
            not live(self.probe.emulator_descriptor()),
            "Live default-context check cannot precede original emulator exit",
        )
        emulator_gone = time.monotonic()
        require(
            self.probe.active_launcher().poll() == 0,
            "Live default-context check cannot precede original stock return",
        )
        returned = time.monotonic()
        require(
            not LEGACY_CONTEXT.exists() and record(reader()) == baseline,
            "Original stock launcher did not restore the full default mapping",
        )
        descriptor = self.probe.input_route.legacy_final_reader()
        final = self.probe.final_identity
        pending, removed = drain_input_events(descriptor)
        require(
            not pending
            and not removed
            and not read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96),
            "Live default-context check requires the neutral original final",
        )
        # The stock env shebang has a second exec before Python. Start its
        # unchanged script with this already-selected stock interpreter so the
        # immediate executable guard cannot observe that intermediate process.
        argv = [sys.executable, str(HOTKEYGEN), "--send", "menu"]
        started = time.monotonic()
        events: list[list[int]] = []
        expected = [[1, 57, 1], [1, 57, 0]]
        partial: dict[str, object] = {
            "status": "incomplete",
            "started_monotonic": started,
            "deadline_monotonic": started + 2,
            "original_window_absent_observed_monotonic": window_gone,
            "original_emulator_dead_observed_monotonic": emulator_gone,
            "original_return_observed_monotonic": returned,
            "device_before": list(final) if final is not None else None,
            "expected_events": expected,
            "events": events,
            "daemon_reader_samples": [],
            "helper_source": None,
        }
        self.probe.result["legacy_live_default_observation"] = partial
        with self.legacy_reset_sender(argv) as (helper, pin, helper_receipt):
            deadline = started + 2
            while True:
                self.probe.permission()
                self.sample_legacy_default_reader(partial, helper, pin, deadline)
                batch, removed = drain_input_events(descriptor)
                events.extend(batch)
                code = helper.poll()
                partial.update(
                    last_observed_monotonic=time.monotonic(),
                    final_removed=removed,
                    helper_returncode=code,
                )
                require(
                    not removed and events == expected[: len(events)],
                    "Live default-context check emitted unexpected final events",
                )
                require(
                    code in (None, 0), "Unchanged stock reset helper did not return0"
                )
                if (
                    code == 0
                    and events == expected
                    and partial["helper_source"] is not None
                ):
                    break
                require(
                    time.monotonic() < deadline,
                    "Live default-context check did not complete within its bound",
                )
                time.sleep(0.01)
            time.sleep(0.05)
            extra, removed = drain_input_events(descriptor)
            partial.update(extra_events=extra, final_removed=removed)
            self.probe.input_route.pin_final(self.probe.input_route.input_status())
            require(
                not extra
                and not removed
                and not read_ioctl_bits(
                    descriptor=descriptor, request=0x80604518, size=96
                )
                and self.probe.final_identity == final
                and not LEGACY_CONTEXT.exists()
                and record(reader()) == baseline,
                "Live default-context check lost exact release or unchanged defaults",
            )
            partial["status"] = helper_receipt["status"] = "passed"
            receipt: dict[str, object] = {
                "status": "passed",
                "kind": "live default-context check",
                "post_original_launcher_return": True,
                "emulator": asdict(self.probe.pinned_emulator()),
                "launcher": {
                    "pid": self.probe.active_launcher().pid,
                    "start": self.probe.launcher_start,
                    "code": self.probe.active_launcher().poll(),
                },
                "window": self.probe.original_x11_window,
                "observer": {"pid": os.getpid(), "uid": os.getuid()},
                "original_window_absent_observed_monotonic": window_gone,
                "original_emulator_dead_observed_monotonic": emulator_gone,
                "original_return_observed_monotonic": returned,
                "started_monotonic": started,
                "completed_monotonic": time.monotonic(),
                "baseline_context": baseline,
                "reset_context": record(reader()),
                "device_before": list(final) if final is not None else None,
                "device_after": list(self.probe.final_identity)
                if self.probe.final_identity is not None
                else None,
                "event_reader": {
                    "fd": descriptor,
                    "node_identity": list(node_identity(os.fstat(descriptor))),
                },
                "helper": {**helper_receipt, "returncode": helper.returncode},
                "helper_source": partial["helper_source"],
                "injection_kind": "stock43-helper-virtual-keyboard",
                "events": events,
                "neutral": True,
                "service_retired": False,
                "not_gameplay_or_physical_forwarding_proof": True,
            }
        return receipt
