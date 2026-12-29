"""Deliver ephemeral checked source for owned Wolf deployment operations."""

import argparse
import json
import sys
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.evidence import (
    DeliverySelection,
    build_artifact,
    publication,
)
from batocera_gow.host.deployment.operation import Remote
from batocera_gow.host.deployment.registration import RegistrationError
from batocera_gow.host.deployment.transport import SSHTransport
from batocera_gow.host.publication.commands import DeliveryError, SystemRunner
from batocera_gow.host.publication.records import selected_output
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SettingsError
from batocera_gow.runtime.emulators.media.roots import ContentRoots


def _configured_remote(
    settings: HostSettings,
    root: Path,
    *,
    local: bool,
    build_manifest: Path | None,
    template_copy: bool = False,
) -> Remote:
    """Assemble only remote operations, refusing missing explicit deployment roots."""
    deployment = settings.get("BATOCERA_GOW_DEPLOYMENT_ROOT")
    if not deployment:
        message = "BATOCERA_GOW_DEPLOYMENT_ROOT is required for remote operations"
        raise DeliveryError(message)
    paths = ProjectPaths(root, deployment_root=deployment)
    runner = SystemRunner(paths, settings.values)
    return Remote(
        transport=SSHTransport(
            config=settings.ssh(),
            paths=paths,
            deployment_root=deployment,
            runner=runner,
        ),
        paths=paths,
        runner=runner,
        content_roots=None
        if template_copy
        else ContentRoots.from_environment(settings.values),
        selection=DeliverySelection(local=local, build_manifest=build_manifest),
    )


_ALLOW_SESSION_INTERRUPTION = "--allow-session-interruption"


class Arguments(argparse.Namespace):
    """Typed remote command inputs, including explicit retained evidence."""

    prepare: bool = False
    register: bool = False
    inspect_session: bool = False
    collect_logs: bool = False
    local: bool = False
    dry_run: bool = False
    env_file: Path | None = None
    project_root: Path
    deployment_root: str | None = None
    ssh_target: str | None = None
    ssh_identity_file: str | None = None
    build_manifest: Path | None = None
    register_copy: bool = False
    allow_session_interruption: bool = False
    template_runner: str | None = None
    runner_name: str | None = None
    title: str | None = None

    def __init__(self) -> None:
        """Initialize the invocation-relative root without import-time I/O."""
        super().__init__()
        self.project_root = Path.cwd()


def _validate_copy_args(
    *, args: Arguments, parser: argparse.ArgumentParser, argv: list[str]
) -> None:
    if args.allow_session_interruption and (
        not args.register_copy or _ALLOW_SESSION_INTERRUPTION not in argv
    ):
        parser.error(
            f"Spell out {_ALLOW_SESSION_INTERRUPTION} "
            "and use it only with --register-copy"
        )
    if args.register_copy and (
        not args.local
        or not args.template_runner
        or not args.runner_name
        or not args.title
    ):
        parser.error(
            "--register-copy requires --local, --template-runner, "
            "--runner-name and --title"
        )
    if not args.register_copy and any(
        (args.template_runner, args.runner_name, args.title)
    ):
        parser.error("Template identity arguments belong only to --register-copy")


def _register_copy_cli(args: Arguments, remote: Remote) -> None:
    if args.template_runner is None or args.runner_name is None or args.title is None:
        message = "Explicit beta template and new runner identity required"
        raise DeliveryError(message)
    result = remote.register_template(
        template_runner=args.template_runner,
        runner_name=args.runner_name,
        title=args.title,
        allow_session_interruption=args.allow_session_interruption,
    )
    sys.stdout.write(
        json.dumps(
            {
                "registered": True,
                "profile": "beta",
                "app_id": result["app_id"],
                "normal_startup_observed": False,
                "private_evidence": result["client_evidence"],
            }
        )
        + "\n"
    )


def main() -> int:
    """Resolve one invocation; local plans never require remote settings."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for action in (
        "prepare",
        "register",
        "register-copy",
        "inspect-session",
        "collect-logs",
    ):
        group.add_argument("--" + action, action="store_true")
    parser.add_argument(
        "--local",
        action="store_true",
        help="Use an already loaded verified image, without GHCR.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate local image evidence only, without SSH.",
    )
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--build-manifest",
        type=Path,
        help="Select exact retained build and its matching publication evidence.",
    )
    parser.add_argument("--deployment-root")
    parser.add_argument("--ssh-target")
    parser.add_argument("--ssh-identity-file")
    parser.add_argument("--template-runner")
    parser.add_argument("--runner-name")
    parser.add_argument("--title")
    parser.add_argument(
        _ALLOW_SESSION_INTERRUPTION,
        action="store_true",
        help="With --register-copy only, allow the managed restart to disconnect "
        "active Wolf sessions.",
    )
    args = Arguments()
    argv = sys.argv[1:]
    _ = parser.parse_args(args=argv, namespace=args)
    overrides = {
        key: value
        for key, value in {
            "BATOCERA_GOW_SSH_TARGET": args.ssh_target,
            "BATOCERA_GOW_SSH_IDENTITY_FILE": args.ssh_identity_file,
            "BATOCERA_GOW_DEPLOYMENT_ROOT": args.deployment_root,
        }.items()
        if value is not None
    }
    try:
        _validate_copy_args(args=args, parser=parser, argv=argv)
        settings = HostSettings.resolve(env_file=args.env_file, overrides=overrides)
        paths = ProjectPaths(args.project_root)
        # Local planning reads only public artifacts; it never resolves SSH or media.
        if args.dry_run:
            output = selected_output(paths, args.build_manifest)
            if args.local:
                build_artifact(output)
            else:
                publication(output, project_root=paths.root)
            sys.stdout.write(
                "Local delivery plan only; no SSH or remote mutation performed.\n"
            )
            return 0
        remote = _configured_remote(
            settings=settings,
            root=args.project_root,
            local=args.local,
            build_manifest=args.build_manifest,
            template_copy=args.register_copy,
        )
        if args.prepare:
            remote.prepare()
        elif args.register:
            remote.register()
        elif args.register_copy:
            _register_copy_cli(args, remote)
        else:
            remote.inspect(logs=args.collect_logs)
    except (DeliveryError, RegistrationError, SettingsError) as error:
        sys.stderr.write(f"remote operation refused: {error}\n")
        return 1
    except (OSError, TypeError, ValueError):
        sys.stderr.write(
            "remote operation refused: check configuration, owned paths "
            "and image evidence\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
