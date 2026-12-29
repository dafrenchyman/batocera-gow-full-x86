"""Workflow cleanup assembly that protects the admitted build's active inputs."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError
from batocera_gow.host.common import docker_command
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.output.docker_endpoint import pinned_output
from batocera_gow.host.output.image_endpoints import NativeImages
from batocera_gow.host.output.image_target import object_record, read_record
from batocera_gow.host.output.images import ImageCleanup
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.host.settings import HostSettings


@dataclass(frozen=True)
class WorkflowCleanup:
    """The manual owners, with a work invocation's selected inputs protected."""

    output: OutputRetention
    snapshot: BuildSnapshot
    manifest: Path
    stock: Path
    upload_api_socket: str | None = None

    @classmethod
    def configured(
        cls,
        *,
        settings: HostSettings,
        snapshot: BuildSnapshot,
        manifest: Path,
        stock: Path,
        retire_obsolete_images: bool = False,
    ) -> "WorkflowCleanup":
        """Assemble local ownership and an optional explicitly enabled Wolf route."""
        output, _endpoint = pinned_output(
            root=snapshot.root,
            command=docker_command(settings.values),
            environment=settings.values,
        )
        api_socket = (
            settings.get("BATOCERA_GOW_API_SOCKET", "/var/run/wolf/wolf.sock")
            if retire_obsolete_images
            else None
        )
        if retire_obsolete_images and not api_socket:
            message = "Opt-in image retirement requires the exact Wolf API endpoint"
            raise NativeError(message)
        return cls(
            output=output,
            snapshot=snapshot,
            manifest=manifest.absolute(),
            stock=stock.absolute(),
            upload_api_socket=api_socket,
        )

    def retire_output(self) -> dict[str, object]:
        """Rediscover unused payloads under the build lock, pinning this selection."""
        with self.output.locked():
            selected = read_record(self.manifest)
            if (
                selected.get("image_id") != self.snapshot.image
                or selected.get("build_id") != self.snapshot.build_id
            ):
                message = "Selected build changed before workflow output retention"
                raise NativeError(message)
            return self.output.settle(
                selected_build=selected,
                protected_paths=(
                    self.manifest,
                    self.stock,
                    self.snapshot.runtime.absolute(),
                ),
            )

    def retire_upload_images(
        self,
        *,
        target: str,
        host_root: str,
        exchange: Callable[[dict[str, object], float], dict[str, object]],
        preflight: Mapping[str, object],
        artifacts: Artifacts,
    ) -> dict[str, object]:
        """Use exact image retirement on the original, authorized upload target."""
        expected_binding = {
            "machine": preflight.get("retention_target_identity"),
            "docker_id": preflight.get("docker_id"),
            "root_pin": preflight.get("root_pin"),
            "host_root": host_root,
        }
        if self.upload_api_socket is None or not all(expected_binding.values()):
            message = "Upload retirement lacks opt-in or a complete target identity"
            raise NativeError(message)

        def checked_exchange(
            value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            result = exchange(value, timeout)
            if value.get("action") == "image_cleanup_observe":
                binding = object_record(result.get("target_binding"))
                if any(
                    binding.get(key) != pin for key, pin in expected_binding.items()
                ):
                    message = "Image retirement target changed after upload preflight"
                    raise NativeError(message)
            return result

        endpoint = NativeImages(
            exchange=checked_exchange,
            request={
                "target_kind": "ssh",
                "target": target,
                "host_root": host_root,
                "cleanup_observation_authorized": True,
                "cleanup_authorized": True,
                "cleanup_authorized_root": host_root,
                "api_socket": self.upload_api_socket,
            },
        )
        return ImageCleanup(
            output=self.output,
            endpoint=endpoint,
            history_root=artifacts.history_root,
            upload_image_id=self.snapshot.image,
            active_artifacts=artifacts,
        ).apply()
