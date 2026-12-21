"""Opt-in native image preparation and serial scenario ownership.

Importing this module resolves no settings and performs no Docker or SSH work.
Only an explicitly authorized caller may construct and prepare a native session.
"""

import base64
import json
import os
import re
import signal
import stat
import string
import tempfile
import time
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from types import FrameType, TracebackType
from typing import TYPE_CHECKING, NoReturn, Self

from batocera_gow.host.common import docker_command
from batocera_gow.host.development_consumers import local_bind_consumers
from batocera_gow.host.development_image import inspect_image_runtime
from batocera_gow.host.development_snapshot import (
    DevelopmentSnapshot,
    admit_image_runtime,
)
from batocera_gow.host.execution_context import qualify_host_context
from batocera_gow.host.integration_results import (
    PARENT_CASE_REPORT,
    SESSION_SCHEMA,
    RunContext,
    aggregate_status,
    failure_record,
    reduce_case,
    session_case_summary,
)
from batocera_gow.host.integration_retention import workflow_retention
from batocera_gow.host.native_artifacts import (
    Artifacts,
    read_private_artifact,
    retain_emergency_failure,
    retention_file_pin,
)
from batocera_gow.host.native_delivery import (
    ImageTransport,
    case_storage_phases,
    image_load_phases,
    local_evidence_admission,
    local_export_admission,
)
from batocera_gow.host.native_freshness import (
    MAX_IMAGE_BYTES,
    BuildSnapshot,
    DockerImages,
    LocalImages,
    admit_packaged_manifest,
)
from batocera_gow.host.native_image_archive import admit_producer_metadata
from batocera_gow.host.native_integration import (
    Coordinator,
    NativeCase,
    NativeConfig,
    SSHTransport,
    SystemClock,
    Transport,
    load_integrity,
    read_reproduction_record,
    sanitize,
)
from batocera_gow.host.native_local import local_target_identity
from batocera_gow.host.native_matrix import native_transport_complete, outcome_counts
from batocera_gow.host.native_remote import (
    ImageDeliveryError,
    NativeError,
    StorageAdmissionError,
    identity,
    image_identity,
    open_directory,
    record,
    sequence,
    text,
)
from batocera_gow.host.output_retention import evidence_directory
from batocera_gow.host.qualification_checks import (
    ParentInputChecks,
    SystemProcesses,
    bound_parent_root,
)
from batocera_gow.host.runtime_inputs import read_input
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.integration_cases import (
    MANIFEST_VERSION,
    RECEIVER_CASES,
    CaseDefinition,
    admit_manifest_case,
    get_case,
    resolve_selectors,
)
from batocera_gow.runtime.media_catalog import load_catalog
from batocera_gow.runtime.mounted_media import ContentRoots
from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

if TYPE_CHECKING:
    from batocera_gow.host.cleanup import WorkflowCleanup

_IMAGE_ID_LENGTH = 71
_CASE_ID_LENGTH = 96
_PRIVATE_DIRECTORY_MODE = 0o700
_PUBLIC_CASE_ID_ALPHABET = string.digits + string.ascii_lowercase + "-"
_MAX_ERRNO = 4095
_MAX_PARENT_RETENTION_ROOTS = 1024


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


def _preparation_error_summary(value: object) -> dict[str, object]:
    """Expose typed outcomes, never original messages or private encoded streams."""
    source = record(value) if isinstance(value, dict) else {}
    facts = record(source.get("facts")) if isinstance(source.get("facts"), dict) else {}
    nested = (
        record(facts.get("failure")) if isinstance(facts.get("failure"), dict) else {}
    )
    classes = {
        "NativeError",
        "ImageDeliveryError",
        "StorageAdmissionError",
        "ProcessBoundaryError",
        "OSError",
        "PermissionError",
        "FileNotFoundError",
        "BrokenPipeError",
        "BlockingIOError",
        "TimeoutExpired",
        "CalledProcessError",
        "ValueError",
        "JSONDecodeError",
        "RuntimeError",
        "InterruptedError",
        "KeyboardInterrupt",
        "SystemExit",
    }
    kind = source.get("class", nested.get("class"))
    result: dict[str, object] = {
        "class": kind if isinstance(kind, str) and kind in classes else "other"
    }
    operation = facts.get("operation", source.get("operation"))
    if isinstance(operation, str) and operation in {
        "save-compress-ssh-load",
        "ssh-load",
        "storage-admission",
        "observe-storage",
    }:
        result["operation"] = operation
    reason = facts.get("reason")
    if isinstance(reason, str) and reason in {
        "bytes-insufficient",
        "inodes-insufficient",
        "allowance-unknown",
        "memory-insufficient",
    }:
        result["reason"] = reason
    error_number = source.get("errno", nested.get("errno"))
    if type(error_number) is int and 1 <= error_number <= _MAX_ERRNO:
        result["errno"] = error_number
    return result


def _preparation_pipeline_summary(value: object) -> dict[str, object]:
    """Retain only numerical byte/exit facts and independently observed closures."""
    source = record(value) if isinstance(value, dict) else {}
    result: dict[str, object] = {}
    for key in (
        "raw_bytes",
        "wire_bytes",
        "wire_bytes_sent",
        "save_exit",
        "ssh_exit",
        "load_exit",
    ):
        observed = source.get(key)
        if type(observed) is int or (
            key.endswith("_exit") and key in source and observed is None
        ):
            result[key] = observed
    for key in (
        "stdin_eof",
        "stdin_closed",
        "stdout_eof",
        "stderr_eof",
        "stdout_truncated",
        "stderr_truncated",
        "save_stdout_eof",
        "save_stderr_eof",
        "ssh_stdout_eof",
        "ssh_stderr_eof",
        "save_stderr_truncated",
        "ssh_stdout_truncated",
        "ssh_stderr_truncated",
        "save_completed",
        "save_descendants_settled",
        "ssh_descendants_settled",
        "load_descendants_settled",
    ):
        if type(source.get(key)) is bool:
            result[key] = source[key]
    if isinstance(source.get("failure"), dict):
        result["failure"] = _preparation_error_summary(source["failure"])
    if isinstance(source.get("cleanup_failures"), list):
        result["cleanup_failed"] = bool(source["cleanup_failures"])
    if "cleanup_failure" in source:
        result["cleanup_failed"] = True
    return result


def _preparation_transfer_summary(transfer: Mapping[str, object]) -> dict[str, object]:
    """Allowlist allocation and cleanup facts without private ownership pins."""
    public_transfer: dict[str, object] = {}
    case_id = transfer.get("case_id")
    if (
        isinstance(case_id, str)
        and len(case_id) <= _CASE_ID_LENGTH
        and all(c in _PUBLIC_CASE_ID_ALPHABET for c in case_id)
    ):
        public_transfer["case_id"] = case_id
    for key in ("cleanup_complete", "state_cleanup_complete"):
        if type(transfer.get(key)) is bool:
            public_transfer[key] = transfer[key]
    public_transfer["allocation_observed"] = transfer.get("pin") is not None
    if transfer.get("pin") is None:
        public_transfer["pin"] = None
    if "cleanup_failure" in transfer:
        public_transfer["cleanup_failure"] = _preparation_error_summary(
            transfer["cleanup_failure"]
        )
    return public_transfer


def _preparation_summary(preparation: Mapping[str, object]) -> dict[str, object]:
    """Build the shareable envelope separately from the exact owner-only record."""
    status = preparation.get("status")
    result: dict[str, object] = {
        "schema": 1,
        "status": status
        if isinstance(status, str)
        and status in {"not-run", "preparing", "passed", "failed"}
        else "unknown",
        "private_evidence": "image-preparation-private.json",
    }
    image = preparation.get("image")
    if (
        isinstance(image, str)
        and image.startswith("sha256:")
        and len(image) == _IMAGE_ID_LENGTH
        and all(c in "0123456789abcdef" for c in image[7:])
    ):
        result["image"] = image
    if type(preparation.get("reused")) is bool:
        result["reused"] = preparation["reused"]
    result["storage"] = {
        scope: "admitted" if isinstance(preparation.get(key), dict) else "not-observed"
        for scope, key in (
            ("local", "local_storage"),
            ("remote", "remote_storage"),
            ("export", "local_export_storage"),
        )
    }
    if isinstance(preparation.get("transfer"), dict):
        result["transfer"] = _preparation_transfer_summary(
            record(preparation["transfer"])
        )
    pipeline = (
        record(preparation["pipeline"])
        if isinstance(preparation.get("pipeline"), dict)
        else {}
    )
    original = (
        record(preparation["original_failure"])
        if isinstance(preparation.get("original_failure"), dict)
        else {}
    )
    failed = (
        record(original["facts"]) if isinstance(original.get("facts"), dict) else {}
    )
    local = pipeline.get("local_pipeline", failed)
    remote = pipeline.get("pipeline", failed.get("remote_failure"))
    if local or remote:
        result["pipeline"] = {
            "local": _preparation_pipeline_summary(local),
            "remote": _preparation_pipeline_summary(remote),
        }
    for key in ("original_failure", "finalization_failure"):
        if key in preparation:
            result[key] = _preparation_error_summary(preparation[key])
    return result


