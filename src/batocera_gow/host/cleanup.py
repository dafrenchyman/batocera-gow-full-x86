"""Preview or explicitly apply guarded manual resource cleanup."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.records import NativeError
from batocera_gow.host.common import ProjectPaths, docker_command
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.retention.observation import AuthorizedUseObserver
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import RetentionPolicy
from batocera_gow.host.native.transport.local import LocalTransport
from batocera_gow.host.native.transport.sources import checked_source
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.output.docker_endpoint import pinned_output
from batocera_gow.host.output.errors import public_failure
from batocera_gow.host.output.image_endpoints import NativeImages
from batocera_gow.host.output.image_target import object_record
from batocera_gow.host.output.images import ImageCleanup
from batocera_gow.host.output.manual import (
    CATEGORIES,
    Cleanup,
    CleanupRequest,
    SettledStaging,
)
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SSHConfig

if TYPE_CHECKING:
    from batocera_gow.host.native.contracts import Transport


class Arguments(argparse.Namespace):
    """Typed public manual-cleanup inputs populated by argparse."""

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

    def __init__(self) -> None:
        """Initialize dynamic parser fields without sharing mutable selections."""
        super().__init__()
        self.project_root = Path()
        self.env_file = None
        self.category = []
        self.apply = False
        self.target = "local"
        self.host_root = None
        self.authorize_target = False
        self.authorized_target = None
        self.authorized_root = None
        self.history_root = None


def parse_arguments(argv: Sequence[str] | None = None) -> Arguments:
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
    parsed = Arguments()
    _ = parser.parse_args(args=argv, namespace=parsed)
    return parsed


def _authorized_ssh(ssh: SSHConfig, *, authorized: bool) -> SSHTransport:
    if not authorized:
        message = (
            "SSH cleanup requires fresh exact target/root authority, including preview"
        )
        raise NativeError(message)
    return SSHTransport(ssh, checked_source("remote_payload/native/request.py"))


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
            output, host_endpoint = pinned_output(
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
                    checked_source("remote_payload/native/request.py")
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
