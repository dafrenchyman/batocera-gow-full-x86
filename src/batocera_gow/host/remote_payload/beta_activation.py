"""Checked current-beta copy and one managed-service activation transaction."""

import base64
import copy
import json
import os
import re
import stat
import time
import tomllib
from collections.abc import Callable
from pathlib import Path

from batocera_gow.host.native_remote import (
    StorageAdmissionError,
    admit_storage,
    storage_observation,
)
from batocera_gow.host.remote_payload.activation import activate_config
from batocera_gow.host.remote_payload.activity import (
    ActivityError,
    list_payload,
    require_idle,
)
from batocera_gow.host.remote_payload.beta_template import (
    beta_copy_plan,
    validate_beta_copy,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.managed_wolf import (
    ManagedServiceError,
    capture_fixed,
    managed_wolf_snapshot,
    restart_managed_wolf,
)

_CONFIG_BYTES = 4 * 1024**2
_API_SECONDS = 30
_POLL_SECONDS = 0.25
_PRIVATE_MODE = 0o600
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


def _beta_activity_list(endpoint: str) -> list[Json]:
    observed = decode(
        capture_fixed(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--max-time",
                "10",
                "--unix-socket",
                "/var/run/wolf/wolf.sock",
                "http://localhost/api/v1/" + endpoint,
            ],
            timeout=12,
        )
    )
    rows = list_payload(observed, endpoint)
    if (
        isinstance(observed, dict) and observed.get("success", True) is not True
    ) or any(not isinstance(row, dict) for row in rows):
        message = "Unrecognized or failed Wolf activity response"
        raise ActivityError(message)
    return rows


def _beta_runners() -> list[dict[str, Json]]:
    message = "Complete runner activity observation is unavailable"
    identifiers = capture_fixed(
        ["docker", "ps", "-aq", "--no-trunc"], timeout=10
    ).split()
    remaining = set(identifiers)
    if len(remaining) != len(identifiers) or any(
        re.fullmatch(r"[a-f0-9]{64}", value) is None for value in identifiers
    ):
        raise BetaActivationError(message)
    if not identifiers:
        return []
    containers = [
        record(value)
        for value in sequence(
            decode(capture_fixed(["docker", "inspect", *identifiers], timeout=10))
        )
    ]
    for container in containers:
        identifier, name, state = (
            container.get("Id"),
            container.get("Name"),
            container.get("State"),
        )
        if (
            not isinstance(identifier, str)
            or identifier not in remaining
            or not isinstance(name, str)
            or not name.lstrip("/")
            or not isinstance(state, dict)
            or not isinstance(state.get("Running"), bool)
            or not isinstance(state.get("Paused"), bool)
        ):
            raise BetaActivationError(message)
        remaining.remove(identifier)
    if remaining:
        raise BetaActivationError(message)
    return containers


def _check_beta_activity(*, allow_session_interruption: bool) -> None:
    """Require complete observations even when busy state is permitted."""
    sessions = _beta_activity_list("sessions")
    lobbies = _beta_activity_list("lobbies")
    containers = _beta_runners()
    if not allow_session_interruption:
        require_idle(sessions, lobbies, containers)


class BetaActivationError(RuntimeError):
    """A checked copy, original observation or managed activation failed closed."""


class _CataloguePendingError(BetaActivationError):
    """The restarted catalogue has not yet exposed the new app."""


def beta_failure(error: BaseException) -> dict[str, Json]:
    """Keep original private typed/process/storage facts, never a public summary."""
    return {
        "class": type(error).__name__,
        "message": str(error),
        "errno": error.errno if isinstance(error, OSError) else None,
        "facts": record(error.facts)
        if isinstance(error, (ManagedServiceError, StorageAdmissionError))
        else None,
    }


