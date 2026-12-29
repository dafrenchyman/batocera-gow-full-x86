"""Exact-image retirement bound to original target and allocation non-use."""

import json
import os
import re
from pathlib import Path

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.output.image_target import DockerResources
from batocera_gow.host.qualification.process import process_start_ticks
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.retention.presence import (
    MAX_RETENTION_LOBBIES,
)
from batocera_gow.host.remote_payload.native.state import retention_target_identity


class CleanupOperations(TargetContext):
    """Fixed exact-image cleanup through the existing bounded native transport."""

    def __init__(self, request: dict[str, object]) -> None:
        """Bind the original request to its explicitly selected local Unix socket."""
        super().__init__(request)
        self.endpoint: Path | None = None
        supplied = request.get("cleanup_endpoint")
        if supplied is not None:
            if (
                request.get("target_kind") != "local"
                or not isinstance(supplied, str)
                or not supplied.startswith("unix:///")
            ):
                message = "Cleanup endpoint requires an explicit local Unix socket"
                raise NativeError(message)
            self.endpoint = Path(supplied.removeprefix("unix://")).resolve(strict=True)
        elif request.get("target_kind") == "local":
            message = "Local cleanup requires its actual configured endpoint"
            raise NativeError(message)
        else:
            self.endpoint = super()._docker_endpoint()
        if not self.endpoint.is_socket():
            message = "Cleanup Docker endpoint is not a local Unix socket"
            raise NativeError(message)
        self.socket = text(request.get("api_socket"))

    def _docker_endpoint(self) -> Path:
        if self.endpoint is None:
            return super()._docker_endpoint()
        return self.endpoint

    def docker(self, *args: str) -> str:
        """Use only the cleanup capability's admitted Docker endpoint."""
        if self.endpoint is None:
            return super().docker(*args)
        return self.command(["docker", "--host", "unix://" + str(self.endpoint), *args])

    def _binding(self) -> dict[str, object]:
        """Bind actual machine, daemon lifetime, socket and authorized existing root."""
        kind = self.request.get("target_kind")
        if kind not in ("local", "ssh") or (
            kind == "local" and self.request.get("target") != "local"
        ):
            message = "Cleanup target boundary is unresolved"
            raise NativeError(message)
        root_pin: list[int] | None = None
        raw = self.request.get("host_root")
        if kind == "ssh" and (
            self.request.get("cleanup_observation_authorized") is not True
            or raw != self.request.get("cleanup_authorized_root")
        ):
            message = "Remote cleanup requires fresh exact root authority"
            raise NativeError(message)
        if raw is not None:
            root = Path(text(raw))
            if (
                not root.is_absolute()
                or ".." in root.parts
                or root == Path("/")
                or root.resolve(strict=True) != root
            ):
                message = "Cleanup resource root is unsafe"
                raise NativeError(message)
            descriptor = open_directory(root)
            try:
                metadata = os.fstat(descriptor)
                if metadata.st_uid != os.geteuid() or metadata.st_mode & 0o022:
                    message = "Cleanup resource root is not owned"
                    raise NativeError(message)
                root_pin = identity(metadata)
            finally:
                os.close(descriptor)
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        daemon, _gid = self._docker_daemon(info)
        start = process_start_ticks(int(daemon.name))
        if start is None:
            message = "Cleanup daemon lifetime is unavailable"
            raise NativeError(message)
        return {
            "machine": retention_target_identity(),
            "docker_id": text(info.get("ID")),
            "daemon_start": start,
            "endpoint": str(self._docker_endpoint()),
            "endpoint_pin": identity(self._docker_endpoint().stat()),
            "host_root": raw,
            "root_pin": root_pin,
        }

    def _state_protection(self) -> bool:
        """Unsettled native allocations never become unused because clients ended."""
        raw = self.request.get("host_root")
        if raw is None:
            return False
        parent = Path(text(raw)) / "test-runs"
        if parent.is_symlink():
            message = "Cleanup native allocation inventory is redirected"
            raise NativeError(message)
        if not parent.exists():
            return False
        descriptor = open_directory(parent)
        try:
            names = os.listdir(descriptor)  # noqa: PTH208 - list through the checked original directory fd.
            if len(names) > MAX_RETENTION_LOBBIES:
                message = "Cleanup allocation inventory exceeds its bound"
                raise NativeError(message)
            return bool(names)
        finally:
            os.close(descriptor)

    def _require_cleanup_nonuse(self, binding: dict[str, object]) -> None:
        if binding != self._binding() or self._state_protection():
            message = "Cleanup target changed or native allocation remains active"
            raise NativeError(message)

    def cleanup(self) -> dict[str, object]:
        """Inspect or ordinarily retire one exact image; no generic root operation."""
        binding = self._binding()
        resources = DockerResources(
            docker=self.docker,
            api=self.api,
            check_nonuse=lambda: self._require_cleanup_nonuse(binding),
        )
        if self.request["action"] == "image_cleanup_observe":
            observed = resources.observe()
            if binding != self._binding():
                message = "Cleanup target identity changed during observation"
                raise NativeError(message)
            observed["target_binding"] = binding
            if self._state_protection():
                observed["protected_images"] = {
                    text(record(image).get("Id")): "unsettled-native-allocation"
                    for image in sequence(observed.get("images"))
                }
            return observed
        if (
            self.request.get("cleanup_authorized") is not True
            or self.request.get("cleanup_target_binding") != binding
        ):
            message = "Image retirement requires fresh exact target authority"
            raise NativeError(message)
        if self._state_protection():
            return {
                "status": "protected",
                "available": True,
                "reason": "unsettled-native-allocation",
            }
        expected = record(self.request.get("expected_image"))
        labels = record(record(expected.get("Config")).get("Labels"))
        if not re.fullmatch(
            r"[a-f0-9]{32}", text(labels.get("io.gow.full-x86.build-id"))
        ) or (
            labels.get("io.gow.full-x86.experimental") != "true"
            and labels.get("io.gow.full-x86.role") != "stock-base"
        ):
            message = "Image cleanup requires exact project ownership labels"
            raise NativeError(message)
        return resources.remove(expected)
