"""Bounded checked-helper requests and image-stream delivery."""

import json
from abc import ABC, abstractmethod

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.common.storage import StorageAdmissionError
from batocera_gow.host.native.delivery.sender import deliver_image
from batocera_gow.host.native_request import (
    Exchange,
    RecoveryDeadline,
    RequestError,
    exchange,
    sample,
)
from batocera_gow.host.qualification.admission import DockerImages, LocalImages
from batocera_gow.host.remote_payload.native.observations.failures import (
    InspectionError,
    operation_failure,
)


class DeliveredTransport(ABC):
    """One checked request protocol shared by SSH and fixed local delivery."""

    def __init__(self) -> None:
        """Start with no borrowed process exchange or inferred target authority."""
        self.last_exchange: Exchange | None = None

    @abstractmethod
    def observation_command(self) -> list[str]:
        """Require a concrete checked-helper command from the target transport."""
        raise NotImplementedError

    def control_prefix(self) -> bytes:
        """Return checked source framing, empty for the fixed local loader."""
        return b""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Require a bounded payload, actual child exit, both EOFs and settlement."""
        return self._request(value, timeout)

    def request_before(
        self, value: dict[str, object], deadline: RecoveryDeadline
    ) -> dict[str, object]:
        """Use only the remaining recovery budget for the helper and settlement."""
        self.last_exchange = None
        return self._request(
            value={**value, "timeout": deadline.helper_timeout()},
            timeout=deadline.remaining(),
            recovery_deadline=deadline,
        )

    def _request(
        self,
        value: dict[str, object],
        timeout: float,
        *,
        recovery_deadline: RecoveryDeadline | None = None,
    ) -> dict[str, object]:
        self.last_exchange = None
        try:
            result = exchange(
                command=self.observation_command(),
                payload=self.control_prefix() + json.dumps(value).encode("utf-8"),
                timeout=timeout,
                recovery_deadline=recovery_deadline,
            )
        except RequestError as error:
            self.last_exchange = error.exchange
            raise
        try:
            response = record(json.loads(result.stdout))
        except (ValueError, NativeError) as error:
            retained = Exchange(
                stdout=sample(result.stdout),
                stderr=result.stderr,
                facts={**result.facts, "control_lost": True},
            )
            self.last_exchange = retained
            message = "Missing or malformed delivered-helper response"
            raise RequestError(message, retained) from error
        result = Exchange(
            stdout=sample(result.stdout),
            stderr=result.stderr,
            facts={**result.facts, "payload_received": True},
        )
        self.last_exchange = result
        if result.facts.get("returncode") != 0 or response.get("ok") is not True:
            if "storage_failure" in response:
                message = "Native storage admission refused"
                raise StorageAdmissionError(
                    message,
                    record(response["storage_failure"]),
                )
            if value.get("action") == "integrity" and response.get("ok") is False:
                try:
                    failure = InspectionError(
                        record(response.get("inspection_failure"))
                    )
                except NativeError:
                    pass
                else:
                    raise failure
            if "operation_failure" in response:
                failure_details = operation_failure(response["operation_failure"])
                description = (
                    text(failure_details["category"])
                    + "/"
                    + text(failure_details["code"])
                )
                if failure_details["errno"] is not None:
                    description += " errno=" + str(failure_details["errno"])
                raise RequestError(
                    "Native operation failed closed: " + description,
                    result,
                    record(response.get("private_failure", {})),
                )
            message = "Native operation failed closed"
            raise RequestError(
                message,
                result,
                record(response.get("private_failure", {})),
            )
        return record(response.get("result"))

    def stream_image(
        self, images: LocalImages, value: dict[str, object], timeout: float
    ) -> dict[str, object]:
        """Deliver one admitted exact local image through maintained SSH framing."""
        if not isinstance(images, DockerImages):
            message = "Continuous delivery requires the configured local Docker owner"
            raise NativeError(message)
        return deliver_image(
            producer=[*images.command, "image", "save", text(value.get("image"))],
            receiver=self.observation_command(),
            request=value,
            timeout=timeout,
            control_prefix=self.control_prefix(),
        )