def beta_image_identity(value: dict[str, Json]) -> dict[str, Json]:
    """Keep the complete loaded configuration and ordered RootFS identity."""
    image = text(value.get("Id"))
    config, rootfs = record(value.get("Config")), record(value.get("RootFS"))
    if (
        re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None
        or value.get("Architecture") != "amd64"
        or value.get("Os") != "linux"
        or rootfs.get("Type") != "layers"
        or not sequence(rootfs.get("Layers"))
        or config.get("Entrypoint")
        != [
            "/usr/bin/python3",
            "/opt/gow-full-x86/startup.py",
            "--",
            "/opt/gow-full-x86/entrypoint.sh",
        ]
        or config.get("Cmd") != ["/opt/gow-full-x86/frontend.sh"]
    ):
        message = "Beta exposure requires the exact ordinary image startup contract"
        raise BetaActivationError(message)
    return {key: value[key] for key in ("Id", "Config", "RootFS", "Architecture", "Os")}


def beta_profiles() -> Json:
    """Query only the selected installation's fixed catalogue socket."""
    return decode(
        capture_fixed(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--max-time",
                "10",
                "--unix-socket",
                "/var/run/wolf/wolf.sock",
                "http://localhost/api/v1/profiles",
            ],
            timeout=12,
        )
    )


def beta_image_references() -> list[Json]:
    """Retain the complete daemon reference catalogue without hashing image bodies."""
    output = capture_fixed(
        [
            "docker",
            "image",
            "ls",
            "--all",
            "--no-trunc",
            "--digests",
            "--format",
            "{{json .}}",
        ],
        timeout=10,
    )
    references: set[tuple[str, str, str, str]] = set()
    for line in output.splitlines():
        value = record(decode(line))
        identifier = text(value.get("ID"))
        if re.fullmatch(r"sha256:[a-f0-9]{64}", identifier) is None:
            message = "Complete protected image references are unavailable"
            raise BetaActivationError(message)
        references.add(
            (
                identifier,
                text(value.get("Repository")),
                text(value.get("Tag")),
                text(value.get("Digest")),
            )
        )
    if not references:
        message = "Complete protected image references are unavailable"
        raise BetaActivationError(message)
    return [list(value) for value in sorted(references)]


def _write_private(path: Path, data: bytes) -> None:
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, _PRIVATE_MODE
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _bounded_config(value: Json) -> str:
    document = text(value)
    if len(document) > _CONFIG_BYTES or len(document.encode()) > _CONFIG_BYTES:
        message = "Beta configuration exceeds its finite byte limit"
        raise BetaActivationError(message)
    return document


def _read_config(path: Path) -> str:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            message = "Beta configuration must remain a regular file"
            raise BetaActivationError(message)
        return _bounded_config(stream.read(_CONFIG_BYTES + 1).decode("utf-8"))


def _config_pin(path: Path) -> dict[str, Json]:
    if path.resolve(strict=True) != path:
        message = "Beta configuration must be a canonical regular file"
        raise BetaActivationError(message)
    info = path.stat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_size > _CONFIG_BYTES
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o022
    ):
        message = "Beta configuration ownership or size is unsupported"
        raise BetaActivationError(message)
    return {
        "device": info.st_dev,
        "inode": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "size": info.st_size,
        "mtime_ns": info.st_mtime_ns,
        "ctime_ns": info.st_ctime_ns,
        "xattrs": {
            name: base64.b64encode(os.getxattr(path, name)).decode("ascii")
            for name in os.listxattr(path)
        },
    }


def _profile_rows(value: Json) -> list[Json]:
    if isinstance(value, dict) and value.get("success", True) is not True:
        message = "Wolf catalogue observation is not successful"
        raise BetaActivationError(message)
    rows = record(value).get("profiles") if isinstance(value, dict) else value
    return sequence(rows)


