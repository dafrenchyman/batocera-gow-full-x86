"""Independent device-free target and storage observations for delivery tests."""

import json
import os
from pathlib import Path

from batocera_gow.common.records import NativeError, record
from batocera_gow.common.storage import StorageAdmissionError
from batocera_gow.host.native.transport import local as native_local
from batocera_gow.host.qualification.admission import LocalImages
from batocera_gow.host.remote_payload.native.target import Operations
from tests.integration.local.cleanup.image_fixtures import ImageStore
from tests.integration.local.native.delivery.preparation_fixtures import Target


class DeviceFreeTarget(Target):
    """Refuse any Wolf operation, including discovery during finalization."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Refuse session effects even during finalization of image-only state."""
        assert value["action"] not in ("preflight", "snapshot", "remove_state")
        return super().request(value, timeout)


class DockerOnlyOperations(Operations):
    """Permit only independently supplied Docker observations, never Wolf APIs."""

    def _docker_daemon(self, info: object) -> tuple[Path, int]:
        """Supply only the external Docker authority for this filesystem fixture."""
        assert record(info)["OSType"] == "linux"
        return Path("/proc/self"), os.getgid()

    def docker(self, *args: str) -> str:
        """Provide only the Linux daemon and empty-consumer observations."""
        if args == ("info", "--format", "{{json .}}"):
            return json.dumps(
                {"OSType": "linux", "SecurityOptions": [], "ID": "fixture-daemon"}
            )
        if args == ("ps", "-aq", "--no-trunc"):
            return ""
        raise AssertionError(args)


class PressureTarget(DeviceFreeTarget):
    """Use recorded storage observations and the maintained image cleanup protocol."""

    def __init__(self, images: LocalImages, store: ImageStore, outcome: str) -> None:
        """Borrow the image protocol and independent capacity observation."""
        super().__init__(present=False, images=images)
        self.store = store
        self.outcome = outcome
        self.capacities: list[int] = []
        self.observations = 0

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Keep upload authority and the reference observation independently pinned."""
        action = value["action"]
        binding = self.store.binding
        if action == "image_preflight":
            return {
                "root_pin": binding["root_pin"],
                "docker_id": binding["docker_id"],
                "retention_target_identity": binding["machine"],
            }
        if action == "image_capacity":
            return self.measured_capacity()
        if action in ("image_cleanup_observe", "image_cleanup_remove"):
            assert value["cleanup_authorized"] is True
            assert value["cleanup_authorized_root"] == binding["host_root"]
            if action == "image_cleanup_observe":
                observed = self.store.observe()
                self.observations += 1
                if self.observations > 1:
                    changes: dict[str, dict[str, object]] = {
                        "changed-daemon": {"docker_id": "replaced"},
                        "changed-machine": {"machine": {"boot_id": "replaced"}},
                        "changed-root": {"root_pin": [1, 9, 3, 4, 5]},
                    }
                    observed["target_binding"] = {
                        **record(observed["target_binding"]),
                        **changes.get(self.outcome, {}),
                    }
                return observed
            assert value["cleanup_target_binding"] == binding
            return self.store.remove(record(value["expected_image"]))
        return super().request(value, timeout)

    def measured_capacity(self) -> dict[str, object]:
        """Measure independent headroom; removing a large image guarantees nothing."""
        reclaims = "sha256:" + "c" * 64 not in self.store.images
        available = (
            2
            if self.outcome == "abundant" or (reclaims and self.outcome == "fits")
            else 1
        )
        self.capacities.append(available)
        if available == 1:
            message = "bounded fixture bytes"
            raise StorageAdmissionError(
                message,
                {
                    "operation": "storage-admission",
                    "reason": "bytes-insufficient",
                    "image_store_pressure": self.outcome != "unrelated",
                },
            )
        return {"available_bytes": available}


class LocalPreflightTarget(DeviceFreeTarget):
    """Model only the disposable root, residency and capacity protocol."""

    target_kind = "local"
    target = "local"
    target_identity = native_local.local_target_identity()

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Refuse storage before a case starts, with an independent root receipt."""
        action = value["action"]
        if action == "image_local_root_create":
            return {
                "local_namespace": {
                    **record(value["local_namespace"]),
                    "pin": {"directory": [1, 2, 3, 4, 5]},
                },
                "effective_identity": {"uid": 0, "gid": 0},
            }
        if action == "image_local_root_remove":
            return {
                "removed": True,
                "non_use_verified": True,
                "local_namespace": value["local_namespace"],
            }
        if action == "image_capacity":
            message = "Fixture capacity refuses before any case allocation"
            raise NativeError(message)
        return super().request(value, timeout)
