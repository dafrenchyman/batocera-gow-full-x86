# pyright: reportImportCycles=false
# Native upload and run import this assembly only after initialization.
# Manual cleanup borrows those transports and their saved recovery owner;
# importing the assembly never invokes a workflow.
"""Preview or explicitly apply guarded manual resource cleanup."""

import argparse
import json
import sys
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

from batocera_gow.host.cleanup_errors import (
    build_output_summary,
    cleanup_summary,
    private_cleanup_failure,
    public_failure,
)
from batocera_gow.host.cleanup_images import ImageCleanup, NativeImages
from batocera_gow.host.cleanup_target import object_record, read_record
from batocera_gow.host.common import ProjectPaths, docker_command
from batocera_gow.host.integration_recovery import (
    StagingTarget,
    preview_settled_staging,
    sweep_settled_staging,
)
from batocera_gow.host.integration_results import failure_record
from batocera_gow.host.integration_retention import (
    AuthorizedUseObserver,
    DiagnosticRetention,
    RetentionPolicy,
)
from batocera_gow.host.native_artifacts import Artifacts, retention_registration
from batocera_gow.host.native_freshness import BuildSnapshot
from batocera_gow.host.native_integration import SSHTransport, Transport
from batocera_gow.host.native_local import LocalTransport
from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.native_request import exchange
from batocera_gow.host.output_retention import OutputRetention
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SSHConfig

CATEGORIES = ("diagnostics", "staging", "build-outputs", "images")
_MAX_HISTORY_DEPTH = 32
_MAX_HISTORY_ENTRIES = 4096


@dataclass(frozen=True)
class CleanupRequest:
    """An explicit category union, never authority supplied by a saved preview."""

    categories: tuple[str, ...] = CATEGORIES
    apply: bool = False

    def __post_init__(self) -> None:
        """Normalize selections in stable order and reject unknown categories."""
        requested = set(self.categories or CATEGORIES)
        if not requested.issubset(CATEGORIES):
            message = "Unknown cleanup category"
            raise ValueError(message)
        object.__setattr__(
            self,
            "categories",
            tuple(category for category in CATEGORIES if category in requested),
        )


def registered_directories(history_root: Path) -> list[Path]:
    """Discover only genuine original registrations, without adopting old names."""
    if history_root.is_symlink():
        message = "Diagnostic history root is redirected"
        raise ValueError(message)
    if not history_root.exists():
        return []
    directories: list[Path] = []
    pending = [(history_root, 0)]
    while pending:
        parent, depth = pending.pop()
        names = sorted(parent.iterdir())
        if (
            depth > _MAX_HISTORY_DEPTH
            or len(names) > _MAX_HISTORY_ENTRIES
            or len(directories) > _MAX_HISTORY_ENTRIES
        ):
            message = "Owned history discovery exceeds its finite bound"
            raise ValueError(message)
        for child in names:
            if (
                child.is_symlink()
                or not child.is_dir()
                or not (child / "artifact-owner.json").exists()
            ):
                continue
            retention_registration(child)
            directories.append(child)
            pending.append((child, depth + 1))
    return sorted(directories, key=lambda path: (-len(path.parts), str(path)))


class StagingOwner(Protocol):
    """Original settled-run staging, separate from container-stopping recovery."""

    def run(self, directory: Path, *, apply: bool) -> dict[str, object]:
        """Preview or sweep one registered run with fresh authority."""
        ...


class SettledStaging:
    """Assemble the existing recovery owner's non-stopping settled sweep."""

    def __init__(
        self,
        *,
        transport: Transport | None,
        target: str,
        host_root: str | None,
        output: OutputRetention,
    ) -> None:
        """Borrow current target authority; never replay saved grants."""
        self.transport = transport
        self.target = target
        self.host_root = host_root
        self.output = output

    def run(self, directory: Path, *, apply: bool) -> dict[str, object]:
        """Require explicit interrupted-run recovery before any sweep mutation."""
        if not apply:
            return preview_settled_staging(directory)
        if self.transport is None or self.host_root is None:
            return {
                "directory": str(directory),
                "status": "deferred",
                "reason": "fresh-target-root-authority-required",
            }
        return sweep_settled_staging(
            directory,
            target=StagingTarget(
                transport=self.transport, target=self.target, host_root=self.host_root
            ),
            references=self.output.references,
            output_root=self.output.root / "output/diagnostics/cleanup",
        )


