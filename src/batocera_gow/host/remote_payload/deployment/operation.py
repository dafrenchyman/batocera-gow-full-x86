"""One explicitly owned ordinary deployment preparation and activation lifecycle."""

import os
import re
import time
from pathlib import Path

from batocera_gow.host.remote_payload.contracts import OWNER
from batocera_gow.host.remote_payload.deployment.activation import activate_config
from batocera_gow.host.remote_payload.deployment.beta_activation import BetaActivation
from batocera_gow.host.remote_payload.deployment.images import (
    image_reference,
    publication_request,
    pull_publication,
    validate_prepared_image,
)
from batocera_gow.host.remote_payload.deployment.inspection import (
    check_content_mounts,
    runtime_diagnostics,
    validate_security,
)
from batocera_gow.host.remote_payload.deployment.managed_wolf import (
    capture_fixed,
    managed_wolf_snapshot,
    restart_managed_wolf,
)
from batocera_gow.host.remote_payload.deployment.process import (
    RemoteError,
    api,
    capture,
    containers,
    docker,
    fail,
    idle,
    ui_revision,
)
from batocera_gow.host.remote_payload.deployment.state import (
    CONFIG,
    HOME,
    PROTECTED,
    atomic_record,
    canonical,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.privacy import sanitize
from batocera_gow.runtime.selection import ImageSelection


class Deployment:
    """Operate only one explicitly selected deployment and fixed production identity."""

    def __init__(self, root: Path, *, home: Path = HOME, config: Path = CONFIG) -> None:
        """Validate deployment isolation and retain fixed native/config identities."""
        if not root.is_absolute() or root == Path("/") or ".." in root.parts:
            fail("an explicit absolute deployment root is required")
        if root == home or root in home.parents or home in root.parents:
            fail("deployment root overlaps native home")
        if root == PROTECTED or root in PROTECTED.parents or PROTECTED in root.parents:
            fail("deployment root overlaps protected state")
        self.root: Path
        self.home: Path
        self.config: Path
        self.root, self.home, self.config = root, home, config

    def ownership(self) -> dict[str, Json] | None:
        """Reject unrelated occupied or symlinked deployment roots before writes."""
        canonical(self.root)
        if not self.root.exists():
            return None
        marker = self.root / "deployment.json"
        canonical(marker)
        if not marker.is_file():
            fail("unrelated occupied deployment directory")
        value = record(decode(marker.read_text(encoding="utf-8")))
        if value.get("owner") != OWNER:
            fail("deployment ownership mismatch")
        return value

    def write_ownership(self, value: dict[str, Json]) -> None:
        """Persist only controlled deployment ownership metadata."""
        canonical(self.root)
        atomic_record(self.root / "deployment.json", value)

    def check_home(
        self, value: dict[str, Json] | None, selection: ImageSelection
    ) -> None:
        """Validate native state ownership and release without creating userdata."""
        canonical(self.home)
        protected = PROTECTED.resolve()
        if (
            self.home == protected
            or protected in self.home.parents
            or self.home in protected.parents
        ):
            fail("experiment home overlaps protected Batocera home")
        if self.home.exists():
            if (
                not value
                or not value.get("registered")
                or value.get("native_home") != str(self.home)
            ):
                fail("unowned occupied native experiment home")
            marker = self.home / ".gow-full-x86-state.json"
            canonical(marker)
            if (
                marker.exists()
                and record(decode(marker.read_text(encoding="utf-8"))).get("release")
                != selection.release
            ):
                fail("native home belongs to another release")

    def dispatch(self, request: dict[str, Json]) -> dict[str, Json]:
        """Execute one recognized JSON operation against validated owned paths."""
        action = text(request.get("action"))
        if action in {"read-beta-registration", "activate-beta-copy"}:
            transaction = BetaActivation(
                root=self.root,
                config=self.config,
                request=request,
                image_check=lambda: self.beta_image(request),
            )
            return (
                transaction.inspect()
                if action == "read-beta-registration"
                else transaction.activate()
            )
        if request.get("local") is not True:
            publication_request(request)
        value = self.ownership()
        if action == "prepare":
            return self.prepare(request, value)
        image = image_reference(request)
        if value is None or value.get("prepared_image") != image:
            fail("prepare the published image first")
        self.check_home(value, ImageSelection.from_record(request))
        if action == "read-registration":
            canonical(self.config)
            return {
                "config": self.config.read_text(encoding="utf-8"),
                "owned": bool(value.get("registered")),
                "ui_revision": ui_revision(),
                "native_home": str(self.home),
                "profiles": api("profiles"),
                "service": managed_wolf_snapshot(root=self.config.parent.parent),
            }
        if action == "activate":
            return self.activate(request, value)
        if action in {"inspect", "logs"}:
            return {
                "containers": [
                    self.inspect_container(
                        container, image, value, request, logs=action == "logs"
                    )
                    for container in containers()
                    if re.fullmatch(
                        r"WolfExperimental_[0-9a-fA-F-]{36}",
                        text(container.get("Name", "")).lstrip("/"),
                    )
                ]
            }
        if action == "write-diagnostics":
            filename = text(request.get("filename"))
            if filename not in {"remote-logs.json", "remote-session.json"}:
                fail("invalid owned diagnostic destination")
            diagnostic = record(sanitize(record(request.get("diagnostics"))))
            atomic_record(self.root / filename, diagnostic)
            return {"saved": True}
        message = "unknown remote operation"
        raise RemoteError(message)

    def beta_image(self, request: dict[str, Json]) -> dict[str, Json]:
        """Inspect a delivered image without pulling, running or creating state."""
        image = image_reference(request)
        values = sequence(
            decode(
                capture_fixed(
                    ["docker", "image", "inspect", image],
                    timeout=10,
                )
            )
        )
        if len(values) != 1:
            fail("exact delivered beta image is unavailable")
        actual = record(values[0])
        if actual.get("Id") != image:
            fail("delivered beta image identity differs")
        validate_prepared_image(actual, request)
        return actual

    def prepare(
        self, request: dict[str, Json], value: dict[str, Json] | None
    ) -> dict[str, Json]:
        """Verify selected image and prerequisites before recording prepared state."""
        selection = ImageSelection.from_record(request)
        self.check_home(value, selection)
        image = image_reference(request)
        revision = ui_revision()
        if not self.root.exists():
            canonical(self.root.parent)
            self.root.mkdir(mode=0o700)
        if value is None:
            value = {"owner": OWNER, "native_home": str(self.home), "registered": False}
            self.write_ownership(value)
        required = request.get("required_bytes")
        if not isinstance(required, int) or isinstance(required, bool) or required < 0:
            fail("invalid required image space")
        capacity = os.statvfs(self.root)
        if capacity.f_bavail * capacity.f_frsize < required:
            fail("insufficient remote space for experiment image")
        if request.get("local") is not True:
            pull_publication(request, image)
        actual = record(sequence(decode(docker("image", "inspect", image)))[0])
        if actual.get("Id") != request.get("image_id"):
            fail("remote image content differs from local build")
        validate_prepared_image(actual, request)
        docker(
            "run",
            "--rm",
            "--network",
            "none",
            "--entrypoint",
            "/opt/gow-full-x86/check-runtime.sh",
            image,
        )
        value.update(prepared_image=image, image_id=actual["Id"], ui_revision=revision)
        value.update(selection.record())
        self.write_ownership(value)
        return {
            "prepared": True,
            "ui_revision": revision,
            "native_home": str(self.home),
            "image": image,
        }

    def activate(
        self, request: dict[str, Json], value: dict[str, Json]
    ) -> dict[str, Json]:
        """Run the shared atomic transaction and require API recovery afterward."""
        canonical(self.config)
        if ui_revision() != request.get("ui_revision"):
            fail("installed Wolf UI changed during registration")

        def ownership(activated: bool) -> None:  # noqa: FBT001  # Required positional Callable[[bool], object] transaction callback.
            value.update(
                registered=True,
                activated=activated,
                registered_image=image_reference(request),
            )
            self.write_ownership(value)

        service = record(request.get("service"))
        if managed_wolf_snapshot(root=self.config.parent.parent) != service:
            fail("managed Wolf owner changed before registration")
        changed = activate_config(
            config_path=self.config,
            expected_config=text(request.get("expected_config")),
            text=text(request.get("config")),
            idle=idle,
            restart=lambda: restart_managed_wolf(
                service,
                root=self.config.parent.parent,
            ),
            ownership=ownership,
            retry_restart=not bool(value.get("activated")),
        )
        for _ in range(20):
            try:
                profiles = api("profiles")
                break
            except (RemoteError, OSError, TypeError, ValueError):
                time.sleep(1)
        else:
            fail("Wolf API did not recover after activation")
        return {
            "config": self.config.read_text(encoding="utf-8"),
            "profiles": profiles,
            "changed": changed,
        }

    def _validate_mounts(
        self, mounts: list[dict[str, Json]], request: dict[str, Json]
    ) -> None:
        """Validate automatic home ownership and protected-state mount isolation."""
        destinations = [text(mount["Destination"]) for mount in mounts]
        if len(destinations) != len(set(destinations)):
            fail("duplicate injected mount destinations")
        homes = [mount for mount in mounts if mount["Destination"] == "/home/retro"]
        if len(homes) != 1 or Path(text(homes[0]["Source"])).resolve() != self.home:
            fail("unexpected automatic app home")
        protected = PROTECTED.resolve()
        for mount in mounts:
            source = Path(text(mount["Source"])).resolve()
            if (
                source == protected
                or protected in source.parents
                or source in protected.parents
            ):
                fail("mount overlaps protected existing Batocera state")
        check_content_mounts(mounts, request)

    def inspect_container(
        self,
        container: dict[str, Json],
        image: str,
        value: dict[str, Json],
        request: dict[str, Json],
        *,
        logs: bool,
    ) -> dict[str, Json]:
        """Validate container ownership before collecting bounded diagnostics."""
        config = record(container.get("Config", {}))
        if (
            container.get("Image") != value.get("image_id")
            or config.get("Image") != image
        ):
            fail("runner prefix occupied by a different image")
        mounts = [record(item) for item in sequence(container.get("Mounts", []))]
        self._validate_mounts(mounts, request)
        host = record(container.get("HostConfig", {}))
        validate_security(host, mounts)
        env = dict(
            text(item).split("=", 1)
            for item in sequence(config.get("Env", []))
            if "=" in text(item)
        )
        state = record(container.get("State", {}))
        info: dict[str, Json] = {
            "name": text(container.get("Name", "")).lstrip("/"),
            "image": container["Image"],
            "state": state.get("Status"),
            "mounts": list(mounts),
            "environment": {
                key: env[key]
                for key in (
                    "PUID",
                    "PGID",
                    "XDG_RUNTIME_DIR",
                    "WAYLAND_DISPLAY",
                    "PULSE_SERVER",
                    "PULSE_SINK",
                    "PULSE_SOURCE",
                )
                if key in env
            },
            "ipc_mode": host.get("IpcMode"),
            "cap_add": host.get("CapAdd"),
            "devices": host.get("Devices"),
        }
        identifier = text(container["Id"])
        if state.get("Running"):
            info.update(
                runtime_diagnostics(identifier, env, ImageSelection.from_record(value))
            )
        if logs:
            output = capture(
                ["sudo", "-n", "docker", "logs", "--tail", "2000", identifier]
            )
            info["logs"] = output.stdout + output.stderr
        return record(sanitize(info))
