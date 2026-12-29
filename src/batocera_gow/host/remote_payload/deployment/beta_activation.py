"""Checked current-beta copy and one managed-service activation transaction."""

import json
import os
import re
import stat
import tomllib
from collections.abc import Callable
from pathlib import Path

from batocera_gow.common.storage import admit_storage, storage_observation
from batocera_gow.host.remote_payload.deployment.activation import activate_config
from batocera_gow.host.remote_payload.deployment.beta_config import (
    CONFIG_BYTES,
    bounded_config,
    config_pin,
    read_config,
    sync_directory,
    write_private,
)
from batocera_gow.host.remote_payload.deployment.beta_observation import (
    BetaActivationError,
    beta_failure,
    beta_image_identity,
    beta_image_references,
    beta_profiles,
    check_beta_activity,
    read_beta_catalogue,
)
from batocera_gow.host.remote_payload.deployment.beta_template import (
    beta_copy_plan,
    validate_beta_copy,
)
from batocera_gow.host.remote_payload.deployment.managed_wolf import (
    managed_wolf_snapshot,
    restart_managed_wolf,
)
from batocera_gow.host.remote_payload.json_data import Json, record, text

CURRENT_BETA_RUNNER = "WolfBatoceraV44Beta5dbd10c7_20261128"
BETA_PARENT = Path("/tmp")  # noqa: S108  # Fixed temporary namespace; each random root is exclusively created.
_REQUEST_FIELDS = frozenset(
    {
        "action",
        "deployment_root",
        "schema",
        "role",
        "transaction_id",
        "local",
        "allow_session_interruption",
        "image",
        "release",
        "cpu_variant",
        "display_backend",
        "adapter_revision",
        "build_id",
        "template_runner",
        "runner_name",
        "title",
        "image_identity",
        "config",
        "expected_config",
        "config_pin",
        "service",
        "expected_profiles",
        "image_references",
    }
)