def _admit_catalogue(before: Json, after: Json, app: dict[str, Json]) -> str:
    baseline = _profile_rows(before)
    profiles = copy.deepcopy(_profile_rows(after))
    found: list[dict[str, Json]] = []
    wanted = record(app["runner"])
    for index, value in enumerate(profiles):
        profile = record(value)
        retained: list[Json] = []
        for item in sequence(profile.get("apps", [])):
            candidate = record(item)
            runner = record(candidate.get("runner", {}))
            if (
                candidate.get("title") == app["title"]
                or runner.get("name") == wanted["name"]
            ):
                if (
                    profile.get("id") != "beta"
                    or {key: candidate.get(key) for key in app} != app
                ):
                    message = (
                        "Reloaded beta catalogue differs from the exact copied runner"
                    )
                    raise BetaActivationError(message)
                found.append(candidate)
            else:
                retained.append(item)
        if "apps" in profile:
            profile["apps"] = retained
        profiles[index] = profile
    if profiles != baseline or len(found) > 1:
        message = (
            "Reload changed protected profiles or duplicated the new beta identity"
        )
        raise BetaActivationError(message)
    if not found:
        message = "Restarted catalogue has not exposed the new beta entry"
        raise _CataloguePendingError(message)
    identifier = text(found[0].get("id"))
    if not identifier or not identifier.isdecimal():
        message = "Wolf did not derive an observable beta API app identity"
        raise BetaActivationError(message)
    return identifier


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
        pin = _config_pin(self.config)
        before = _read_config(self.config)
        beta_copy_plan(record(tomllib.loads(before)), **self._arguments())
        _check_beta_activity(allow_session_interruption=self.allow_session_interruption)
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
                    "config": {"bytes": 2 * _CONFIG_BYTES, "inodes": 4},
                },
            },
        )
        return record({"observations": observations, "admission": admission})

    def _record(self, stage: str) -> None:
        self.journal["stage"] = stage
        temporary = self.root / "activation-private.json.partial"
        _write_private(temporary, (json.dumps(self.journal, indent=2) + "\n").encode())
        temporary.replace(self.root / "activation-private.json")
        _sync_directory(self.root)

    def _fresh(
        self, before: str, pin: dict[str, Json], service: dict[str, Json]
    ) -> None:
        if _read_config(self.config) != before or _config_pin(self.config) != pin:
            message = "Original beta configuration changed before atomic activation"
            raise BetaActivationError(message)
        if managed_wolf_snapshot(root=self.config.parent.parent) != service:
            message = "Managed Wolf owner changed before atomic activation"
            raise BetaActivationError(message)
        _check_beta_activity(allow_session_interruption=self.allow_session_interruption)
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
        _write_private(backup, before.encode())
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
        _sync_directory(self.root)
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

    def _readback(
        self, app: dict[str, Json], expected_profiles: Json
    ) -> tuple[Json, str]:
        deadline = time.monotonic() + _API_SECONDS
        while True:
            try:
                profiles = beta_profiles()
                identifier = _admit_catalogue(expected_profiles, profiles, app)
            except (OSError, ManagedServiceError, _CataloguePendingError) as error:
                self.journal.setdefault("first_catalogue_failure", beta_failure(error))
                if time.monotonic() >= deadline:
                    raise
                time.sleep(min(_POLL_SECONDS, deadline - time.monotonic()))
            else:
                return profiles, identifier

    def activate(self) -> dict[str, Json]:
        """Compare, back up, atomically append, restart once and read back."""
        before, transformed = (
            _bounded_config(self.request.get("expected_config")),
            _bounded_config(self.request.get("config")),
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
            _write_private(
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
            if not changed or _read_config(self.config) != transformed:
                message = "Atomic beta configuration readback differs"
                raise BetaActivationError(message)
            after_pin = _config_pin(self.config)
            if any(
                after_pin[key] != pin[key] for key in ("uid", "gid", "mode", "xattrs")
            ):
                message = "Beta activation changed protected configuration metadata"
                raise BetaActivationError(message)
            if beta_image_references() != self.request.get("image_references"):
                message = "Managed activation changed protected image references"
                raise BetaActivationError(message)
            profiles, identifier = self._readback(app, baseline_profiles)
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
