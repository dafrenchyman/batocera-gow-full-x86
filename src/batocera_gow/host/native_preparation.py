"""Opt-in native image preparation and serial scenario ownership.

Importing this module resolves no settings and performs no Docker or SSH work.
Only an explicitly authorized caller may construct and prepare a native session.
"""

import base64
import json
import os
import signal
import tempfile
import time
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from types import FrameType, TracebackType
from typing import NoReturn, Self

from batocera_gow.host.common import docker_command
from batocera_gow.host.native_artifacts import Artifacts, read_private_artifact
from batocera_gow.host.native_freshness import (
    MAX_IMAGE_BYTES,
    BuildSnapshot,
    DockerImages,
    LocalImages,
)
from batocera_gow.host.native_integration import (
    Coordinator,
    NativeCase,
    NativeConfig,
    SSHTransport,
    SystemClock,
    Transport,
    consume_native_review,
    load_integrity,
    read_reproduction_record,
    sanitize,
)
from batocera_gow.host.native_matrix import (
    RECEIVER_CASES,
    advertised_coverage,
    aggregate_regression,
    native_transport_complete,
    visual_cases,
)
from batocera_gow.host.native_remote import (
    IMAGE_CHUNK_BYTES,
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.output_retention import evidence_directory
from batocera_gow.host.qualification_checks import (
    ParentInputChecks,
    SystemProcesses,
    validate_parent_input_binding,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.media_catalog import emulator_case, load_catalog
from batocera_gow.runtime.mounted_media import ContentRoots
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract


def _interrupt(signum: int, _frame: FrameType | None) -> NoReturn:
    """Route authorized execution interruption through coordinator cleanup."""
    raise InterruptedError("Native execution received signal " + str(signum))


@contextmanager
def _cleanup_signals() -> Iterator[None]:
    """Restore borrowed process signal handlers after serial native ownership."""
    previous = {}
    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous[signum] = signal.signal(signum, _interrupt)
        yield
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


def require_authorization(  # noqa: PLR0913 - connection knowledge and independent target/root/worker consent must stay explicit.
    *,
    enabled: bool,
    target: str,
    authorized_target: str | None,
    host_root: str,
    authorized_root: str | None,
    workers: str | None,
    worker_environment: Mapping[str, str],
) -> None:
    """Require deliberate effect authorization independently of settings values."""
    if not enabled or target != authorized_target or host_root != authorized_root:
        message = (
            "Native execution requires --authorize-native and exact "
            "target/resource authorization"
        )
        raise NativeError(message)
    if workers not in (None, "0", "no") or worker_environment.get(
        "PYTEST_XDIST_WORKER"
    ):
        message = "Native execution refuses parallel pytest workers"
        raise NativeError(message)


def _session_rows(
    reports: Mapping[str, object],
    selection: ImageSelection,
) -> tuple[list[dict[str, object]], list[dict[str, object]], bool]:
    """Retain complete receiver proof without changing any machine disposition."""
    rows: list[dict[str, object]] = []
    receivers: list[dict[str, object]] = []
    for name, value in reports.items():
        report = record(value)
        if name == "parent-input":
            continue
        if name in RECEIVER_CASES:
            observed = [record(row) for row in sequence(report.get("receiver_checks"))]
            receivers.extend(row for row in observed if row.get("name") == name)
        else:
            rows.extend(record(row) for row in sequence(report.get("cases")))
            if name == "receivers":
                receivers.extend(
                    record(row) for row in sequence(report.get("receiver_checks"))
                )
    receiver_names = [row.get("name") for row in receivers]
    receiver_passed = (
        len(receiver_names) == len(RECEIVER_CASES)
        and all(isinstance(name, str) for name in receiver_names)
        and set(receiver_names) == set(RECEIVER_CASES)
        and all(row.get("status") == "passed" for row in receivers)
    )
    if receivers and "receivers" not in reports:
        rows.append(
            {
                "name": "receivers",
                "status": "passed" if receiver_passed else "failed",
            }
        )
    receiver_passed = receiver_passed and any(
        row.get("name") == "receivers"
        and row.get("status") == "passed"
        and native_transport_complete(row, selection=selection)
        for row in rows
    )
    return rows, receivers, receiver_passed


def validate_retained_transport(
    report_path: Path | None, report: Mapping[str, object]
) -> None:
    """Read qualifying native proof through its owned coordinator directory."""
    for value in sequence(report.get("cases")):
        receiver = record(value)
        if receiver.get("name") != "receivers" or not native_transport_complete(
            receiver, selection=ImageSelection.from_record(report)
        ):
            continue
        if report_path is None:
            message = "Original native receiver coordinator evidence missing"
            raise NativeError(message)
        transport = record(receiver.get("native_transport"))
        root = record(transport.get("root"))
        reference = record(record(receiver.get("report")).get("native_transport"))
        consumer_name = (
            text(receiver.get("name")) + "-native-transport-consumers-raw.json"
        )
        for name, expected in (
            (text(root.get("raw_path")), record(root.get("receipt"))),
            (
                consumer_name,
                record(transport.get("consumers")),
            ),
        ):
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or not relative.parts:
                message = "Invalid retained native transport evidence reference"
                raise NativeError(message)
            data = read_private_artifact(report_path.parent / relative)
            retained = record(json.loads(data))
            if sanitize(retained) != expected or (
                name == consumer_name and reference.get("bytes") != len(data)
            ):
                message = "Retained native transport evidence changed"
                raise NativeError(message)


def retained_coordinator_bindings(
    session_path: Path,
    session: Mapping[str, object],
    reports: Mapping[str, object],
) -> tuple[dict[str, object], Path | None]:
    """Admit original coordinator bytes and retain their exact evidence origins."""
    retained_bindings: dict[str, object] = {}
    receiver_path: Path | None = None
    for name, value in record(session.get("report_evidence")).items():
        reference = record(value)
        path = Path(text(reference.get("path")))
        if path.is_absolute() or ".." in path.parts:
            message = "Invalid original coordinator evidence reference"
            raise NativeError(message)
        original_path = session_path.parent / path
        data = read_private_artifact(original_path)
        original = record(json.loads(data))
        if name == "parent-input":
            original.pop("raw_evidence", None)
        if original != reports.get(name):
            message = "Original coordinator evidence changed"
            raise NativeError(message)
        if name == "receivers":
            receiver_path = original_path
        retained_bindings[name] = {
            **reference,
            "path": str(original_path.resolve()),
        }
    return retained_bindings, receiver_path


class NativeSession:
    """Own one prepared image and independent serial case coordinators."""

    def __init__(
        self,
        snapshot: BuildSnapshot,
        config: NativeConfig,
        transport: Transport,
        images: LocalImages,
        artifacts: Artifacts,
    ) -> None:
        """Borrow explicit build/transport boundaries and own only session evidence."""
        if snapshot.image != config.image:
            message = "Native configuration differs from verified image"
            raise NativeError(message)
        self.snapshot: BuildSnapshot = snapshot
        self.config: NativeConfig = config
        self.transport: Transport = transport
        self.images: LocalImages = images
        self.artifacts: Artifacts = artifacts
        self.parent_input = ParentInputChecks(
            root=snapshot.root,
            image=snapshot.image,
            build_id=snapshot.build_id,
            processes=SystemProcesses(),
            environment=os.environ,
            remote=(
                SSHTransport(
                    transport.config,
                    files("batocera_gow.host")
                    .joinpath("parent_input_remote.py")
                    .read_text(encoding="utf-8"),
                )
                if isinstance(transport, SSHTransport)
                else None
            ),
            native=config,
        )
        self.reports: dict[str, dict[str, object]] = {}
        self.report_evidence: dict[str, object] = {}
        self.preparation: dict[str, object] = {"status": "not-run"}
        self.blocked: str | None = None
        self.retain_reservation: bool = False
        self.prepared: bool = False
        self.running: bool = False
        self.reservation: tuple[Coordinator, NativeCase] | None = None
        self.psx_selections: dict[str, dict[str, object]] = {}

    def __enter__(self) -> Self:
        """Prepare once and unwind all owned resources if setup cannot yield."""
        completed = False
        try:
            self.prepare()
            completed = True
            return self
        finally:
            if not completed:
                self.finish()

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Finalize aggregate evidence and the owned reservation."""
        self.finish()

    def _remove_owned_state(self, coordinator: Coordinator, case: NativeCase) -> None:
        """Require an explicit successful owned-state removal response."""
        if not case.pin:
            message = "Native allocation response is unresolved; retain owned state"
            raise NativeError(message)
        result = coordinator.call(
            "remove_state",
            time.monotonic() + self.config.budgets.cleanup,
            case,
            startup_resolved=True,
        )
        if result.get("removed") is not True:
            message = "Native owned-state cleanup unresolved"
            raise NativeError(message)

    def _upload_image(
        self,
        coordinator: Coordinator,
        transfer: NativeCase,
        archive: Path,
        deadline: float,
        size: int,
    ) -> None:
        """Stream one bounded archive and require the loaded immutable image."""
        offset = 0
        with archive.open("rb") as stream:
            while data := stream.read(IMAGE_CHUNK_BYTES):
                coordinator.discover(time.monotonic() + self.config.budgets.call, None)
                response = coordinator.call(
                    "image_chunk",
                    deadline,
                    transfer,
                    offset=offset,
                    data=base64.b64encode(data).decode("ascii"),
                )
                offset += len(data)
                if response.get("offset") != offset:
                    message = "Remote image transfer offset mismatch"
                    raise NativeError(message)
        coordinator.discover(time.monotonic() + self.config.budgets.call, None)
        started = time.monotonic()
        remaining = min(300, deadline - started)
        if remaining <= 0:
            message = "Native image transfer deadline expired"
            raise NativeError(message)
        request = coordinator.base("image_load", transfer)
        request.update(offset=size, timeout=remaining)
        loaded = self.transport.request(request, remaining)
        if time.monotonic() >= started + remaining:
            message = "Native image transfer deadline expired"
            raise NativeError(message)
        if loaded.get("image") != self.snapshot.image:
            message = "Loaded native image identity mismatch"
            raise NativeError(message)
        self.preparation.update(
            status="passed",
            image=self.snapshot.image,
            reused=False,
            archive_bytes=size,
        )

    def _transfer_image(self, coordinator: Coordinator) -> None:
        """Own temporary archive storage and cleanup of one exclusive transfer home."""
        transfer = coordinator.make_case("frontend")
        attempted = False
        transfer_evidence: dict[str, object] = {
            "case_id": transfer.case_id,
            "pin": None,
            "cleanup_complete": False,
        }
        deadline = time.monotonic() + 900
        try:
            with tempfile.TemporaryDirectory(
                prefix="native-image-", dir=self.artifacts.path
            ) as temporary:
                archive = Path(temporary) / "image.tar.gz"
                self.images.save(
                    self.snapshot.image, archive, min(300, deadline - time.monotonic())
                )
                size = archive.stat().st_size
                if not 0 < size <= MAX_IMAGE_BYTES:
                    message = (
                        "Local image archive exceeds bounded native transfer storage"
                    )
                    raise NativeError(message)
                coordinator.discover(time.monotonic() + self.config.budgets.call, None)
                self.preparation = {
                    "status": "preparing",
                    "transfer": transfer_evidence,
                }
                attempted = True
                allocation = coordinator.call("allocate", deadline, transfer)
                transfer.pin = record(allocation.get("pin"))
                transfer_evidence["pin"] = transfer.pin
                self._upload_image(coordinator, transfer, archive, deadline, size)
        finally:
            if attempted:
                try:
                    self._remove_owned_state(coordinator, transfer)
                    transfer_evidence["cleanup_complete"] = True
                except (NativeError, OSError, ValueError) as error:
                    transfer_evidence["cleanup_complete"] = False
                    self.retain_reservation = True
                    self.blocked = "Native image transfer cleanup unresolved"
                    self.preparation["status"] = "failed"
                    raise NativeError(self.blocked) from error

    def prepare(self) -> None:
        """Reuse exact remote image or upload/load once after read-only safety gates."""
        if self.prepared:
            return

        coordinator = Coordinator(
            self.config, self.transport, SystemClock(), self.artifacts, uuid.uuid4().hex
        )
        preflight = coordinator.call(
            "preflight",
            time.monotonic() + self.config.budgets.call,
            prepare_image=True,
            protected=[
                str(Path(self.config.host_root) / "profile-data"),
                *(
                    [self.config.roots.roms, self.config.roots.bios]
                    if self.config.roots is not None
                    else []
                ),
            ],
        )
        coordinator.preflight = preflight
        coordinator.wolf_id = text(preflight.get("wolf_id"))
        coordinator.discover(time.monotonic() + self.config.budgets.call, None)
        reservation = coordinator.make_case("frontend")
        reservation.case_id = "native-session-reservation"
        self.reservation = (coordinator, reservation)
        allocated = coordinator.call(
            "allocate", time.monotonic() + self.config.budgets.call, reservation
        )
        reservation.pin = record(allocated.get("pin"))
        status = coordinator.call(
            "image_status", time.monotonic() + self.config.budgets.call
        )
        if status.get("present") is True:
            if status.get("image") != self.snapshot.image:
                message = "Remote image identity mismatch"
                raise NativeError(message)
            self.preparation = {
                "status": "passed",
                "image": self.snapshot.image,
                "reused": True,
            }
            self.prepared = True
            return
        if status.get("present") is not False:
            message = "Remote image availability is unknown"
            raise NativeError(message)
        self._transfer_image(coordinator)

        self.prepared = True

    def run(self, name: str) -> dict[str, object]:
        """Execute actual maintained assertions with independent owned case state."""
        if not self.prepared or self.blocked or self.running or name in self.reports:
            message = (
                self.blocked or "Native session is not ready for a new serial case"
            )
            raise NativeError(message)
        if (
            name == "receivers" and any(case in self.reports for case in RECEIVER_CASES)
        ) or (name in RECEIVER_CASES and "receivers" in self.reports):
            message = "Combined and selected receiver cases cannot share a session"
            raise NativeError(message)

        if name == "parent-input":
            return self._run_parent_input()

        receiver = name if name in RECEIVER_CASES else None
        tier = (
            "frontend-smoke"
            if name == "frontend"
            else "receiver-smoke"
            if receiver or name == "receivers"
            else emulator_case(name).tier
        )
        selection = self.config.case_selections.get(name)
        if name in ("psx-duckstation", "psx-duckstation-vulkan"):
            counterpart = (
                "psx-duckstation-vulkan"
                if name == "psx-duckstation"
                else "psx-duckstation"
            )
            selection = (
                selection
                or self.config.case_selections.get(counterpart)
                or next(iter(self.psx_selections.values()), None)
            )
        config = replace(
            self.config,
            tier=tier,
            receiver_case=receiver,
            selection=selection,
            case_selections={},
        )
        run_id = uuid.uuid4().hex
        artifacts = Artifacts(self.artifacts.path, run_id)
        self.running = True
        try:
            coordinator = Coordinator(
                config, self.transport, SystemClock(), artifacts, run_id
            )

            report = coordinator.run()
            self.reports[name] = report
            self.report_evidence[name] = {
                "path": (artifacts.path / "report.json")
                .relative_to(self.artifacts.path)
                .as_posix(),
            }
            if report.get("cleanup_complete") is not True:
                self.retain_reservation = True
                self.blocked = "Native cleanup or isolation barrier unresolved"
            elif report.get("interruption"):
                self.blocked = "Native case interrupted after cleanup"
            self._retain_psx_selection(name, report, artifacts.path)

        except (NativeError, OSError, ValueError, InterruptedError):
            self.blocked = (
                self.blocked or "Native case failed before publishing its result"
            )
            raise
        else:
            return report
        finally:
            self.running = False
            artifacts.close()

    def _run_parent_input(self) -> dict[str, object]:
        """Own the same finite parent regression used by the full qualifier."""
        if self.config.image_selection.display_backend != "stock-labwc":
            message = "Parent-input regression requires stock LabWC"
            raise NativeError(message)
        owned = Artifacts(self.artifacts.path, uuid.uuid4().hex)
        self.running = True
        try:
            report = self.parent_input.run(owned)
            self.reports["parent-input"] = report
            self.report_evidence["parent-input"] = {
                "path": (owned.path / "parent-input-report.json")
                .relative_to(self.artifacts.path)
                .as_posix(),
            }
            if report.get("cleanup_complete") is not True:
                self.retain_reservation = True
                self.blocked = "Parent-input cleanup unresolved"
            return report
        finally:
            self.running = False
            owned.close()

    def _retain_psx_selection(
        self, name: str, report: dict[str, object], directory: Path
    ) -> None:
        """Bind independently executed renderers to the same private disc record."""
        if name not in ("psx-duckstation", "psx-duckstation-vulkan"):
            return
        rows = [record(row) for row in sequence(report.get("cases"))]
        if not any(
            row.get("name") == name and row.get("status") == "passed" for row in rows
        ):
            return
        selected = read_reproduction_record(directory / (name + "-selection.json"))
        self.psx_selections[name] = selected
        self._check_psx_selections()
        if self.blocked:
            raise NativeError(self.blocked)

    def _check_psx_selections(self) -> None:
        """Refuse aggregate acceptance if renderer observations name different media."""
        selections = list(self.psx_selections.values())
        if selections and any(value != selections[0] for value in selections[1:]):
            self.blocked = "DuckStation renderers used different selected media"

    def finish(self) -> dict[str, object]:
        """Publish the full aggregate; a selected subset never passes the gate."""
        self._check_psx_selections()
        if self.reservation is not None and not self.retain_reservation:
            coordinator, reservation = self.reservation
            try:
                self._remove_owned_state(coordinator, reservation)
                self.reservation = None
            except (NativeError, OSError, ValueError):
                self.blocked = "Native reservation cleanup unresolved"
                self.retain_reservation = True
        rows, receivers, receiver_passed = _session_rows(
            self.reports, self.config.image_selection
        )
        evidence = (
            self.prepared
            and not self.blocked
            and all(
                report.get("evidence_complete") is True
                and report.get("diagnostic_only") is not True
                and not report.get("experimental_overlay")
                and report.get("qualification_eligible") is not False
                for report in self.reports.values()
            )
        )
        cleanup = (
            not self.retain_reservation
            and self.reservation is None
            and all(
                report.get("cleanup_complete") is True
                for report in self.reports.values()
            )
        )
        aggregate = aggregate_regression(
            rows,
            receivers,
            evidence_complete=evidence,
            cleanup_complete=cleanup,
            interrupted=self.blocked is not None,
            selection=self.config.image_selection,
            parent_input=self.reports.get("parent-input"),
            image=self.snapshot.image,
            build_id=self.snapshot.build_id,
        )
        if self.config.frontend_scope == "display":
            aggregate["full_regression_gate"] = False
            aggregate["acceptance_complete"] = False
            aggregate["status"] = "failed"
        aggregate.update(
            schema=2,
            image=self.snapshot.image,
            preparation=self.preparation,
            frontend_scope=self.config.frontend_scope,
            frontend_keyboard=(
                "not-run"
                if self.config.frontend_scope == "display"
                else "required-for-stock-labwc-frontend"
            ),
            cases=rows,
            receiver_checks=receivers,
            selected_cases=list(self.reports),
            reports=self.reports,
            report_evidence=self.report_evidence,
            source=self.config.source,
            build_id=self.config.build_id,
            stock_sha256=self.config.stock_sha256,
            **self.config.image_selection.record(),
            session_error=self.blocked,
            full_frontend_receiver_gate=(
                receiver_passed
                and self.config.frontend_scope == "full"
                and evidence
                and cleanup
                and any(
                    row.get("name") == "frontend" and row.get("status") == "passed"
                    for row in rows
                )
            ),
            selection_status=(
                "passed"
                if self.reports
                and evidence
                and cleanup
                and all(
                    report.get("status") == "passed" for report in self.reports.values()
                )
                else "failed"
            ),
            reservation=(
                {
                    "case_id": self.reservation[1].case_id,
                    "pin": self.reservation[1].pin,
                }
                if self.reservation is not None
                else None
            ),
            coverage=advertised_coverage(
                [
                    str(row["name"])
                    for row in rows
                    if row.get("status") == "passed"
                    and row.get("name") not in ("frontend", "receivers")
                    and (
                        row.get("name") not in visual_cases(self.config.image_selection)
                        or row.get("visual_acceptance") == "accepted"
                    )
                ],
                [
                    name
                    for name in self.reports
                    if name
                    not in ("frontend", "receivers", "parent-input", *RECEIVER_CASES)
                ],
                project_root=self.config.project_root,
                selection=self.config.image_selection,
            ),
        )
        self.artifacts.put(
            "session-report.json",
            json.dumps(sanitize(aggregate), indent=2, sort_keys=True).encode() + b"\n",
        )
        if self.blocked:
            raise NativeError(self.blocked)
        return aggregate

    @staticmethod
    def resume_review(  # noqa: PLR0913 - original session, review, current identity and output authority are independent.
        *,
        snapshot: BuildSnapshot,
        session_path: Path,
        reviewed_paths: Sequence[Path],
        stock_manifest: Path,
        build_id: str,
        selection: ImageSelection,
        artifacts: Artifacts,
    ) -> dict[str, object]:
        """Publish a derived session after local review, with no native effects.

        Bind the accepted review to the raw coordinator bytes recorded by this
        session. All other cases, machine failures and cleanup remain unchanged.
        """
        original = read_private_artifact(session_path)
        session = record(json.loads(original))
        if session.get("review_resumption") is not None:
            message = "Review resumption requires the immutable original session"
            raise NativeError(message)
        if (
            session.get("image") != snapshot.image
            or session.get("build_id") != snapshot.build_id
            or session.get("build_id") != build_id
            or ImageSelection.from_record(session) != selection
        ):
            message = "Reviewed session does not match current exact build inputs"
            raise NativeError(message)
        reports = dict(record(session.get("reports")))
        retained_bindings, receiver_path = retained_coordinator_bindings(
            session_path=session_path, session=session, reports=reports
        )
        if selection.display_backend == "stock-labwc":
            validate_parent_input_binding(
                session_path,
                session,
                image=snapshot.image,
                build_id=snapshot.build_id,
            )
        validate_retained_transport(receiver_path, record(reports.get("receivers")))
        reviewed_reports: dict[str, object] = {}
        if not reviewed_paths:
            message = "Review resumption requires explicitly selected native reviews"
            raise NativeError(message)
        for reviewed_path in reviewed_paths:
            reviewed = record(json.loads(read_private_artifact(reviewed_path)))
            name = text(record(reviewed.get("visual_acceptance")).get("case"))
            if name not in visual_cases(selection) or name in reviewed_reports:
                message = "Unknown or duplicate reviewed native case"
                raise NativeError(message)
            binding = record(record(session.get("report_evidence")).get(name))
            relative = Path(text(binding.get("path")))
            if relative.is_absolute() or ".." in relative.parts:
                message = "Invalid original coordinator evidence reference"
                raise NativeError(message)
            raw_path = session_path.parent / relative
            raw = record(json.loads(read_private_artifact(raw_path)))
            if raw != reports.get(name) or any(
                raw.get(key) != session.get(key)
                for key in (
                    "image",
                    "build_id",
                    "release",
                    "cpu_variant",
                    "display_backend",
                )
            ):
                message = "Review does not identify the session's original coordinator"
                raise NativeError(message)
            reviewed_report = consume_native_review(
                report_path=raw_path,
                reviewed_path=reviewed_path,
                stock_manifest=stock_manifest,
                project_root=snapshot.root,
            )
            reports[name] = reviewed_report
            reviewed_reports[name] = {
                "report": reviewed_report,
                "path": str(reviewed_path.resolve()),
            }
        rows, receivers, receiver_passed = _session_rows(reports, selection)
        aggregate = aggregate_regression(
            cases=rows,
            receivers=receivers,
            evidence_complete=session.get("evidence_complete") is True,
            cleanup_complete=session.get("cleanup_complete") is True,
            interrupted=bool(session.get("session_error")),
            selection=selection,
            parent_input=(
                record(reports.get("parent-input"))
                if selection.display_backend == "stock-labwc"
                else None
            ),
            image=snapshot.image,
            build_id=snapshot.build_id,
        )
        derived = {
            **session,
            **aggregate,
            "cases": rows,
            "report_evidence": retained_bindings,
            "full_frontend_receiver_gate": (
                receiver_passed
                and session.get("frontend_scope") == "full"
                and session.get("evidence_complete") is True
                and session.get("cleanup_complete") is True
                and not session.get("session_error")
                and any(
                    row.get("name") == "frontend" and row.get("status") == "passed"
                    for row in rows
                )
            ),
            "reviewed_reports": reviewed_reports,
        }
        if (
            session.get("selection_status") != "passed"
            or session.get("frontend_scope") != "full"
        ):
            derived.update(
                status="failed", full_regression_gate=False, acceptance_complete=False
            )
        derived.update(
            original_session_path=str(session_path.resolve()),
            review_resumption="local-only-no-phase-replay",
        )
        derived["coverage"] = advertised_coverage(
            [
                str(row["name"])
                for row in rows
                if row.get("status") == "passed"
                and row.get("name") not in ("frontend", "receivers")
                and (
                    row.get("name") not in visual_cases(selection)
                    or row.get("visual_acceptance") == "accepted"
                )
            ],
            [
                name
                for name in reports
                if name
                not in ("frontend", "receivers", "parent-input", *RECEIVER_CASES)
            ],
            project_root=snapshot.root,
            selection=selection,
        )
        artifacts.put("original-session-report.json", original)
        artifacts.put(
            "session-report.json",
            json.dumps(derived, indent=2, sort_keys=True).encode() + b"\n",
        )
        return derived


def configured_native(
    settings: HostSettings,
    project_root: Path,
    build: Path,
    stock: Path,
) -> NativeConfig:
    """Assemble frozen native configuration from one already-resolved snapshot."""
    image, source, stock_sha, inventory = load_integrity(build, stock, "regression")
    build_record = record(json.loads(build.read_text(encoding="utf-8")))
    selection = ImageSelection.from_record(build_record)

    def setting(name: str, default: str | None = None) -> str:
        value = settings.get("BATOCERA_GOW_" + name, default)
        if not value:
            raise NativeError(
                "Required native setting is missing: BATOCERA_GOW_" + name
            )
        return value

    try:
        return NativeConfig(
            image,
            source,
            stock_sha,
            (
                None
                if selection.display_backend == "stock-labwc"
                and not any(
                    settings.get("BATOCERA_GOW_" + kind + "_ROOT")
                    for kind in ("ROMS", "BIOS")
                )
                else ContentRoots.from_environment(settings.values)
            ),
            inventory,
            setting("RENDER_NODE"),
            setting("VIDEO_CAPS"),
            tuple(
                (settings.get("BATOCERA_GOW_INFRASTRUCTURE_CONTAINERS") or "").split()
            ),
            host_root=setting("HOST_ROOT", "/etc/wolf"),
            local_root=setting("LOCAL_ROOT", "/etc/wolf"),
            wolf_container=setting("WOLF_CONTAINER", "wolf"),
            api_socket=setting("API_SOCKET", "/var/run/wolf/wolf.sock"),
            profile=setting("PROFILE", "user"),
            uid=int(setting("UID", "1000")),
            gid=int(setting("GID", "1000")),
            tier="regression",
            project_root=project_root,
            image_selection=selection,
            build_id=text(build_record.get("build_id")),
            windows_sdl_probe=(
                Path(value)
                if (value := settings.get("BATOCERA_GOW_WINDOWS_SDL_PROBE"))
                else None
            ),
            catalog=load_catalog(
                project_root
                / "tests/assets/media"
                / StockContract(selection).catalog_asset,
                selection=selection,
            ),
        )
    except ValueError:
        msg = "Native settings are invalid"
        raise NativeError(msg) from None


@contextmanager
def open_native_session(  # noqa: PLR0913 - explicit target/root consent and worker safety are independent of settings.
    settings: HostSettings,
    *,
    project_root: Path,
    authorized_target: str | None,
    authorized_root: str | None,
    enabled: bool,
    workers: str | None = None,
    worker_environment: Mapping[str, str],
) -> Iterator[NativeSession]:
    """Own fixture preparation and finalization, including failure before yield."""
    ssh = settings.ssh()
    host_root = settings.get("BATOCERA_GOW_HOST_ROOT", "/etc/wolf") or "/etc/wolf"
    require_authorization(
        enabled=enabled,
        target=ssh.target,
        authorized_target=authorized_target,
        host_root=host_root,
        authorized_root=authorized_root,
        workers=workers,
        worker_environment=worker_environment,
    )
    root = project_root.resolve()
    build = Path(
        settings.get("BATOCERA_GOW_BUILD_MANIFEST")
        or root / "output/gow-full-x86/build-manifest.json"
    )
    evidence = evidence_directory(root, build)
    stock = Path(
        settings.get("BATOCERA_GOW_STOCK_MANIFEST") or evidence / "stock-manifest.json"
    )
    runtime = Path(settings.get("BATOCERA_GOW_RUNTIME_ROOT") or evidence / "runtime")
    images = DockerImages(docker_command(settings.values))
    snapshot = BuildSnapshot.verify(root, build, runtime, images)
    config = configured_native(settings, root, build, stock)
    if config.image != snapshot.image or config.build_id != snapshot.build_id:
        message = "Selected build record changed while preparing native configuration"
        raise NativeError(message)
    artifacts = Artifacts(
        Path(settings.get("BATOCERA_GOW_OUTPUT") or root / "output/integration"),
        uuid.uuid4().hex,
    )
    try:
        session = NativeSession(
            snapshot,
            config,
            SSHTransport(
                ssh,
                files("batocera_gow.host")
                .joinpath("native_remote.py")
                .read_text(encoding="utf-8"),
            ),
            images,
            artifacts,
        )
        session.parent_input = ParentInputChecks(
            root=root,
            image=snapshot.image,
            build_id=snapshot.build_id,
            processes=SystemProcesses(),
            environment=settings.values,
            remote=SSHTransport(
                ssh,
                files("batocera_gow.host")
                .joinpath("parent_input_remote.py")
                .read_text(encoding="utf-8"),
            ),
            native=config,
        )
        with _cleanup_signals(), session:
            yield session
    finally:
        artifacts.close()