class BetaActivation:
    """Own only a fresh private backup/receipt and the fixed beta config transaction."""

    def __init__(
        self,
        *,
        root: Path,
        config: Path,
        request: dict[str, Json],
        image_check: Callable[[], dict[str, Json]],
    ) -> None:
        """Borrow image admission; request data cannot choose effect paths."""
        if (
            root.parent != BETA_PARENT
            or re.fullmatch(r"gow-beta-[a-f0-9]{32}", root.name) is None
        ):
            message = "Beta activation requires its fresh exact temporary namespace"
            raise BetaActivationError(message)
        self.root = root
        self.config = config
        self.request = request
        self.image_check = image_check
        self.service_after: dict[str, Json] | None = None
        if (
            request.get("local") is not True
            or type(request.get("schema")) is not int
            or request.get("schema") != 1
            or request.get("role") != "current-beta-template-copy"
            or request.get("transaction_id") != root.name.removeprefix("gow-beta-")
            or request.get("template_runner") != CURRENT_BETA_RUNNER
            or request.get("release") != "44"
            or request.get("cpu_variant") != "v3"
            or request.get("display_backend") != "stock-labwc"
            or bool(request.keys() - _REQUEST_FIELDS)
            or request.get("deployment_root", str(root)) != str(root)
        ):
            message = "Explicit current-beta transaction identity is required"
            raise BetaActivationError(message)
        authorization = request.get("allow_session_interruption")
        if not isinstance(authorization, bool):
            message = "Session interruption authorization must be a boolean"
            raise BetaActivationError(message)
        self.allow_session_interruption: bool = authorization
        self.journal: dict[str, Json] = {
            "schema": 1,
            "status": "not-started",
            "image": request.get("image"),
            "allow_session_interruption": authorization,
        }

    def _arguments(self) -> dict[str, str]:
        return {
            "image": text(self.request.get("image")),
            "template_runner": text(self.request.get("template_runner")),
            "runner_name": text(self.request.get("runner_name")),
            "title": text(self.request.get("title")),
        }

    def _unused(self) -> Path:
        if self.root.exists() or self.root.is_symlink():
            message = "Beta activation namespace is already occupied"
            raise BetaActivationError(message)
        home = (
            self.config.parent.parent
            / "profile-data/beta"
            / text(self.request.get("runner_name"))
        )
        if home.resolve() != home or home.exists() or home.is_symlink():
            message = "New beta runner home is occupied or noncanonical"
            raise BetaActivationError(message)
        return home

    def _image(self) -> dict[str, Json]:
        actual = beta_image_identity(self.image_check())
        if actual != record(self.request.get("image_identity")):
            message = "Beta exposure image differs from the delivered complete identity"
            raise BetaActivationError(message)
        return actual

    def inspect(self) -> dict[str, Json]:
        """Observe the unique template, actual managed owner and protected refs."""
        pin = config_pin(self.config)
        before = read_config(self.config)
        beta_copy_plan(record(tomllib.loads(before)), **self._arguments())
        check_beta_activity(allow_session_interruption=self.allow_session_interruption)
        home = self._unused()
        capacity = self._capacity()
        return {
            "config": before,
            "config_pin": pin,
            "service": managed_wolf_snapshot(root=self.config.parent.parent),
            "profiles": beta_profiles(),
            "image_references": beta_image_references(),
            "image_identity": self._image(),
            "native_home": str(home),
            "storage": capacity,
            "schema": 1,
            "role": "current-beta-template-copy",
            "transaction_id": self.request["transaction_id"],
            "home_created": False,
        }

    def _capacity(self) -> dict[str, Json]:
        observations = {
            "state": storage_observation(self.root.parent),
            "config": storage_observation(self.config.parent),
        }
        admission = admit_storage(
            observations,
            {
                "beta-activation": {
                    "state": {"bytes": 64 * 1024**2, "inodes": 32},
                    "config": {"bytes": 2 * CONFIG_BYTES, "inodes": 4},
                },
            },
        )
        return record({"observations": observations, "admission": admission})

    def _record(self, stage: str) -> None:
        self.journal["stage"] = stage
        temporary = self.root / "activation-private.json.partial"
        write_private(temporary, (json.dumps(self.journal, indent=2) + "\n").encode())
        temporary.replace(self.root / "activation-private.json")
        sync_directory(self.root)

    def _fresh(
        self, before: str, pin: dict[str, Json], service: dict[str, Json]
    ) -> None:
        if read_config(self.config) != before or config_pin(self.config) != pin:
            message = "Original beta configuration changed before atomic activation"
            raise BetaActivationError(message)
        if managed_wolf_snapshot(root=self.config.parent.parent) != service:
            message = "Managed Wolf owner changed before atomic activation"
            raise BetaActivationError(message)
        check_beta_activity(allow_session_interruption=self.allow_session_interruption)
        self._image()
        home = (
            self.config.parent.parent
            / "profile-data/beta"
            / text(self.request.get("runner_name"))
        )
        if home.exists() or home.is_symlink() or home.resolve() != home:
            message = "New beta home became occupied before activation"
            raise BetaActivationError(message)

    def _backup(
        self, before: str, pin: dict[str, Json], service: dict[str, Json]
    ) -> None:
        self._fresh(before, pin, service)
        metadata = self.config.stat()
        backup = self.root / "config.toml.before"
        write_private(backup, before.encode())
        os.chown(backup, metadata.st_uid, metadata.st_gid)
        backup.chmod(stat.S_IMODE(metadata.st_mode))
        for name in os.listxattr(self.config):
            os.setxattr(backup, name, os.getxattr(self.config, name))
        os.utime(backup, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        descriptor = os.open(backup, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        sync_directory(self.root)
        self._record("backup-complete")

    def _ownership(self, activated: bool) -> None:  # noqa: FBT001  # Shared activation callback contract.
        self.journal["config_replaced"] = True
        self.journal["activated"] = activated
        self._record("service-restarted" if activated else "config-replaced")

    def _restart(self) -> dict[str, Json]:
        self.journal["restart"] = "entered"
        self._record("restart-entered")
        self.service_after = restart_managed_wolf(
            record(self.request.get("service")),
            root=self.config.parent.parent,
        )
        self.journal["restart"] = "completed"
        return self.service_after

    def activate(self) -> dict[str, Json]:
        """Compare, back up, atomically append, restart once and read back."""
        before, transformed = (
            bounded_config(self.request.get("expected_config")),
            bounded_config(self.request.get("config")),
        )
        app = validate_beta_copy(before, transformed, **self._arguments())
        pin, service = (
            record(self.request.get("config_pin")),
            record(self.request.get("service")),
        )
        home = self._unused()
        capacity = self._capacity()
        self._fresh(before, pin, service)
        baseline_profiles = self.request.get("expected_profiles")
        if (
            beta_profiles() != baseline_profiles
            or beta_image_references() != self.request.get("image_references")
        ):
            message = (
                "Catalogue or protected image references changed before activation"
            )
            raise BetaActivationError(message)
        self.root.mkdir(mode=0o700)
        self.journal.update(
            config_replaced=False, restart="not-entered", rollback="not-attempted"
        )
        self.journal.update(
            status="entered",
            runner_name=self.request.get("runner_name"),
            native_home=str(home),
            storage=capacity,
        )
        try:
            self._record("admitted")
            write_private(
                self.root / "baseline-private.json",
                (json.dumps(self.request, indent=2) + "\n").encode(),
            )
            changed = activate_config(
                config_path=self.config,
                expected_config=before,
                text=transformed,
                idle=lambda: self._fresh(before, pin, service),
                restart=self._restart,
                ownership=self._ownership,
                backup=lambda: self._backup(before, pin, service),
            )
            if not changed or read_config(self.config) != transformed:
                message = "Atomic beta configuration readback differs"
                raise BetaActivationError(message)
            after_pin = config_pin(self.config)
            if any(
                after_pin[key] != pin[key] for key in ("uid", "gid", "mode", "xattrs")
            ):
                message = "Beta activation changed protected configuration metadata"
                raise BetaActivationError(message)
            if beta_image_references() != self.request.get("image_references"):
                message = "Managed activation changed protected image references"
                raise BetaActivationError(message)
            profiles, identifier = read_beta_catalogue(
                app=app, expected_profiles=baseline_profiles, journal=self.journal
            )
            self.journal.update(status="completed", app_id=identifier)
            self._record("readback-complete")
            return {
                "config": transformed,
                "profiles": profiles,
                "app_id": identifier,
                "native_home": str(home),
                "home_created": False,
                "service": self.service_after,
                "changed": True,
                "backup": str(self.root / "config.toml.before"),
                "private_evidence": str(self.root / "activation-private.json"),
                "image_references_unchanged": True,
                "metadata_unchanged": True,
                "normal_startup_observed": False,
            }
        except (OSError, ValueError, TypeError, RuntimeError) as error:
            self.journal.update(status="failed", original_failure=beta_failure(error))
            self.journal["failed_stage"] = self.journal.get("stage")
            try:
                self._record("failed")
            except (OSError, ValueError, TypeError) as secondary:
                error.add_note(
                    "Private beta failure publication also failed: " + str(secondary)
                )
            raise
