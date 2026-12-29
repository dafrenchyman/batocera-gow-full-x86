"""One native request's deadline and authenticated target query boundaries."""

import json
import os
import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.common.docker_storage import DockerStorage
from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.development.remote import admit_snapshot_mounts
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
    retention_target_identity,
)

_CURL_HTTP_ERROR = 22
_LOBBY_STOP_STATUS = "\nGOW_STOP_HTTP_STATUS="
_MAX_LOBBY_STOP_RESPONSE_BYTES = 65536


class TargetContext(DockerStorage):
    """Own a finite request context, borrowing only explicitly selected resources."""

    def __init__(self, request: dict[str, object]) -> None:
        """Borrow one private request and establish its finite operation deadline."""
        super().__init__(request, state_path=self._state_storage_path)
        self.deadline_context: dict[str, object] = {}
        image_only = (
            str(request.get("action", "")).startswith("image_")
            or request.get("action") == "retention_inspect"
        )
        self.wolf: str | None = (
            None if image_only else text(request.get("wolf_container"))
        )
        self.socket: str | None = (
            None if image_only else text(request.get("api_socket"))
        )
        self.system_operations: list[dict[str, object]] = []

    def _stop_lobby_response(
        self, argv: list[str], payload: dict[str, object] | None
    ) -> dict[str, object]:
        """Distinguish only Wolf's documented missing-ID response from stop errors."""
        argv[1] = "--fail-with-body"
        argv.extend(["--write-out", _LOBBY_STOP_STATUS + "%{http_code}\n"])
        completed = self.command_result(
            argv, json.dumps(payload) if payload is not None else None
        )
        body, marker, status = completed.stdout.rpartition(_LOBBY_STOP_STATUS)
        if not marker or len(body.encode()) > _MAX_LOBBY_STOP_RESPONSE_BYTES:
            msg = "Invalid lobby stop HTTP response"
            raise NativeError(msg)
        value = record(json.loads(body))
        if (
            completed.returncode == 0
            and status == "200\n"
            and value.get("success") is True
        ):
            return value
        if (
            completed.returncode == _CURL_HTTP_ERROR
            and status == "500\n"
            and set(value) == {"success", "error"}
            and value.get("success") is False
            and value.get("error") == "Invalid lobby ID"
        ):
            return value
        msg = "External operation failed: curl"
        raise NativeError(msg)

    def api(
        self, endpoint: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        """Keep private API payloads solely in memory and stdin."""
        argv = [
            "curl",
            "--fail",
            "--silent",
            "--show-error",
            "--max-time",
            str(self.remaining()),
            "--unix-socket",
            text(self.socket),
            "http://localhost/api/v1/" + endpoint,
        ]
        if payload is not None:
            argv.extend(
                ["--header", "Content-Type: application/json", "--data-binary", "@-"]
            )
        if endpoint == "lobbies/stop":
            return self._stop_lobby_response(argv, payload)
        value = record(
            json.loads(
                self.command(argv, json.dumps(payload) if payload is not None else None)
            )
        )
        if value.get("success") is not True:
            message = "API did not confirm success: " + endpoint
            raise NativeError(message)
        return value

    def inspect_all(self) -> list[dict[str, object]]:
        """Require every listed row, except conclusively absent bound owned state."""
        ids = self.docker("ps", "-aq", "--no-trunc").split()
        if len(set(ids)) != len(ids) or any(
            re.fullmatch(r"[0-9a-f]{64}", identifier) is None for identifier in ids
        ):
            msg = "Incomplete Docker container listing"
            raise NativeError(msg)
        if not ids:
            return []
        completed = self.command_result(["docker", "inspect", *ids])
        expected = self.request.get("container_id")
        missing = completed.returncode != 0
        missing_ids: set[str] = set()
        if missing:
            if (
                completed.returncode != 1
                or not isinstance(expected, str)
                or expected not in ids
                or self.request.get("startup_resolved") is not True
                or completed.stderr.splitlines()
                != ["Error: No such object: " + expected]
            ):
                msg = "External operation failed: docker"
                raise NativeError(msg)
            missing_ids.add(expected)
            # The host only binds this ID after independent owner/image/home
            # discovery. Revalidate its pinned home/marker before using absence.
            home = self.state().checked(record(self.request.get("pin")))
            os.close(home)
        containers = [record(v) for v in sequence(json.loads(completed.stdout))]
        observed = [text(container.get("Id")) for container in containers]
        wanted = set(ids) - missing_ids
        if len(set(observed)) != len(observed) or set(observed) != wanted:
            msg = "Incomplete Docker container inspection"
            raise NativeError(msg)
        if missing and self.exact_container_present(text(expected)):
            msg = "Owned container absence was not confirmed"
            raise NativeError(msg)
        return containers

    def state(self) -> OwnedState:
        """Construct only the explicitly selected disposable state capability."""
        uid, gid = self.request.get("uid"), self.request.get("gid")
        if type(uid) is not int or type(gid) is not int or uid <= 0 or gid <= 0:
            msg = "Non-root app UID/GID required"
            raise NativeError(msg)
        return OwnedState(
            root=Path(text(self.request.get("host_root"))),
            run_id=text(self.request.get("case_id")),
            token=text(self.request.get("token")),
            uid=uid,
            gid=gid,
        )

    def exact_container_present(self, expected: str) -> bool:
        """Query all Docker states for one complete ID, never a prefix or name."""
        if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
            msg = "Complete owned container ID required"
            raise NativeError(msg)
        observed = self.docker("ps", "-aq", "--no-trunc", "--filter", "id=" + expected)
        if observed == "":
            return False
        if observed not in (expected, expected + "\n"):
            msg = "Incomplete exact container presence observation"
            raise NativeError(msg)
        return True

    def completed_lease_inspection(self, expected: str) -> str | None:
        """Distinguish exact owned withdrawal from a failed Docker observation."""
        result = self.command_result(["docker", "inspect", expected])
        if result.returncode == 0:
            return result.stdout
        if (
            result.returncode != 1
            or result.stdout.strip() != "[]"
            or result.stderr.splitlines() != ["Error: No such object: " + expected]
            or self.request.get("action") != "lease"
            or self.request.get("startup_resolved") is not True
            or self.exact_container_present(expected)
        ):
            msg = "External operation failed: docker"
            raise NativeError(msg)
        home = self.state().checked(record(self.request.get("pin")))
        os.close(home)
        return None

    def owned_container(
        self, *, allow_absent: bool = False, completed_lease: bool = False
    ) -> dict[str, object]:
        """Revalidate exact Docker ID, image, marker and native home before effects."""
        expected = text(self.request.get("container_id"))
        if re.fullmatch(r"[0-9a-f]{64}", expected) is None:
            msg = "Complete owned container ID required"
            raise NativeError(msg)
        if allow_absent and not self.exact_container_present(expected):
            return {}
        if completed_lease:
            observed = self.completed_lease_inspection(expected)
            if observed is None:
                return {}
        else:
            try:
                observed = self.docker("inspect", expected)
            except NativeError:
                if allow_absent and not self.exact_container_present(expected):
                    return {}
                raise
        containers = [record(v) for v in sequence(json.loads(observed))]
        if len(containers) != 1 or containers[0].get("Id") != expected:
            msg = "Owned container is absent or ambiguous"
            raise NativeError(msg)
        container = containers[0]
        config = record(container.get("Config"))
        labels = record(config.get("Labels") or {})
        mounts = [record(v) for v in sequence(container.get("Mounts"))]
        homes = [
            v
            for v in mounts
            if str(v.get("Destination", "")).rstrip("/") == "/home/retro"
        ]
        if (
            container.get("Image") != self.request.get("image")
            or labels.get("io.gow.integration.owner") != self.request.get("token")
            or len(homes) != 1
            or homes[0].get("Source") != str(self.state().path)
        ):
            msg = "Owned container identity mismatch"
            raise NativeError(msg)
        return container

    def diagnostic_request(
        self,
        state: OwnedState,
        pin: dict[str, object],
        native_init: Mapping[str, object],
    ) -> dict[str, object]:
        """Build the single closed build binding from independently checked pins."""
        build_id = text(self.request.get("build_id"))
        if not re.fullmatch(r"[a-f0-9]{32}", build_id):
            msg = "Native diagnostic build identity is missing"
            raise NativeError(msg)
        return {
            "schema": 1,
            "run_id": state.run_id,
            "image": self.request.get("image"),
            "build_id": build_id,
            "container_id": self.request.get("container_id"),
            "token": state.token,
            "home": pin.get("home"),
            "control": pin.get("control"),
            "init": native_init,
        }

    def verified_image(self) -> dict[str, object]:
        """Validate immutable image labels and startup commands before use."""
        images = sequence(
            json.loads(self.docker("image", "inspect", text(self.request.get("image"))))
        )
        if len(images) != 1:
            msg = "Exact local image unavailable"
            raise NativeError(msg)
        image = record(images[0])
        config = record(image.get("Config"))
        labels = record(config.get("Labels") or {})
        if (
            image.get("Id") != self.request.get("image")
            or not re.fullmatch(r"[a-f0-9]{32}", text(self.request.get("build_id")))
            or labels.get("org.opencontainers.image.revision")
            != self.request.get("source")
            or labels.get("io.gow.full-x86.build-id") != self.request.get("build_id")
            or (
                self.request.get("release"),
                self.request.get("cpu_variant"),
                self.request.get("display_backend"),
            )
            not in (
                ("43.1", "generic", "xwayland-openbox"),
                ("44", "v3", "stock-labwc"),
            )
            or labels.get("org.opencontainers.image.version")
            != self.request.get("release")
            or labels.get("io.gow.full-x86.cpu-variant")
            != self.request.get("cpu_variant")
            or labels.get("io.gow.full-x86.display-backend")
            != self.request.get("display_backend")
            or labels.get("io.gow.full-x86.experimental") != "true"
        ):
            msg = "Image/build metadata mismatch"
            raise NativeError(msg)
        entry = [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ]
        if config.get("Entrypoint") != entry or config.get("Cmd") != [
            "/opt/gow-full-x86/frontend.sh"
        ]:
            msg = "Packaged supervisor/default frontend ancestry mismatch"
            raise NativeError(msg)
        selected_source = text(self.request.get("source"))
        source_kind = "worktree" if selected_source == "worktree" else "git"
        if (
            selected_source != "worktree"
            and not re.fullmatch(r"[a-f0-9]{40}", selected_source)
        ) or labels.get("io.gow.full-x86.source.kind") != source_kind:
            msg = "Image source-kind identity is inconsistent"
            raise NativeError(msg)
        return image

    def runtime_mounts(
        self, env: dict[str, str], mounts: list[dict[str, object]]
    ) -> tuple[Path, Path, dict[str, object] | None]:
        """Resolve installed socket backing and optional GPU driver volume."""
        local_runtime = Path(env.get("XDG_RUNTIME_DIR", "/tmp/sockets"))  # noqa: S108 - stock Wolf socket mount contract, never a temporary file publication.
        if not local_runtime.is_absolute() or ".." in local_runtime.parts:
            msg = "Native runtime socket root is not absolute/literal"
            raise NativeError(msg)
        candidates = [
            m
            for m in mounts
            if m.get("Type") == "bind"
            and local_runtime.is_relative_to(Path(text(m.get("Destination"))))
        ]
        if not candidates:
            msg = "Native runtime socket backing is unknown"
            raise NativeError(msg)
        runtime_mount = max(
            candidates, key=lambda m: len(Path(text(m.get("Destination"))).parts)
        )
        host_runtime = (
            Path(text(runtime_mount.get("Source")))
            / local_runtime.relative_to(Path(text(runtime_mount.get("Destination"))))
        ).resolve(strict=True)
        runtime_fd = open_directory(host_runtime)
        os.close(runtime_fd)
        driver_mount: dict[str, object] | None = None
        if env.get("NVIDIA_DRIVER_VOLUME_NAME"):
            volume = record(
                sequence(
                    json.loads(
                        self.docker(
                            "volume", "inspect", env["NVIDIA_DRIVER_VOLUME_NAME"]
                        )
                    )
                )[0]
            )
            driver_mount = {
                "name": env["NVIDIA_DRIVER_VOLUME_NAME"],
                "source": text(volume.get("Mountpoint")),
            }
        return local_runtime, host_runtime, driver_mount

    def image_preflight(self) -> dict[str, object]:
        """Pin only Docker, the authorized disposable root and protected paths."""
        info = record(json.loads(self.docker("info", "--format", "{{json .}}")))
        if info.get("OSType") != "linux" or info.get("SecurityOptions") is None:
            message = "Configured Docker target is not an observed Linux daemon"
            raise NativeError(message)
        self._docker_daemon(info)
        root = Path(text(self.request.get("host_root")))
        descriptor = open_directory(root)
        try:
            observed = os.fstat(descriptor)
            if observed.st_uid != os.geteuid() or observed.st_mode & 0o022:
                message = "Unsafe disposable root"
                raise NativeError(message)
            for value in sequence(self.request.get("protected")):
                protected = Path(text(value))
                if (
                    root.is_relative_to(protected)
                    or protected == root / "test-runs"
                    or protected.is_relative_to(root / "test-runs")
                ):
                    message = "Disposable state overlaps protected content"
                    raise NativeError(message)
            return {
                "root_pin": identity(observed),
                "docker_id": text(info.get("ID")),
                "retention_target_identity": retention_target_identity(),
            }
        finally:
            os.close(descriptor)

    def _state_storage_path(self) -> Path:
        """Resolve the actual existing allocation parent or pinned consuming home."""
        root = Path(text(self.request.get("host_root")))
        parent = root / "test-runs"
        if self.request.get("pin") is not None:
            state = self.state()
            descriptor = state.checked(record(self.request.get("pin")))
            os.close(descriptor)
            return state.path
        if parent.exists():
            descriptor = open_directory(parent)
            os.close(descriptor)
            return parent
        return root

    def development_bindings(self) -> list[dict[str, str]]:
        """Require a completed frozen upload before any container creation."""
        return admit_snapshot_mounts(
            host_root=Path(text(self.request.get("host_root"))),
            mode=self.request.get("execution_mode", "packaged"),
            identifier=self.request.get("development_snapshot"),
            mounts=self.request.get("development_mounts", []),
        )