class Cleanup:
    """Sequence selected maintained owners; preview performs no mutation."""

    def __init__(
        self,
        *,
        output: OutputRetention,
        diagnostics: DiagnosticRetention | None,
        staging: StagingOwner | None,
        images: ImageCleanup | None,
        history_root: Path | None = None,
    ) -> None:
        """Borrow category owners assembled at the command boundary."""
        self.output = output
        self.diagnostics = diagnostics
        self.staging = staging
        self.images = images
        self.history_root = (
            history_root or output.root / "output/diagnostics/integration"
        )

    def _diagnostics(self, *, apply: bool) -> dict[str, object]:
        if self.diagnostics is None:
            return {"status": "deferred", "reason": "diagnostic-owner-unavailable"}
        if apply and self.history_root.exists():
            resources = self.diagnostics.workflow_pass(self.history_root)
        else:
            resources = [
                self.diagnostics.preview(directory)
                for directory in registered_directories(self.history_root)
            ]
        return {
            "status": "preview"
            if not apply
            else "complete"
            if all(row.get("status") == "retired" for row in resources)
            else "deferred",
            "resources": resources,
        }

    def _staging(self, *, apply: bool) -> dict[str, object]:
        if self.staging is None:
            return {"status": "deferred", "reason": "staging-owner-unavailable"}
        resources = []
        directories = registered_directories(self.history_root)
        # Each outer run owns and validates its complete declared child set.
        for directory in directories:
            if any(parent in directories for parent in directory.parents):
                continue
            try:
                resources.append(self.staging.run(directory, apply=apply))
            except (OSError, NativeError, ValueError, TypeError) as error:
                resources.append(
                    {
                        "directory": str(directory),
                        "status": "deferred",
                        "reason": "unsafe-or-unavailable-original-staging",
                        "failure": private_cleanup_failure(
                            failure_record("cleanup:staging", error), error
                        ),
                    }
                )
        return {
            "status": "preview"
            if not apply
            else "complete"
            if all(row.get("status") == "complete" for row in resources)
            else "deferred",
            "resources": resources,
        }

    def _category(self, category: str, *, apply: bool) -> dict[str, object]:
        if category == "diagnostics":
            return self._diagnostics(apply=apply)
        if category == "staging":
            return self._staging(apply=apply)
        if category == "build-outputs":
            if not apply:
                return self.output.preview()
            with self.output.locked():
                return self.output.settle()
        if self.images is None:
            return {
                "status": "deferred",
                "reason": "image-target-authority-unavailable",
            }
        return self.images.apply() if apply else self.images.preview()

    def run(self, request: CleanupRequest) -> dict[str, object]:
        """Rediscover each category and publish only allowlisted console decisions."""
        results: dict[str, dict[str, object]] = {}
        publisher = (
            Artifacts(self.output.root / "output/diagnostics/cleanup", uuid.uuid4().hex)
            if request.apply
            else nullcontext()
        )
        with publisher as artifacts:
            for category in request.categories:
                try:
                    results[category] = self._category(category, apply=request.apply)
                except (OSError, ValueError, TypeError, RuntimeError) as error:
                    results[category] = {
                        "status": "deferred",
                        "reason": "unsafe-or-incomplete-observation",
                        "failure": private_cleanup_failure(
                            failure_record("cleanup:" + category, error), error
                        ),
                    }
            report: dict[str, object] = {
                "schema": 1,
                "mode": "apply" if request.apply else "preview",
                "allocated_bytes_reclaimed": None,
            }
            if artifacts is not None:
                name = "cleanup-private.json"
                parts = json.JSONEncoder(sort_keys=True).iterencode(
                    {**report, "categories": results}
                )
                artifacts.put_stream(name, (part.encode() for part in parts))
                report["private_receipt"] = str(artifacts.path / name)
        report["categories"] = {
            category: (
                build_output_summary(result)
                if category == "build-outputs"
                else cleanup_summary(result)
            )
            for category, result in results.items()
        }
        return report


class Arguments(argparse.Namespace):
    """Typed public manual-cleanup inputs."""


