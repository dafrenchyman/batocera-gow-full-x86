"""Image admission and one cold-transfer reservation within a borrowed session."""

import json
import time
from collections.abc import Callable, Mapping

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.common.storage import StorageAdmissionError
from batocera_gow.host.native.delivery.admission import (
    case_storage_phases,
    image_load_phases,
    local_export_admission,
)
from batocera_gow.host.native.delivery.capability import ImageTransport
from batocera_gow.host.native.delivery.contracts import (
    ImageCoordinator,
    PreparationSession,
    RemoveState,
    TransferCase,
)
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.native.delivery.producer import admit_producer_metadata
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.qualification.admission import DockerImages


class ImagePreparation:
    """Own admission, the cold stream and its original failure/cleanup decision."""

    def __init__(self, session: PreparationSession) -> None:
        """Borrow foreground evidence and reservation protection without copying it."""
        self.session = session

    def storage_phases(self, *, loading: bool) -> dict[str, object]:
        """Reserve state/log/collection coexistence and bounded load expansion."""
        if loading:
            return image_load_phases(
                byte_limit=self.session.config.image_byte_limit,
                entry_limit=max(262144, len(self.session.config.inventory) * 2),
            )
        return case_storage_phases()

    def _retain_receiver_receipt[Case: TransferCase](
        self,
        *,
        coordinator: ImageCoordinator[Case],
        transfer: Case,
        evidence: dict[str, object],
        original: BaseException,
    ) -> None:
        """Recover diagnostic facts before removal, independently of its authority."""
        try:
            self.session.context.failed("image_stream", original)
            result = coordinator.call(
                "image_remove_state",
                time.monotonic() + self.session.config.budgets.cleanup,
                transfer,
                receipt_only=True,
            )
            if len(result) == 1 and result.get("entered") is False:
                evidence["receiver_not_entered"] = True
                return
            receiver = record(result.get("receiver"))
            evidence["receiver_receipt"] = result
            self.session.context.state["image_transfer_receiver_receipt"] = {
                "case_id": transfer.case_id,
                "pin": transfer.pin,
                "receipt": result,
            }
            self.session.context.commit()
            if result.get("settled") is True and receiver:
                return
            self.session.blocked = "Native image receiver settlement unresolved"
        except (NativeError, OSError, ValueError) as error:
            evidence["receiver_receipt_failure"] = failure_record(
                "recover-image-stream-receipt", error
            )
            if "receiver_receipt" in evidence:
                evidence["receiver_receipt_unpublished"] = True
                self.session.blocked = (
                    "Native image receiver receipt publication unresolved"
                )
            else:
                self.session.blocked = (
                    "Native image receiver receipt observation unresolved"
                )
        evidence["receiver_receipt_unresolved"] = True
        self.session.retain_reservation = True

    def transfer[Case: TransferCase](
        self,
        coordinator: ImageCoordinator[Case],
        expected: dict[str, object],
        create_transfer: Callable[[], Case],
        remove_state: RemoveState[Case],
    ) -> None:
        """Own one continuous bounded save/compress/SSH-load and its settlement."""
        if not isinstance(self.session.transport, ImageTransport):
            message = "Configured transport has no maintained continuous image delivery"
            raise NativeError(message)
        transfer = create_transfer()
        transfer_evidence: dict[str, object] = {
            "case_id": transfer.case_id,
            "pin": None,
            "cleanup_complete": False,
        }
        self.session.artifacts.put(
            "image-transfer-owner-private.json",
            json.dumps(coordinator.base("image_allocate", transfer)).encode("utf-8")
            + b"\n",
        )
        self.session.preparation.update(status="preparing", transfer=transfer_evidence)
        deadline = time.monotonic() + 900
        attempted = False
        primary: BaseException | None = None
        try:
            if isinstance(self.session.images, DockerImages):
                self.session.preparation["local_export_storage"] = (
                    local_export_admission(
                        command=self.session.images.command,
                        path=self.session.artifacts.path,
                        byte_limit=self.session.config.image_byte_limit,
                    )
                )
            phases = self.storage_phases(loading=True)
            self.session.preparation["remote_storage"] = coordinator.call(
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
            self.session.preparation["pipeline"] = loaded
            self._admit_loaded(
                coordinator=coordinator,
                loaded=loaded,
                expected=expected,
                deadline=deadline,
            )
            self.session.preparation.update(
                status="passed", image=self.session.snapshot.image, reused=False
            )
        except (NativeError, OSError, ValueError, InterruptedError) as error:
            primary = error
            self.session.preparation.update(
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
                self.session.retain_reservation = True
                self.session.blocked = "Native image process cleanup unresolved"
            raise
        finally:
            if attempted and not self.session.retain_reservation:
                try:
                    remove_state(
                        case=transfer,
                        require_unentered=(
                            transfer_evidence.get("receiver_not_entered") is True
                        ),
                    )
                    transfer_evidence["state_cleanup_complete"] = True
                    transfer_evidence[
                        "cleanup_complete"
                    ] = not self.session.retain_reservation
                except (NativeError, OSError, ValueError) as error:
                    transfer_evidence["cleanup_failure"] = {
                        "class": type(error).__name__,
                        "message": str(error),
                    }
                    self.session.retain_reservation = True
                    self.session.blocked = "Native image transfer cleanup unresolved"
                    self.session.preparation["status"] = "failed"
                    if primary is None:
                        raise NativeError(self.session.blocked) from error

    def _stream_transfer[Case: TransferCase](
        self,
        *,
        request: dict[str, object],
        deadline: float,
        coordinator: ImageCoordinator[Case],
        transfer: Case,
        evidence: dict[str, object],
    ) -> dict[str, object]:
        """Use the maintained capability within the unchanged absolute deadline."""
        if not isinstance(self.session.transport, ImageTransport):
            message = "Configured transport has no maintained continuous image delivery"
            raise NativeError(message)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            message = "Native image transfer deadline expired"
            raise NativeError(message)
        try:
            return self.session.transport.stream_image(
                self.session.images, request, remaining
            )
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

    def _admit_loaded[Case](
        self,
        coordinator: ImageCoordinator[Case],
        loaded: Mapping[str, object],
        expected: dict[str, object],
        deadline: float,
    ) -> None:
        """Recheck session discovery, time and exact identity before promotion."""
        if self.session.session_required:
            coordinator.discover(
                time.monotonic() + self.session.config.budgets.call, None
            )
        if time.monotonic() >= deadline:
            message = "Native image transfer deadline expired"
            raise NativeError(message)
        if (
            loaded.get("image") != self.session.snapshot.image
            or loaded.get("identity") != expected
        ):
            message = "Loaded native image configuration or ordered layers mismatch"
            raise NativeError(message)

    def resident_image_status(
        self, status: dict[str, object], expected: dict[str, object]
    ) -> bool:
        """Admit producer metadata only when exact resident reuse is unavailable."""
        present = status.get("present")
        if not isinstance(present, bool):
            message = "Target image availability is unknown"
            raise NativeError(message)
        if self.session.config.execution_mode == "development" and not present:
            message = (
                "Development execution requires the compatible resident image; "
                "no implicit delivery"
            )
            raise NativeError(message)
        if not present:
            self._admit_producer_metadata(expected)
        return present

    def _admit_producer_metadata(self, expected: dict[str, object]) -> None:
        """Require durable producer facts only before an absent-image stream."""
        selected = self.session.snapshot.runtime.parent
        producer = record(
            json.loads((selected / "build-manifest.json").read_text(encoding="utf-8"))
        )
        if (
            producer.get("image_id") != self.session.snapshot.image
            or producer.get("build_id") != self.session.snapshot.build_id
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
        self.session.preparation["producer_metadata"] = projection
        if projection["archive_bytes_upper"] > self.session.config.image_byte_limit:
            message = "Known producer archive exceeds selected image byte envelope"
            raise NativeError(message)

    def admit_target_capacity[Case](
        self, coordinator: ImageCoordinator[Case], *, present: bool
    ) -> dict[str, object]:
        """Re-measure real storage after opt-in cleanup, never credit image size."""
        phases = self.storage_phases(loading=not present)
        try:
            return coordinator.call(
                "image_capacity",
                time.monotonic() + self.session.config.budgets.call,
                storage_phases=phases,
            )
        except StorageAdmissionError as error:
            cleanup = self.session.workflow_cleanup
            if (
                present
                or cleanup is None
                or cleanup.upload_api_socket is None
                or error.facts.get("image_store_pressure") is not True
            ):
                raise
            self.session.preparation["remote_storage_before_retirement"] = (
                failure_record("image-capacity-before-retirement", error)
            )
            self.session.context.entered(
                operation="retire-obsolete-images",
                stage="preparation",
                case_id=None,
                facts={},
            )
            self.session.preparation["remote_image_retirement"] = (
                cleanup.retire_upload_images(
                    target=self.session.config.target,
                    host_root=self.session.config.host_root,
                    exchange=self.session.transport.request,
                    preflight=coordinator.preflight,
                    artifacts=self.session.artifacts,
                )
            )
            self.session.context.completed("retire-obsolete-images")
        return coordinator.call(
            "image_capacity",
            time.monotonic() + self.session.config.budgets.call,
            storage_phases=phases,
        )