class NativeSession:
    """Own one prepared image and independent serial case coordinators."""

    def __init__(  # noqa: PLR0913 - preparation borrows distinct owners.
        self,
        snapshot: BuildSnapshot,
        config: NativeConfig,
        transport: Transport,
        images: LocalImages,
        artifacts: Artifacts,
        *,
        workflow_cleanup: "WorkflowCleanup | None" = None,
    ) -> None:
        """Borrow explicit build/transport boundaries and own only session evidence."""
        if snapshot.image != config.image:
            message = "Native configuration differs from verified image"
            raise NativeError(message)
        if (
            getattr(transport, "target_kind", None) != config.target_kind
            or getattr(transport, "target", None) != config.target
            or getattr(transport, "target_identity", None) != config.target_identity
        ):
            message = "Native transport differs from the explicit target boundary"
            raise NativeError(message)
        if config.target_kind == "local":
            # No file is opened here; the privileged helper creates this exclusively.
            prefix = "/tmp/gow-native-"  # noqa: S108
            pattern = re.escape(prefix) + r"[a-f0-9]{32}"
            if (
                config.local_namespace is not None
                or re.fullmatch(pattern, config.host_root) is None
            ):
                message = "A fresh local execution requires a new exact namespace"
                raise NativeError(message)
            namespace: dict[str, object] = {
                "root": config.host_root,
                "run_id": config.host_root.removeprefix(prefix),
                "owner_token": uuid.uuid4().hex + uuid.uuid4().hex,
                "image": config.image,
                "build_id": config.build_id,
                "target_identity": dict(config.target_identity or {}),
                "pin": None,
            }
            config = replace(config, local_namespace=namespace)
        self.snapshot: BuildSnapshot = snapshot
        self.config: NativeConfig = config
        self.transport: Transport = transport
        self.images: LocalImages = images
        self.workflow_cleanup = workflow_cleanup
        self._definitions = (
            resolve_selectors(config.selectors) if config.selectors else ()
        )
        self._applicable = {
            definition.id: definition
            for definition in self._definitions
            if definition.applicable(config.image_selection)
        }
        self._retention_started = False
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
            debug=config.debug,
        )
        self.reports: dict[str, dict[str, object]] = {}
        self.report_evidence: dict[str, object] = {}
        self.preparation: dict[str, object] = {"status": "not-run"}
        self.session_required: bool = True
        self.blocked: str | None = None
        self.retain_reservation: bool = False
        self.prepared: bool = False
        self.running: bool = False
        self.reservation: tuple[Coordinator, NativeCase] | None = None
        self.development: DevelopmentSnapshot | None = None
        self.development_workspace: Path | None = None
        self.development_workspace_pin: list[int] | None = None
        self.emergency_contexts: list[Path] = []
        self.remote_development_started = False
        self.psx_selections: dict[str, dict[str, object]] = {}
        self.final_report: dict[str, object] | None = None
        self.finalization_started = False
        self.invocation_deadline = time.monotonic() + config.budgets.invocation
        self.local_namespace_started = False
        self.local_namespace_removed = False
        self.context = RunContext(
            artifacts,
            {
                "run_id": artifacts.path.name,
                "case_directories": [],
                "image": config.image,
                "build_id": config.build_id,
                "selection": config.image_selection.record(),
                "selectors": list(config.selectors),
                "inventory": [
                    case.record(config.image_selection) for case in self._definitions
                ],
                "target": config.target,
                "target_kind": config.target_kind,
                "target_identity": (
                    dict(config.target_identity)
                    if config.target_identity is not None
                    else None
                ),
                "local_namespace": config.local_namespace,
                "artifact_directory": str(artifacts.path),
                "host_root": config.host_root,
                "configuration": config.context_record(),
                "mode": config.execution_mode,
            },
        )

    def __enter__(self) -> Self:
        """Prepare once and unwind all owned resources if setup cannot yield."""
        try:
            self.prepare()
        except BaseException as error:
            self.preparation["status"] = "failed"
            self.preparation.setdefault(
                "original_failure",
                {
                    "class": type(error).__name__,
                    "message": str(error),
                    "facts": error.facts
                    if isinstance(error, (ImageDeliveryError, StorageAdmissionError))
                    else {},
                },
            )
            try:
                self._finish_after_error(error)
            finally:
                self.context.close()
            raise
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Finalize aggregate evidence and the owned reservation."""
        try:
            if error is None:
                self.finish()
            else:
                self._finish_after_error(error)
        finally:
            self.context.close()

    def _finish_after_error(self, original: BaseException) -> None:
        """Keep the primary failure when final publication or cleanup also fails."""
        try:
            self.context.failed("foreground", original)
        except (NativeError, OSError, ValueError, TypeError) as secondary:
            original.add_note(
                "Foreground failure publication also failed: " + str(secondary),
            )
            try:
                retained = retain_emergency_failure(
                    primary_failure=failure_record("foreground", original),
                    publication_failure=failure_record("publication", secondary),
                    original_run=self.artifacts.path,
                    last_context=self.context.state,
                    preparation=self.preparation,
                )
                self.emergency_contexts.append(retained)
                original.add_note(
                    "Independent private failure record: " + str(retained)
                )
            except (NativeError, OSError, ValueError, TypeError) as error:
                original.add_note(
                    "Independent private failure publication also failed: "
                    + str(error),
                )
        try:
            self.finish()
        # The caller re-raises the primary after both failures have been retained.
        except BaseException as secondary:  # noqa: BLE001
            self.preparation["finalization_failure"] = failure_record(
                "finalize",
                secondary,
            )
            original.add_note("Native finalization also failed: " + str(secondary))
            try:
                retained = retain_emergency_failure(
                    primary_failure=failure_record("foreground", original),
                    publication_failure=failure_record("publication", secondary),
                    original_run=self.artifacts.path,
                    last_context=self.context.state,
                    preparation=self.preparation,
                )
                self.emergency_contexts.append(retained)
                original.add_note(
                    "Independent private failure record: " + str(retained)
                )
            except (NativeError, OSError, ValueError, TypeError) as error:
                original.add_note(
                    "Independent private failure publication also failed: "
                    + str(error),
                )

    def _remove_owned_state(
        self,
        coordinator: Coordinator,
        case: NativeCase,
        *,
        require_unentered: bool = False,
    ) -> None:
        """Require explicit removal, optionally guarded against a late image stream."""
        if not case.pin:
            message = "Native allocation response is unresolved; retain owned state"
            raise NativeError(message)
        result = coordinator.call(
            "image_remove_state",
            time.monotonic() + self.config.budgets.cleanup,
            case,
            startup_resolved=True,
            **({"require_unentered": True} if require_unentered else {}),
        )
        if result.get("removed") is not True:
            message = "Native owned-state cleanup unresolved"
            raise NativeError(message)

    @staticmethod
    def _preparation_case(coordinator: Coordinator, name: str) -> NativeCase:
        """Allocate preparation ownership without constructing a frontend runner."""
        return NativeCase(
            name=name,
            case_id=coordinator.run_id + "-" + name,
            token=uuid.uuid4().hex + uuid.uuid4().hex,
            payload={},
            runner={},
        )

    def _storage_phases(self, *, loading: bool) -> dict[str, object]:
        """Reserve state/log/collection coexistence and bounded load expansion."""
        if loading:
            return image_load_phases(
                byte_limit=self.config.image_byte_limit,
                entry_limit=max(262144, len(self.config.inventory) * 2),
            )
        return case_storage_phases()

    def _retain_receiver_receipt(
        self,
        *,
        coordinator: Coordinator,
        transfer: NativeCase,
        evidence: dict[str, object],
        original: BaseException,
    ) -> None:
        """Recover diagnostic facts before removal, independently of its authority."""
        try:
            self.context.failed("image_stream", original)
            result = coordinator.call(
                "image_remove_state",
                time.monotonic() + self.config.budgets.cleanup,
                transfer,
                receipt_only=True,
            )
            if len(result) == 1 and result.get("entered") is False:
                evidence["receiver_not_entered"] = True
                return
            receiver = record(result.get("receiver"))
            evidence["receiver_receipt"] = result
            self.context.state["image_transfer_receiver_receipt"] = {
                "case_id": transfer.case_id,
                "pin": transfer.pin,
                "receipt": result,
            }
            self.context.commit()
            if result.get("settled") is True and receiver:
                return
            self.blocked = "Native image receiver settlement unresolved"
        except (NativeError, OSError, ValueError) as error:
            evidence["receiver_receipt_failure"] = failure_record(
                "recover-image-stream-receipt", error
            )
            if "receiver_receipt" in evidence:
                evidence["receiver_receipt_unpublished"] = True
                self.blocked = "Native image receiver receipt publication unresolved"
            else:
                self.blocked = "Native image receiver receipt observation unresolved"
        evidence["receiver_receipt_unresolved"] = True
        self.retain_reservation = True

    def _transfer_image(
        self, coordinator: Coordinator, expected: dict[str, object]
    ) -> None:
        """Own one continuous bounded save/compress/SSH-load and its settlement."""
        if not isinstance(self.transport, ImageTransport):
            message = "Configured transport has no maintained continuous image delivery"
            raise NativeError(message)
        transfer = self._preparation_case(coordinator, "image-transfer")
        transfer_evidence: dict[str, object] = {
            "case_id": transfer.case_id,
            "pin": None,
            "cleanup_complete": False,
        }
        self.artifacts.put(
            "image-transfer-owner-private.json",
            json.dumps(coordinator.base("image_allocate", transfer)).encode("utf-8")
            + b"\n",
        )
        self.preparation.update(status="preparing", transfer=transfer_evidence)
        deadline = time.monotonic() + 900
        attempted = False
        primary: BaseException | None = None
        try:
            if isinstance(self.images, DockerImages):
                self.preparation["local_export_storage"] = local_export_admission(
                    command=self.images.command,
                    path=self.artifacts.path,
                    byte_limit=self.config.image_byte_limit,
                )
            phases = self._storage_phases(loading=True)
            self.preparation["remote_storage"] = coordinator.call(
                "image_capacity", deadline, storage_phases=phases
            )
            attempted = True
            allocation = coordinator.call("image_allocate", deadline, transfer)
            transfer.pin = record(allocation.get("pin"))
            transfer_evidence["pin"] = transfer.pin
            request = coordinator.base("image_stream", transfer)
            request.update(image_identity=expected, storage_phases=phases)
            loaded = self._stream_transfer(
                request=request,
                deadline=deadline,
                coordinator=coordinator,
                transfer=transfer,
                evidence=transfer_evidence,
            )
            self.preparation["pipeline"] = loaded
            self._admit_loaded(
                coordinator=coordinator,
                loaded=loaded,
                expected=expected,
                deadline=deadline,
            )
            self.preparation.update(
                status="passed", image=self.snapshot.image, reused=False
            )
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            primary = error
            self.preparation.update(
                status="failed",
                original_failure={
                    "class": type(error).__name__,
                    "message": str(error),
                    "facts": error.facts
                    if isinstance(error, (ImageDeliveryError, StorageAdmissionError))
                    else {},
                },
            )
            if isinstance(error, ImageDeliveryError) and error.facts.get(
                "cleanup_failures"
            ):
                self.retain_reservation = True
                self.blocked = "Native image process cleanup unresolved"
            raise
        finally:
            if attempted and not self.retain_reservation:
                try:
                    self._remove_owned_state(
                        coordinator=coordinator,
                        case=transfer,
                        require_unentered=(
                            transfer_evidence.get("receiver_not_entered") is True
                        ),
                    )
                    transfer_evidence["state_cleanup_complete"] = True
                    transfer_evidence["cleanup_complete"] = not self.retain_reservation
                except (NativeError, OSError, ValueError) as error:
                    transfer_evidence["cleanup_failure"] = {
                        "class": type(error).__name__,
                        "message": str(error),
                    }
                    self.retain_reservation = True
                    self.blocked = "Native image transfer cleanup unresolved"
                    self.preparation["status"] = "failed"
                    if primary is None:
                        raise NativeError(self.blocked) from error

    def _stream_transfer(
        self,
        *,
        request: dict[str, object],
        deadline: float,
        coordinator: Coordinator,
        transfer: NativeCase,
        evidence: dict[str, object],
    ) -> dict[str, object]:
        """Use the maintained capability within the unchanged absolute deadline."""
        if not isinstance(self.transport, ImageTransport):
            message = "Configured transport has no maintained continuous image delivery"
            raise NativeError(message)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "Native image transfer deadline expired"
            raise NativeError(message)
        try:
            return self.transport.stream_image(self.images, request, remaining)
        except (NativeError, OSError, ValueError) as error:
            if not (
                isinstance(error, ImageDeliveryError)
                and (
                    "remote_failure" in error.facts
                    or "remote_storage_failure" in error.facts
                )
            ):
                self._retain_receiver_receipt(
                    coordinator=coordinator,
                    transfer=transfer,
                    evidence=evidence,
                    original=error,
                )
            raise

    def _admit_loaded(
        self,
        coordinator: Coordinator,
        loaded: Mapping[str, object],
        expected: dict[str, object],
        deadline: float,
    ) -> None:
        """Recheck session discovery, time and exact identity before promotion."""
        if self.session_required:
            coordinator.discover(time.monotonic() + self.config.budgets.call, None)
        if time.monotonic() >= deadline:
            message = "Native image transfer deadline expired"
            raise NativeError(message)
        if (
            loaded.get("image") != self.snapshot.image
            or loaded.get("identity") != expected
        ):
            message = "Loaded native image configuration or ordered layers mismatch"
            raise NativeError(message)

    def _stage_development(self) -> None:
        """Compare the selected image and freeze one source set before upload."""
        if self.config.execution_mode != "development":
            return
        if not isinstance(self.images, DockerImages):
            message = "Development admission requires the selected actual Docker image"
            raise NativeError(message)
        selection = self.config.image_selection
        cases = list(self._applicable)
        self.context.entered(
            "stage-development",
            stage="preparation",
            case_id=None,
            facts={},
        )
        installed = inspect_image_runtime(
            command=self.images.command,
            image=self.config.image,
            root=self.config.project_root,
            destination=self.artifacts.path / "image-compatibility",
            selection=selection,
            cases=cases,
        )
        compatibility = admit_image_runtime(
            root=self.config.project_root,
            installed=installed,
            selection=selection,
            cases=cases,
        )
        self.development_workspace = Path(
            tempfile.mkdtemp(prefix="gow-development-", dir="/tmp")
        )
        self.development_workspace_pin = identity(self.development_workspace.lstat())
        self.context.state["development_workspace"] = {
            "path": str(self.development_workspace),
            "schema": 1,
            "host_identity": local_target_identity(),
            "mode": 0o700,
            "pin": self.development_workspace_pin,
        }
        self.context.commit()
        self.development = DevelopmentSnapshot.create(
            root=self.config.project_root,
            parent=self.development_workspace,
            selection=selection,
            image=self.config.image,
            build_id=self.config.build_id,
            compatibility=compatibility,
        )
        self.context.state["development"] = {
            **self.development.record(),
            "pin": identity(self.development.path.lstat()),
        }
        self.context.commit()
        self.artifacts.put(
            "development-snapshot.json",
            read_input(self.development.path / "runtime/.development-snapshot.json"),
        )
        self.context.completed("stage-development", facts=self.development.record())

    def _upload_development(
        self,
        coordinator: Coordinator,
        reservation: NativeCase,
    ) -> None:
        """Upload/freeze the coherent set before allocating any consuming case."""
        snapshot = self.development
        if snapshot is None:
            return
        self.remote_development_started = True
        result = coordinator.call(
            "image_development_begin",
            time.monotonic() + self.config.budgets.call,
            reservation,
            snapshot_id=snapshot.identifier,
        )
        remote = str(
            Path(self.config.host_root)
            / "test-runs"
            / reservation.case_id
            / ".native-control"
            / ("development-" + snapshot.identifier)
            / "runtime"
        )
        if (
            result.get("path") != remote
            or result.get("snapshot") != snapshot.identifier
        ):
            message = "Target source allocation differs from owned reservation"
            raise NativeError(message)
        files: list[str] = []
        batch: list[dict[str, object]] = []
        batch_bytes = 0
        for path in sorted((snapshot.path / "runtime").rglob("*")):
            if not path.is_file():
                continue
            name = path.relative_to(snapshot.path / "runtime").as_posix()
            data = read_input(path)
            if batch and batch_bytes + len(data) > 512 * 1024:
                coordinator.call(
                    "image_development_put",
                    time.monotonic() + self.config.budgets.call,
                    reservation,
                    snapshot_id=snapshot.identifier,
                    files=batch,
                )
                batch = []
                batch_bytes = 0
            batch.append(
                {
                    "name": name,
                    "content": base64.b64encode(data).decode("ascii"),
                    "executable": bool(path.stat().st_mode & 0o111),
                }
            )
            batch_bytes += len(data)
            files.append(name)
        if batch:
            coordinator.call(
                "image_development_put",
                time.monotonic() + self.config.budgets.call,
                reservation,
                snapshot_id=snapshot.identifier,
                files=batch,
            )
        frozen = coordinator.call(
            "image_development_freeze",
            time.monotonic() + self.config.budgets.call,
            reservation,
            snapshot_id=snapshot.identifier,
            files=files,
        )
        if (
            frozen.get("frozen") is not True
            or frozen.get("path") != remote
            or frozen.get("files") != len(files)
        ):
            message = "Target development upload is incomplete"
            raise NativeError(message)
        self.config = replace(
            self.config,
            development_snapshot=snapshot.identifier,
            development_mounts=tuple(snapshot.mounts(remote)),
        )
        coordinator.config = self.config
        self.parent_input = replace(self.parent_input, native=self.config)
        self.context.state["configuration"] = self.config.context_record()
        self.context.state["development"] = {
            **record(self.context.state["development"]),
            "remote_runtime": remote,
            "frozen": True,
        }
        self.context.commit()

    def _allocate_local_namespace(self, coordinator: Coordinator) -> None:
        if self.config.target_kind != "local":
            return
        self.local_namespace_started = True
        self.retain_reservation = True
        try:
            coordinator.call(
                "image_local_root_create",
                time.monotonic() + self.config.budgets.call,
            )
        finally:
            # The coordinator adopts the actual reply before any writer/deadline.
            self.config = coordinator.config
            namespace = self.config.local_namespace
            if namespace is not None and isinstance(namespace.get("pin"), dict):
                self.retain_reservation = False
        self.context.commit()

    def _resident_image_status(
        self, status: dict[str, object], expected: dict[str, object]
    ) -> bool:
        """Admit producer metadata only when exact resident reuse is unavailable."""
        present = status.get("present")
        if not isinstance(present, bool):
            message = "Target image availability is unknown"
            raise NativeError(message)
        if self.config.execution_mode == "development" and not present:
            message = (
                "Development execution requires the compatible resident image; "
                "no implicit delivery"
            )
            raise NativeError(message)
        if not present:
            self._admit_producer_metadata(expected)
        return present

    def _retention_pass(self) -> list[dict[str, object]]:
        """Use the current invocation's grant, never an old context's permission."""
        return workflow_retention(
            artifacts=self.artifacts,
            project_root=self.snapshot.root,
            environment=os.environ,
            request=self.transport.request,
            target=self.config.target,
            target_kind=self.config.target_kind,
            host_root=self.config.host_root,
            references=(
                self.workflow_cleanup.output.references
                if self.workflow_cleanup is not None
                else None
            ),
        )

    def _admit_producer_metadata(self, expected: dict[str, object]) -> None:
        """Require durable producer facts only before an absent-image stream."""
        selected = self.snapshot.runtime.parent
        producer = record(
            json.loads((selected / "build-manifest.json").read_text(encoding="utf-8"))
        )
        if (
            producer.get("image_id") != self.snapshot.image
            or producer.get("build_id") != self.snapshot.build_id
        ):
            message = "Absent-image producer evidence is unavailable or changed"
            raise NativeError(message)
        projection = admit_producer_metadata(
            build=producer,
            stock=record(
                json.loads(
                    (selected / "stock-manifest.json").read_text(encoding="utf-8")
                )
            ),
            expected_layers=[
                text(layer) for layer in sequence(record(expected["RootFS"])["Layers"])
            ],
        )
        self.preparation["producer_metadata"] = projection
        if projection["archive_bytes_upper"] > self.config.image_byte_limit:
            message = "Known producer archive exceeds selected image byte envelope"
            raise NativeError(message)

    def _inspect_selected_image(self) -> dict[str, object]:
        """Admit the exact local image before retention or target allocation."""
        self.context.entered(
            "admit-local-image", stage="preparation", case_id=None, facts={}
        )
        if self._definitions and not self._applicable:
            message = "No applicable integration cases for the selected image"
            raise NativeError(message)
        expected = image_identity(self.images.inspect(self.snapshot.image))
        if expected["Id"] != self.snapshot.image:
            message = "Local Docker inspection differs from selected immutable image"
            raise NativeError(message)
        if self._applicable and self.config.execution_mode == "packaged":
            labels = record(expected["Config"]).get("Labels")
            admit_packaged_manifest(
                labels if isinstance(labels, dict) else {},
                self._applicable.values(),
            )
        self.context.completed("admit-local-image")
        return expected

    def _retain_workflow_output(self) -> None:
        if self.workflow_cleanup is not None:
            self.context.entered(
                operation="retain-local-build-output",
                stage="preparation",
                case_id=None,
                facts={},
            )
            retained = self.workflow_cleanup.retire_output()
            self.preparation["local_build_retention"] = retained["status"]
            self.context.completed("retain-local-build-output")
        self._retention_started = True
        self._retention_pass()

    def _admit_target_capacity(
        self, coordinator: Coordinator, *, present: bool
    ) -> dict[str, object]:
        """Re-measure real storage after opt-in cleanup, never credit image size."""
        phases = self._storage_phases(loading=not present)
        try:
            return coordinator.call(
                "image_capacity",
                time.monotonic() + self.config.budgets.call,
                storage_phases=phases,
            )
        except StorageAdmissionError as error:
            cleanup = self.workflow_cleanup
            if (
                present
                or cleanup is None
                or cleanup.upload_api_socket is None
                or error.facts.get("image_store_pressure") is not True
            ):
                raise
            self.preparation["remote_storage_before_retirement"] = failure_record(
                "image-capacity-before-retirement", error
            )
            self.context.entered(
                operation="retire-obsolete-images",
                stage="preparation",
                case_id=None,
                facts={},
            )
            self.preparation["remote_image_retirement"] = cleanup.retire_upload_images(
                target=self.config.target,
                host_root=self.config.host_root,
                exchange=self.transport.request,
                preflight=coordinator.preflight,
                artifacts=self.artifacts,
            )
            self.context.completed("retire-obsolete-images")
        return coordinator.call(
            "image_capacity",
            time.monotonic() + self.config.budgets.call,
            storage_phases=phases,
        )

    def prepare(self, *, session_required: bool | None = None) -> None:
        """Prepare image/state alone, or additionally require real session services."""
        if self.finalization_started:
            message = "A finalized foreground session cannot prepare again"
            raise NativeError(message)
        if session_required is None:
            session_required = self.config.session_required
        if session_required and not self.config.session_required:
            message = "Image-only configuration cannot authorize a session"
            raise NativeError(message)
        if self.prepared:
            if session_required and not self.session_required:
                message = "Device-free preparation cannot authorize session execution"
                raise NativeError(message)
            return
        self.session_required = session_required
        expected = self._inspect_selected_image()
        self.context.entered(
            "qualify-host-context",
            stage="preparation",
            case_id=None,
            facts={},
        )
        qualified = qualify_host_context(cwd=Path.cwd(), environment=os.environ)
        self.artifacts.put(
            "host-execution-context.json",
            json.dumps(qualified, sort_keys=True).encode() + b"\n",
        )
        self.context.completed("qualify-host-context", facts=qualified)
        coordinator = Coordinator(
            self.config,
            self.transport,
            SystemClock(),
            self.artifacts,
            uuid.uuid4().hex,
        )
        coordinator.invocation_deadline = self.invocation_deadline
        coordinator.context = self.context
        self._allocate_local_namespace(coordinator)
        preflight = coordinator.call(
            "preflight" if session_required else "image_preflight",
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
        if session_required:
            coordinator.wolf_id = text(preflight.get("wolf_id"))
            coordinator.discover(time.monotonic() + self.config.budgets.call, None)
        status = coordinator.call(
            "image_status",
            time.monotonic() + self.config.budgets.call,
            image_identity=expected,
        )
        present = self._resident_image_status(status, expected)
        if present and (
            status.get("image") != self.snapshot.image
            or status.get("identity") != expected
        ):
            message = "Remote image identity mismatch"
            raise NativeError(message)
        self._retain_workflow_output()
        self.preparation["local_storage"] = local_evidence_admission(
            self.artifacts.path
        )
        self._stage_development()
        self.preparation["remote_storage"] = self._admit_target_capacity(
            coordinator, present=present
        )
        reservation = self._preparation_case(coordinator, "image-reservation")
        reservation.case_id = "native-session-reservation"
        self.reservation = (coordinator, reservation)
        self.artifacts.put(
            "image-reservation-owner-private.json",
            json.dumps(coordinator.base("image_allocate", reservation)).encode("utf-8")
            + b"\n",
        )
        allocated = coordinator.call(
            "image_allocate", time.monotonic() + self.config.budgets.call, reservation
        )
        reservation.pin = record(allocated.get("pin"))
        if present:
            self.preparation |= {
                "status": "passed",
                "image": self.snapshot.image,
                "reused": True,
            }
            self._upload_development(coordinator, reservation)
            self.prepared = True
            return
        self._transfer_image(coordinator, expected)

        self.prepared = True

    def _run_coordinator_case(
        self,
        definition: CaseDefinition,
    ) -> dict[str, object]:
        name = definition.id
        private_selection = self.config.case_selections.get(
            definition.id,
            self.config.selection,
        )
        if (
            definition.legacy_name in ("psx-duckstation", "psx-duckstation-vulkan")
            and private_selection is None
        ):
            private_selection = next(
                (
                    selected
                    for identifier, selected in self.config.case_selections.items()
                    if get_case(identifier).legacy_name
                    in ("psx-duckstation", "psx-duckstation-vulkan")
                ),
                next(iter(self.psx_selections.values()), None),
            )
        device_free = definition.adapter == "device-free-system"
        config = replace(
            self.config,
            selectors=(name,),
            selection=None if device_free else private_selection,
            case_selections={} if device_free else self.config.case_selections,
            qualified_inputs={} if device_free else self.config.qualified_inputs,
            replay_origins={} if device_free else self.config.replay_origins,
            session_required=not device_free,
        )
        run_id = uuid.uuid4().hex
        self.context.entered(
            "case",
            stage="preparation",
            case_id=name,
            facts={"artifact_directory": run_id},
        )
        directories = sequence(self.context.state.get("case_directories", []))
        directories.append(run_id)
        self.context.state["case_directories"] = directories
        self.context.commit()
        report: dict[str, object]
        with Artifacts(
            self.artifacts.path,
            run_id,
            parent=self.artifacts,
            case_id=name,
        ) as owned:
            self.running = True
            try:
                coordinator = Coordinator(
                    config=config,
                    transport=self.transport,
                    clock=SystemClock(),
                    artifacts=owned,
                    run_id=run_id,
                )
                coordinator.invocation_deadline = self.invocation_deadline
                coordinator.retention_snapshot = (
                    record(self.context.state["retention_snapshot"])
                    if isinstance(self.context.state.get("retention_snapshot"), dict)
                    else None
                )
                report = coordinator.run()
                if report.get("cleanup_complete") is not True:
                    self.retain_reservation = True
                    self.blocked = "Native cleanup or isolation barrier unresolved"
                elif report.get("interruption"):
                    self.blocked = "Native control interrupted after cleanup"
                self._record_case_publication(owned=owned, name=name, report=report)
                try:
                    self._retain_psx_selection(
                        identifier=definition.id,
                        report=report,
                        directory=owned.path,
                    )
                except (NativeError, OSError, ValueError) as error:
                    self.blocked = (
                        "Selected media evidence is inconsistent or unavailable"
                    )
                    try:
                        self.context.failed("retain-selected-media", error)
                    except (NativeError, OSError, ValueError) as secondary:
                        error.add_note(
                            "Selection failure checkpoint also failed: "
                            + str(secondary),
                        )
                    report = {
                        **report,
                        "status": "failed",
                        "acceptance_complete": False,
                        "full_regression_gate": False,
                        "evidence_complete": False,
                        "selection_failure": failure_record(
                            "retain-selected-media",
                            error,
                        ),
                    }
            except (NativeError, OSError, ValueError, InterruptedError) as error:
                self.blocked = "Native case settlement is unknown"
                self.context.failed("case", error)
                report = {
                    "status": "failed",
                    "cleanup_complete": False,
                    "evidence_complete": False,
                    "cases": [
                        {
                            "case_id": name,
                            "name": name,
                            "status": "failed",
                            "behavior": "failed",
                            "diagnostics": "failed",
                            "cleanup": {"status": "incomplete"},
                            "original_failure": failure_record("case", error),
                            "artifact_directory": run_id,
                        }
                    ],
                }
            finally:
                self.running = False
        self.context.completed("case")
        return report

    def _require_prepared_cases(self, definitions: Sequence[CaseDefinition]) -> None:
        """Refuse applicable cases outside the prepared scope and service route."""
        for definition in definitions:
            if not definition.applicable(self.config.image_selection):
                continue
            if not self.session_required and definition.adapter != "device-free-system":
                message = "Device-free preparation requires an explicit system adapter"
                raise NativeError(message)
            if definition.id not in self._applicable:
                message = (
                    "Integration case was not selected for preparation: "
                    + definition.id
                )
                raise NativeError(message)

    def run(self, *selectors: str) -> dict[str, object]:
        """Run a stable selector union through canonical per-case ownership."""
        definitions = resolve_selectors(selectors)
        if (
            self.finalization_started
            or not self.prepared
            or self.running
            or self.blocked
        ):
            raise NativeError(self.blocked or "Native session is not ready")
        self._require_prepared_cases(definitions)
        selected_ids = (*self.reports, *(definition.id for definition in definitions))
        if self.config.budgets.invocation < self.config.minimum_invocation_seconds(
            selected_ids
        ):
            msg = "Foreground invocation limit cannot fit selected serial work"
            raise NativeError(msg)
        if any(definition.id in self.reports for definition in definitions):
            msg = "A foreground session never retries a completed case"
            raise NativeError(msg)
        self.context.state["selectors"] = [
            *(
                sequence(self.context.state.get("selectors", []))
                if self.reports
                else []
            ),
            *selectors,
        ]
        self.context.state["inventory"] = [
            case.record(self.config.image_selection)
            for case in resolve_selectors(
                tuple(text(item) for item in sequence(self.context.state["selectors"]))
            )
        ]
        self.context.commit()
        selected_rows: list[dict[str, object]] = []
        for definition in definitions:
            name = definition.id
            if name in self.reports:
                msg = "A foreground session never retries a completed case"
                raise NativeError(msg)
            if not definition.applicable(self.config.image_selection):
                report: dict[str, object] = {
                    "status": "inapplicable",
                    "cases": [
                        {"case_id": name, "name": name, "status": "inapplicable"}
                    ],
                    "cleanup_complete": True,
                    "evidence_complete": True,
                }
            elif self.blocked:
                report = {
                    "status": "not-run",
                    "cases": [{"case_id": name, "name": name, "status": "not-run"}],
                    "cleanup_complete": False,
                    "evidence_complete": False,
                }
            elif definition.adapter == "parent-input":
                report = self._run_parent_input(name)
            else:
                report = self._run_coordinator_case(definition)
            self.reports[name] = report
            selected_rows.extend(
                record(row) for row in sequence(report.get("cases", []))
            )
            self._retention_pass()
        return {
            **self._summaries(selected_rows),
            "schema": 3,
            "manifest_version": MANIFEST_VERSION,
            "status": aggregate_status(selected_rows),
            "cases": selected_rows,
            "image": self.snapshot.image,
            "build_id": self.snapshot.build_id,
            "cleanup_complete": all(
                report.get("cleanup_complete") is True
                for report in self.reports.values()
            ),
            "evidence_complete": all(
                report.get("evidence_complete") is True
                for report in self.reports.values()
            ),
            "acceptance_complete": aggregate_status(selected_rows) == "passed",
        }

    @staticmethod
    def _admit_parent_startup(
        *,
        owned: Artifacts,
        definition: CaseDefinition,
        selection: ImageSelection,
        diagnostics: list[dict[str, object]],
        reached: list[str],
    ) -> bool:
        candidates = sorted((owned.path / "cases").rglob("candidate.json"))
        if not candidates:
            return False
        try:
            manifest_bytes = read_private_artifact(
                candidates[0].parent / "stock-evidence/integration-manifest.json",
            )
            owned.put("integration-manifest.json", manifest_bytes)
            admit_manifest_case(
                record(json.loads(manifest_bytes)),
                definition,
                selection,
            )
            reached.append("startup")
        except (NativeError, OSError, ValueError) as error:
            diagnostics.append(failure_record("admit-installed-parent", error))
        return True

    def _remember_parent_root(self, pin: dict[str, object]) -> None:
        """Retain the bound original capability before reducing its result."""
        pins = sequence(self.context.state.get("retention_parent_roots", []))
        if len(pins) >= _MAX_PARENT_RETENTION_ROOTS:
            message = "Original parent resource inventory exceeds its bound"
            raise NativeError(message)
        pins.append(pin)
        self.context.state["retention_parent_roots"] = pins
        self.context.commit()

    def _run_parent_input(self, identifier: str) -> dict[str, object]:
        """Bind one real installed parent body to the common retained contract."""
        definition = get_case(identifier)
        selection = self.config.image_selection
        if not definition.applicable(selection):
            msg = "Parent-input requires stock LabWC"
            raise NativeError(msg)
        run_id = uuid.uuid4().hex
        parent_cases = sequence(self.context.state.get("parent_case_directories", []))
        parent_cases.append(run_id)
        self.context.state["parent_case_directories"] = parent_cases
        self.context.commit()
        self.context.entered(
            "case",
            stage="preparation",
            case_id=identifier,
            facts={"artifact_directory": run_id},
        )
        with Artifacts(
            self.artifacts.path, run_id, parent=self.artifacts, case_id=identifier
        ) as owned:
            captured = {
                "schema": 1,
                "case_id": identifier,
                "contract_version": definition.contract_version,
                "declaration": definition.record(selection),
                "image": self.config.image,
                "build_id": self.config.build_id,
                "mode": self.config.execution_mode,
                "development_snapshot": self.config.development_snapshot,
                "selection": selection.record(),
                "debug": self.config.debug,
            }
            owned.put(
                "case-context.json",
                json.dumps(captured, sort_keys=True).encode() + b"\n",
            )
            self.running = True
            diagnostics: list[dict[str, object]] = []
            original: dict[str, object]
            try:
                checks = replace(
                    self.parent_input,
                    required_cases=(definition.legacy_name,),
                    host_deadline=self.invocation_deadline,
                )
                original = checks.run(owned)
                if (
                    self.config.target_kind == "ssh"
                    and original.get("cleanup_complete") is True
                ):
                    self._remember_parent_root(
                        bound_parent_root(
                            owned.path,
                            owned.published_binding("parent-input-report.json"),
                        )
                    )
            except (NativeError, OSError, ValueError, InterruptedError) as error:
                original = {
                    "status": "failed",
                    "cleanup_complete": False,
                    "evidence_complete": False,
                    "failure": failure_record("parent-input", error),
                }
                self.context.failed("case", error)
            finally:
                self.running = False
            if original.get("cleanup_complete") is not True:
                self.retain_reservation = True
                self.blocked = "Parent-input cleanup unresolved"
            reached = ["preparation"]
            child_candidate_present = self._admit_parent_startup(
                owned=owned,
                definition=definition,
                selection=selection,
                diagnostics=diagnostics,
                reached=reached,
            )
            if (owned.path / "parent-input.xml").is_file():
                reached.append("scenario")
            if original.get("cleanup_complete") is True:
                reached.append("cleanup")
            owned.put(
                "case-observations.json",
                json.dumps(
                    {
                        "schema": 1,
                        "case_id": identifier,
                        "configuration": self.config.context_record(),
                    },
                    sort_keys=True,
                ).encode()
                + b"\n",
            )
            files = {
                name: name
                for name in (
                    "case-context.json",
                    "integration-manifest.json",
                    "case-observations.json",
                    "parent-input-report.json",
                )
                if (owned.path / name).is_file()
            }
            settlement: dict[str, object] | None = None
            settlement_path = owned.path / "parent-driver-settlement.json"
            if settlement_path.is_file():
                settlement = record(json.loads(read_private_artifact(settlement_path)))
                # XML presence is not proof that the inner driver exited or that
                # its pipes reached EOF. Preserve its own independent receipt.
                settlement = dict(settlement)
            row = reduce_case(
                definition,
                {
                    **captured,
                    "name": identifier,
                    "behavior": original.get("status"),
                    "reached_stages": reached,
                    "cleanup": {
                        "status": "passed"
                        if original.get("cleanup_complete") is True
                        else "incomplete"
                    },
                    "diagnostic_failures": diagnostics,
                    "original_failure": original.get("failure"),
                    "process_settlement": settlement,
                    "child_action_attempted": child_candidate_present
                    or settlement is not None,
                    "artifact_directory": run_id,
                    "evidence": {"files": files},
                },
                selection=selection,
                directory=owned.path,
            )
            self._publish_parent_case(
                owned, identifier, row, raw_present="parent-input-report.json" in files
            )
            self.context.completed("case")
            if row["status"] != "passed":
                self.blocked = "Required parent-input prerequisite did not pass"
            return {
                **original,
                "status": row["status"],
                "cases": [row],
                "evidence_complete": row["diagnostics"] == "passed",
                "acceptance_complete": row["status"] == "passed",
            }

    def _publish_parent_case(
        self,
        owned: Artifacts,
        identifier: str,
        row: dict[str, object],
        *,
        raw_present: bool,
    ) -> None:
        owned.put(
            PARENT_CASE_REPORT,
            json.dumps(
                {
                    "cases": [row],
                    "parent_origin": owned.published_binding("parent-input-report.json")
                    if raw_present
                    else None,
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        self.report_evidence[identifier] = self.artifacts.published_binding(
            (owned.path / PARENT_CASE_REPORT)
            .relative_to(self.artifacts.path)
            .as_posix()
        )

    def _record_case_publication(
        self, *, owned: Artifacts, name: str, report: Mapping[str, object]
    ) -> None:
        path = (owned.path / "report.json").relative_to(self.artifacts.path).as_posix()
        if report.get("publication_failure") is None:
            self.report_evidence[name] = self.artifacts.published_binding(path)
            return
        row = record(sequence(report["cases"])[0])
        publication = record(report["publication_failure"])
        primary = row.get("original_failure")
        try:
            owned.put(
                "case-publication-failure.json",
                json.dumps(
                    {"original_failure": primary, "publication_failure": publication},
                    sort_keys=True,
                ).encode()
                + b"\n",
            )
        except (NativeError, OSError, ValueError, TypeError) as secondary:
            retained = retain_emergency_failure(
                primary_failure=record(primary)
                if isinstance(primary, dict)
                else publication,
                publication_failure=failure_record("publish-case-failure", secondary),
                original_run=owned.path,
                last_context={
                    "case_id": name,
                    "original_publication_failure": publication,
                },
                preparation={},
            )
            self.emergency_contexts.append(retained)

    def _retain_psx_selection(
        self, identifier: str, report: dict[str, object], directory: Path
    ) -> None:
        """Bind independently executed renderers to the same private disc record."""
        definition = get_case(identifier)
        name = definition.legacy_name
        if name not in ("psx-duckstation", "psx-duckstation-vulkan"):
            return
        rows = [record(row) for row in sequence(report.get("cases"))]
        matches = [
            row for row in rows if row.get("case_id", row.get("name")) == definition.id
        ]
        if len(matches) != 1:
            msg = "Paired selected-media origin is ambiguous"
            raise NativeError(msg)
        row = matches[0]
        relative = Path(text(row.get("artifact_directory")))
        if not relative.parts or relative.is_absolute() or ".." in relative.parts:
            msg = "Selected-media evidence escapes its owned case"
            raise NativeError(msg)
        path = directory / relative / (name + "-selection.json")
        if not path.exists() and not path.is_symlink():
            # The first case may have failed before even preparing a selection.
            # This absence is not evidence of observed media consumption.
            return
        context = record(
            json.loads(
                read_private_artifact(directory / relative / "case-context.json")
            )
        )
        if (
            context.get("case_id") != definition.id
            or context.get("image") != self.config.image
            or row.get("legacy_name", name) != name
        ):
            msg = "Paired selected-media case context differs"
            raise NativeError(msg)
        selected = read_reproduction_record(path)
        if selected.get("schema") != 1 or selected.get("system") != "psx":
            msg = "Paired selected-media schema or system differs"
            raise NativeError(msg)
        self.psx_selections[definition.id] = selected
        self._check_psx_selections()
        if self.blocked:
            raise NativeError(self.blocked)

    def _check_psx_selections(self) -> None:
        """Refuse aggregate acceptance if renderer observations name different media."""
        selections = list(self.psx_selections.values())
        if selections and any(value != selections[0] for value in selections[1:]):
            self.blocked = "DuckStation renderers used different selected media"

    def _summaries(self, rows: Sequence[dict[str, object]]) -> dict[str, object]:
        """Retain machine-proof summaries without promoting pending visual review."""
        selected = {str(row.get("case_id")) for row in rows}
        reports = [
            report
            for identifier, report in self.reports.items()
            if identifier in selected
        ]
        receiver_rows = [
            record(value)
            for report in reports
            for value in sequence(report.get("receiver_checks", []))
        ]
        receiver_checks = [
            {
                "name": name,
                "status": "passed"
                if any(
                    row.get("name") == name and row.get("status") == "passed"
                    for row in receiver_rows
                )
                else "not-run",
            }
            for name in RECEIVER_CASES
        ]
        transport = self.reports.get("transport/lifecycle", {})
        transport_checks = (
            [
                {
                    "name": record(value).get("name"),
                    "status": record(value).get("status"),
                }
                for value in sequence(transport.get("native_transport_checks", []))
            ]
            if "transport/lifecycle" in selected
            else []
        )
        frontend = any(
            row.get("case_id") == "frontend/full"
            and row.get("behavior") == "passed"
            and row.get("diagnostics") == "passed"
            and record(row.get("cleanup")).get("status") == "passed"
            for row in rows
        )
        return {
            "counts": outcome_counts(rows),
            "receiver_checks": receiver_checks,
            "native_transport_checks": transport_checks,
            "full_frontend_receiver_gate": frontend
            and all(row["status"] == "passed" for row in receiver_checks)
            and bool(transport_checks)
            and all(row.get("status") == "passed" for row in transport_checks),
        }

    def _retire_target_development(
        self,
        coordinator: Coordinator,
        reservation: NativeCase,
    ) -> None:
        if self.development is None or not self.remote_development_started:
            return
        retired = coordinator.call(
            "image_development_retire",
            time.monotonic() + self.config.budgets.cleanup,
            reservation,
            snapshot_id=self.development.identifier,
        )
        if (
            retired.get("removed") is not True
            or retired.get("non_use_verified") is not True
        ):
            message = "Target development snapshot non-use is unresolved"
            raise NativeError(message)
        self.remote_development_started = False

    def _retire_local_development(self) -> None:
        if not isinstance(self.images, DockerImages):
            message = "Local snapshot consumer inspection is unavailable"
            raise NativeError(message)
        if self.development is None:
            message = "Original development snapshot is unavailable"
            raise NativeError(message)
        saved = record(self.context.state.get("development"))
        if saved.get("pin") != identity(self.development.path.lstat()):
            message = "Original local development snapshot identity changed"
            raise NativeError(message)
        self.development.retire(
            consumers=local_bind_consumers(self.images.command),
            visibility_complete=True,
        )
        self.context.state["development_retired"] = True

    def _remove_development_workspace(self) -> None:
        if self.development_workspace is None:
            message = "Original development workspace is unavailable"
            raise NativeError(message)
        descriptor = open_directory(self.development_workspace)
        try:
            observed = os.fstat(descriptor)
            if (
                identity(observed) != self.development_workspace_pin
                or stat.S_IMODE(observed.st_mode) != _PRIVATE_DIRECTORY_MODE
            ):
                message = "Original development workspace identity changed"
                raise NativeError(message)
        finally:
            os.close(descriptor)
        self.development_workspace.rmdir()
        self.context.state["development_workspace_removed"] = True

    def _remove_local_namespace(self) -> None:
        coordinator = Coordinator(
            self.config,
            self.transport,
            SystemClock(),
            self.artifacts,
            uuid.uuid4().hex,
        )
        coordinator.context = self.context
        coordinator.phase = "local:cleanup"
        removed = coordinator.call(
            "image_local_root_remove",
            time.monotonic() + self.config.budgets.cleanup,
        )
        if (
            removed.get("removed") is not True
            or removed.get("non_use_verified") is not True
            or removed.get("local_namespace") != self.config.local_namespace
        ):
            message = "Original local namespace cleanup is unresolved"
            raise NativeError(message)
        self.local_namespace_removed = True
        self.context.state["local_namespace_removed"] = True
        self.context.commit()

    def _settle_prepared_state(self) -> None:
        if self.reservation is not None and not self.retain_reservation:
            coordinator, reservation = self.reservation
            try:
                self._retire_target_development(coordinator, reservation)
                self._remove_owned_state(coordinator, reservation)
                self.reservation = None
            except (NativeError, OSError, ValueError) as error:
                self.blocked = "Native reservation cleanup unresolved"
                self.retain_reservation = True
                self.context.failed("reservation-cleanup", error)
        if (
            self.development is not None
            and not self.remote_development_started
            and not self.retain_reservation
        ):
            try:
                self._retire_local_development()
            except (NativeError, OSError, ValueError) as error:
                self.blocked = "Local development snapshot cleanup unresolved"
                self.retain_reservation = True
                self.context.failed("development-retirement", error)
        if self.development_workspace is not None and not self.retain_reservation:
            try:
                self._remove_development_workspace()
            except (NativeError, OSError, ValueError) as error:
                self.blocked = "Original development workspace cleanup unresolved"
                self.retain_reservation = True
                self.context.failed("development-workspace-cleanup", error)
        if (
            self.local_namespace_started
            and not self.local_namespace_removed
            and self.reservation is None
            and not self.retain_reservation
        ):
            try:
                self._remove_local_namespace()
            except (NativeError, OSError, ValueError) as error:
                self.blocked = "Original local namespace cleanup unresolved"
                self.retain_reservation = True
                self.context.failed("local-namespace-cleanup", error)

    def _bound_reports_intact(self) -> bool:
        for identifier, value in self.report_evidence.items():
            try:
                binding = record(value)
                current = retention_file_pin(
                    self.artifacts.path, text(binding.get("path")), exact_change=True
                )
            except (NativeError, OSError, ValueError) as error:
                failure = error
            else:
                if current == binding.get("pin"):
                    continue
                failure = NativeError("Original session case report changed")
            self.preparation["case_origin_failure"] = failure_record(
                "admit-session-case-report", failure, {"case_id": identifier}
            )
            return False
        return True

    def finish(self) -> dict[str, object]:
        """Settle reservation and publish the same manifest-based aggregate."""
        if self.final_report is not None:
            return self.final_report
        if self.finalization_started:
            message = "Finalization already attempted; explicit reconciliation required"
            raise NativeError(message)
        self.finalization_started = True
        self._check_psx_selections()
        self._settle_prepared_state()
        rows = [
            record(row)
            for declaration in sequence(self.context.state["inventory"])
            if (identifier := text(record(declaration).get("id"))) in self.reports
            for row in sequence(self.reports[identifier].get("cases", []))
        ]
        cleanup = (
            self.reservation is None
            and not self.retain_reservation
            and all(
                report.get("cleanup_complete") is True
                for report in self.reports.values()
            )
        )
        evidence = (
            self._bound_reports_intact()
            and self.prepared
            and all(
                report.get("evidence_complete") is True
                for report in self.reports.values()
            )
        )
        status = aggregate_status(rows)
        if self.blocked or not cleanup or not evidence:
            status = "failed"
        required = {
            case.id
            for case in resolve_selectors(("all",))
            if case.applicable(self.config.image_selection)
        }
        completed = {
            str(row.get("case_id")) for row in rows if row.get("status") == "passed"
        }
        aggregate: dict[str, object] = {
            **self._summaries(rows),
            "schema": 3,
            "session_schema": SESSION_SCHEMA,
            "manifest_version": MANIFEST_VERSION,
            "image": self.snapshot.image,
            "build_id": self.snapshot.build_id,
            **self.config.image_selection.record(),
            "source": self.config.source,
            "stock_sha256": self.config.stock_sha256,
            "status": status,
            "mode": self.config.execution_mode,
            "debug": self.config.debug,
            "development_snapshot": self.config.development_snapshot,
            "packaged_acceptance": (
                self.config.execution_mode == "packaged" and status == "passed"
            ),
            "preparation": _preparation_summary(self.preparation),
            "cases": [session_case_summary(row) for row in rows],
            "report_evidence": self.report_evidence,
            "cleanup_complete": cleanup,
            "evidence_complete": evidence,
            "acceptance_complete": status == "passed",
            "full_regression_gate": (
                status == "passed"
                and completed == required
                and self.config.execution_mode == "packaged"
            ),
            "session_error": self.blocked,
        }
        try:
            self.artifacts.put(
                "image-preparation-private.json",
                json.dumps(self.preparation, sort_keys=True).encode() + b"\n",
            )
            self.artifacts.put(
                "session-report.json",
                json.dumps(aggregate, sort_keys=True).encode() + b"\n",
            )
            self.context.settled(
                status,
                cleanup_complete=cleanup,
                keep_foreground=self._retention_started,
            )
        except (NativeError, OSError, ValueError, TypeError) as error:
            self.context.state["status"] = "running"
            self.context.state.pop("ended_utc", None)
            self._retain_finalization_failure(error)
            raise
        self.final_report = aggregate
        if self._retention_started:
            try:
                self._retention_pass()
            finally:
                self.context.close()
        return aggregate

    def _retain_finalization_failure(self, original: BaseException) -> None:
        """Keep a publication refusal even when the normal context cannot be written."""
        operation = "publish-session-report"
        publication_failure: dict[str, object] | None
        try:
            self.context.failed(operation, original)
        except (NativeError, OSError, ValueError, TypeError) as secondary:
            original.add_note(
                "Session failure checkpoint also failed: " + str(secondary)
            )
            publication_failure = failure_record(
                "publish-failure-checkpoint", secondary
            )
        else:
            publication_failure = None
        try:
            retained = retain_emergency_failure(
                primary_failure=failure_record(operation, original),
                publication_failure=publication_failure,
                original_run=self.artifacts.path,
                last_context=self.context.state,
                preparation=self.preparation,
            )
            self.emergency_contexts.append(retained)
            original.add_note("Independent private failure record: " + str(retained))
        except (NativeError, OSError, ValueError, TypeError) as secondary:
            original.add_note(
                "Independent private failure publication also failed: " + str(secondary)
            )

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
        from batocera_gow.host.integration_review_session import (  # noqa: PLC0415 - local-only review borrows existing native reducers.
            ReviewBuild,
            apply_session_reviews,
        )

        return apply_session_reviews(
            build=ReviewBuild(
                snapshot=snapshot, build_id=build_id, selection=selection
            ),
            session_path=session_path,
            reviewed_paths=reviewed_paths,
            stock_manifest=stock_manifest,
            artifacts=artifacts,
        )


def configured_native(  # noqa: PLR0913 - selected evidence paths, service route and selector scope are independent inputs.
    settings: HostSettings,
    project_root: Path,
    build: Path,
    stock: Path,
    *,
    session_required: bool = True,
    selectors: tuple[str, ...] | None = None,
) -> NativeConfig:
    """Assemble frozen native configuration from one already-resolved snapshot."""
    configured_debug = settings.get("GOW_DEBUG")
    debug = "1" if configured_debug is None else configured_debug
    debug_value({"GOW_DEBUG": debug})
    if selectors is None:
        selectors = ("all",) if session_required else ()
    image, source, stock_sha, inventory = load_integrity(build, stock, selectors)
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
            image=image,
            source=source,
            stock_sha256=stock_sha,
            target_kind="ssh",
            target=setting("SSH_TARGET"),
            target_identity=None,
            image_byte_limit=int(setting("IMAGE_BYTE_LIMIT", str(MAX_IMAGE_BYTES))),
            roots=(
                None
                if not session_required
                or (
                    selection.display_backend == "stock-labwc"
                    and not any(
                        settings.get("BATOCERA_GOW_" + kind + "_ROOT")
                        for kind in ("ROMS", "BIOS")
                    )
                )
                else ContentRoots.from_environment(settings.values)
            ),
            inventory=inventory,
            render_node=setting("RENDER_NODE") if session_required else None,
            video_caps=setting("VIDEO_CAPS") if session_required else None,
            infrastructure=tuple(
                (settings.get("BATOCERA_GOW_INFRASTRUCTURE_CONTAINERS") or "").split()
            )
            if session_required
            else (),
            host_root=setting("HOST_ROOT", "/etc/wolf"),
            local_root=setting("LOCAL_ROOT", "/etc/wolf") if session_required else None,
            wolf_container=setting("WOLF_CONTAINER", "wolf")
            if session_required
            else None,
            api_socket=setting("API_SOCKET", "/var/run/wolf/wolf.sock")
            if session_required
            else None,
            profile=setting("PROFILE", "user") if session_required else None,
            uid=int(setting("UID", "1000")),
            gid=int(setting("GID", "1000")),
            selectors=selectors,
            session_required=session_required,
            debug=debug,
            project_root=project_root,
            image_selection=selection,
            build_id=text(build_record.get("build_id")),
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
    session_required: bool = True,
    selectors: tuple[str, ...] | None = None,
    run_id: str | None = None,
    retire_obsolete_images: bool = False,
) -> Iterator[NativeSession]:
    """Own preparation and finalization with an explicit selector scope.

    Session calls default to all cases. Without session services the default
    is image delivery only; device-free system runs supply their selectors.
    """
    if retire_obsolete_images and (session_required or selectors):
        message = "Upload image retirement is only for image preparation without cases"
        raise NativeError(message)
    debug_value(settings.values)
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
    config = configured_native(
        settings=settings,
        project_root=root,
        build=build,
        stock=stock,
        session_required=session_required,
        selectors=selectors,
    )
    if config.image != snapshot.image or config.build_id != snapshot.build_id:
        message = "Selected build record changed while preparing native configuration"
        raise NativeError(message)
    cleanup = None
    if not session_required and not selectors:
        from batocera_gow.host.cleanup import WorkflowCleanup  # noqa: PLC0415 - manual cleanup imports the native transport.

        cleanup = WorkflowCleanup.configured(
            settings=settings,
            snapshot=snapshot,
            manifest=build,
            stock=stock,
            retire_obsolete_images=retire_obsolete_images,
        )
    artifacts = Artifacts(
        Path(
            settings.get("BATOCERA_GOW_OUTPUT")
            or root / "output/diagnostics/integration"
        ),
        uuid.uuid4().hex if run_id is None else run_id,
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
            workflow_cleanup=cleanup,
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
            debug=config.debug,
        )
        with _cleanup_signals(), session:
            yield session
    finally:
        artifacts.close()