class _ParsedArguments(Protocol):
    """Attributes populated by argparse after a successful cleanup parse."""

    project_root: Path
    env_file: Path | None
    category: list[str]
    apply: bool
    target: str
    host_root: str | None
    authorize_target: bool
    authorized_target: str | None
    authorized_root: str | None
    history_root: Path | None


def parse_arguments(argv: Sequence[str] | None = None) -> _ParsedArguments:
    """Parse categories and explicit authority without touching project output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--category", choices=CATEGORIES, action="append", default=[])
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply selected eligible resources; default: read-only preview",
    )
    parser.add_argument("--target", choices=("local", "ssh"), default="local")
    parser.add_argument(
        "--host-root",
        help="Existing exact resource root; no root is allocated or adopted",
    )
    parser.add_argument(
        "--authorize-target",
        action="store_true",
        help="Fresh authority for the exact --authorized-target/--authorized-root",
    )
    parser.add_argument("--authorized-target")
    parser.add_argument("--authorized-root")
    parser.add_argument(
        "--history-root",
        type=Path,
        help="Explicit existing registered diagnostic history, not legacy adoption",
    )
    # argparse populates the declared fields on the concrete dynamic namespace.
    parsed = parser.parse_args(args=argv, namespace=Arguments())
    return cast("_ParsedArguments", cast("object", parsed))


def _docker_option(argument: str, arguments: Iterator[str]) -> tuple[str, str] | None:
    kinds = {"--host": "host", "-H": "host", "--context": "context", "-c": "context"}
    if argument in kinds:
        value = next(arguments, None)
        if not value:
            msg = "Docker routing option has no value"
            raise NativeError(msg)
        return kinds[argument], value
    for prefix, kind in (
        ("--host=", "host"),
        ("-H", "host"),
        ("--context=", "context"),
        ("-c", "context"),
    ):
        if argument.startswith(prefix):
            value = argument[len(prefix) :]
            if not value:
                msg = "Docker routing option has no value"
                raise NativeError(msg)
            return kind, value
    return None


def _docker_route(command: Sequence[str]) -> tuple[list[str], str | None, bool]:
    """Separate only Docker's routing options from the existing command prefix."""
    prefix: list[str] = []
    host: str | None = None
    context = False
    arguments = iter(command)
    for argument in arguments:
        option = _docker_option(argument, arguments)
        if option is None:
            prefix.append(argument)
            continue
        kind, value = option
        if kind == "host":
            if host is not None:
                msg = "Multiple Docker hosts are not cleanup authority"
                raise NativeError(msg)
            host = value
        else:
            context = True
    if host is not None and context:
        msg = "Conflicting Docker routing options are not cleanup authority"
        raise NativeError(msg)
    return prefix, host, context


def local_docker_endpoint(
    command: Sequence[str], environment: Mapping[str, str]
) -> str:
    """Resolve the actual configured local endpoint before any cleanup scan.

    Explicit CLI host/context options and Docker's environment precedence are
    honored. A remote context is refused, never replaced by root's default.
    """
    _prefix, explicit_host, explicit_context = _docker_route(command)
    endpoint = (
        explicit_host
        if explicit_host is not None
        else (
            environment.get("DOCKER_HOST")
            if not explicit_context and not environment.get("DOCKER_CONTEXT")
            else None
        )
    )
    if endpoint is None:
        result = exchange(
            command=[
                *command,
                "context",
                "inspect",
                "--format",
                "{{json .Endpoints.docker.Host}}",
            ],
            payload=b"",
            timeout=15.0,
            environment=environment,
            max_response_bytes=1024 * 1024,
        )
        if result.facts.get("returncode") != 0:
            msg = "Configured Docker endpoint visibility is unavailable"
            raise NativeError(msg)
        value: object = json.loads(result.stdout)
        if not isinstance(value, str):
            msg = "Configured Docker endpoint is unresolved"
            raise NativeError(msg)
        endpoint = value
    if not endpoint.startswith("unix:///"):
        msg = "Local cleanup refuses remote Docker endpoints"
        raise NativeError(msg)
    socket = Path(endpoint.removeprefix("unix://")).resolve(strict=True)
    if not socket.is_socket():
        msg = "Local Docker endpoint is not an observed Unix socket"
        raise NativeError(msg)
    return "unix://" + str(socket)


def _pinned_output(
    root: Path, command: list[str], environment: Mapping[str, str]
) -> tuple[OutputRetention, str]:
    """Use the same verified Unix endpoint for all local cleanup owners."""
    endpoint = local_docker_endpoint(command, environment)
    prefix, _host, _context = _docker_route(command)
    effective = dict(environment)
    effective.pop("DOCKER_CONTEXT", None)
    effective["DOCKER_HOST"] = endpoint
    output = OutputRetention(
        root=root, docker=[*prefix, "--host", endpoint], environment=effective
    )
    return output, endpoint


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
        output, _endpoint = _pinned_output(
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


def _authorized_ssh(ssh: SSHConfig, *, authorized: bool) -> SSHTransport:
    if not authorized:
        message = (
            "SSH cleanup requires fresh exact target/root authority, including preview"
        )
        raise NativeError(message)
    return SSHTransport(
        ssh, Path(__file__).with_name("native_remote.py").read_text(encoding="utf-8")
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Resolve one invocation without environment synchronization or implicit SSH."""
    args = parse_arguments(argv)
    try:
        root = ProjectPaths(args.project_root.resolve()).root
        settings = HostSettings.resolve(env_file=args.env_file)
        environment = dict(settings.values)
        request = CleanupRequest(categories=tuple(args.category), apply=args.apply)
        command = docker_command(environment)
        has_local_inputs = (root / "output").exists() or (
            args.history_root is not None and args.history_root.exists()
        )
        needs_host_docker = has_local_inputs or (
            args.target == "local" and "images" in request.categories
        )
        if needs_host_docker:
            output, host_endpoint = _pinned_output(
                root=root, command=command, environment=environment
            )
        else:
            output = OutputRetention(root=root, docker=command, environment=environment)
            host_endpoint = None
        transport: Transport | None = None
        target = "local"
        authority = (
            args.authorize_target
            and args.host_root is not None
            and args.host_root == args.authorized_root
        )
        endpoint = host_endpoint if args.target == "local" else None
        if args.target == "ssh":
            ssh = settings.ssh()
            target = ssh.target
            authority = authority and args.authorized_target == target
            transport = _authorized_ssh(ssh, authorized=authority)
        else:
            authority = authority and args.authorized_target == "local"
            if "images" in request.categories or authority:
                transport = LocalTransport(
                    Path(__file__)
                    .with_name("native_remote.py")
                    .read_text(encoding="utf-8")
                )
        observer = AuthorizedUseObserver(
            references=output.references,
            request=transport.request if transport is not None and authority else None,
            target=target if authority else None,
            target_kind=args.target if authority else None,
            host_root=args.host_root if authority else None,
        )
        diagnostics = DiagnosticRetention(
            policy=RetentionPolicy(), references=output.references, observe=observer
        )
        staging = SettledStaging(
            transport=transport if authority else None,
            target=target,
            host_root=args.host_root if authority else None,
            output=output,
        )
        images = None
        if transport is not None and "images" in request.categories:
            images = ImageCleanup(
                output=output,
                history_root=args.history_root,
                endpoint=NativeImages(
                    exchange=transport.request,
                    request={
                        "target_kind": args.target,
                        "target": target,
                        "host_root": args.host_root,
                        "cleanup_endpoint": endpoint,
                        "cleanup_observation_authorized": args.target == "local"
                        or authority,
                        "cleanup_authorized": args.apply
                        and (args.target == "local" or authority),
                        "cleanup_authorized_root": args.authorized_root
                        if authority
                        else None,
                        "api_socket": settings.get(
                            "BATOCERA_GOW_API_SOCKET", "/var/run/wolf/wolf.sock"
                        ),
                    },
                ),
            )
        result = Cleanup(
            output=output,
            diagnostics=diagnostics,
            staging=staging,
            images=images,
            history_root=args.history_root,
        ).run(request)
        sys.stdout.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
        categories = object_record(result["categories"])
        return (
            1
            if args.apply
            and any(
                object_record(item).get("status") != "complete"
                for item in categories.values()
            )
            else 0
        )
    except (OSError, NativeError, ValueError, TypeError, RuntimeError) as error:
        sys.stderr.write(
            "cleanup refused: "
            + json.dumps(
                public_failure(failure_record("cleanup-command", error), error),
                sort_keys=True,
            )
            + "\n"
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
