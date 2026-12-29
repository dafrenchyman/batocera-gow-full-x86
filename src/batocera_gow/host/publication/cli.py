"""Publish verified images immutable-first, then policy-eligible release aliases."""

import argparse
import json
import sys
from contextlib import nullcontext
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.admission import application_preflight
from batocera_gow.host.publication.application_blobs import check_application
from batocera_gow.host.publication.application_chunks import (
    ApplicationChunks,
    application_lock,
)
from batocera_gow.host.publication.authentication import (
    RegistryAuthenticationError,
    anonymous_credentials,
    github_credentials,
    github_login,
)
from batocera_gow.host.publication.commands import DeliveryError, SystemRunner
from batocera_gow.host.publication.ghcr.clock import RESUMABLE_ATTEMPT_SECONDS
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.responses import WireError
from batocera_gow.host.publication.operation import Publisher
from batocera_gow.host.publication.policy import STOCK_BASE_REPOSITORY
from batocera_gow.host.publication.records import selected_output
from batocera_gow.host.publication.source import base_preflight
from batocera_gow.host.publication.stock.attempt import resumable_attempt
from batocera_gow.host.publication.stock.grant import admit_resumable
from batocera_gow.host.publication.stock.operation import StockPublisher
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record, text
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SettingsError


class Arguments(argparse.Namespace):
    """Typed publication command inputs."""

    dry_run: bool = False
    working_tree: bool = False
    github_auth: bool = False
    repository: str = REPOSITORY
    project_root: Path
    env_file: Path | None = None
    build_manifest: Path | None = None
    stock_base_record: Path | None = None
    verify_public: bool = False
    resumable_43: bool = False
    resumable_44: bool = False
    chunked: bool | None = None
    resumable_grant: Path | None = None
    resumable_encoder: Path | None = None

    def __init__(self) -> None:
        """Initialize the invocation-relative root without import-time I/O."""
        super().__init__()
        self.project_root = Path.cwd()


def _publication_arguments(args: Arguments) -> None:
    """Refuse incompatible role/consumer selections before authentication."""
    if args.verify_public and args.stock_base_record is None:
        message = "--verify-public requires --stock-base-record"
        raise DeliveryError(message)
    if args.stock_base_record is not None and (
        args.build_manifest is not None
        or args.repository not in {REPOSITORY, STOCK_BASE_REPOSITORY}
    ):
        message = (
            "Stock-base publication requires its separate package and producer record"
        )
        raise DeliveryError(message)
    resumable = args.resumable_43 or args.resumable_44
    if args.chunked and (
        args.stock_base_record is not None
        or args.repository != REPOSITORY
        or (not args.dry_run and not args.github_auth)
    ):
        message = (
            "Chunked application publication requires --github-auth outside dry run; "
            "use --no-chunked for Docker push"
        )
        raise DeliveryError(message)
    if resumable and (
        args.stock_base_record is None
        or args.verify_public
        or (not args.dry_run and (not args.github_auth or args.resumable_grant is None))
    ):
        selector = "--resumable-44" if args.resumable_44 else "--resumable-43"
        message = (
            f"{selector} requires an exact stock-base record and, outside dry run, "
            "--github-auth and a scoped --resumable-grant; verify public separately"
        )
        raise DeliveryError(message)
    if not resumable and (args.resumable_grant or args.resumable_encoder):
        message = (
            "Resumable evidence and encoder require --resumable-43 or --resumable-44"
        )
        raise DeliveryError(message)


def _base_exit(base_result: dict[str, Json]) -> int:
    sys.stdout.write(
        f"Stock-base publication {base_result['status']}: "
        f"{base_result['immutable_reference']}\n"
    )
    return 0 if base_result["status"] == "success" else 1


def _resume_base(
    args: Arguments,
    publisher: StockPublisher,
    runner: SystemRunner,
    plan: dict[str, Json],
) -> int:
    """Assemble the explicit exact route without changing default publication."""
    selected = args.stock_base_record
    if selected is None:
        message = "The resumable route requires a stock-base producer record"
        raise DeliveryError(message)
    prepared = admit_resumable(paths=publisher.paths, plan=plan, v44=args.resumable_44)
    if args.dry_run:
        plan.update(
            {"resumable_44" if args.resumable_44 else "resumable_43": True},
            upload_timeout_seconds=RESUMABLE_ATTEMPT_SECONDS,
            bulk_authority="not-checked",
        )
        if args.resumable_44:
            plan.update(
                expected_manifest_digest=prepared.digest,
                expected_manifest_bytes=len(prepared.manifest),
                expected_descriptors=[blob.record() for blob in prepared.descriptors],
            )
        sys.stdout.write(json.dumps(plan, indent=2) + "\n")
        return 0
    grant = args.resumable_grant
    if grant is None:
        message = "The resumable route requires a current scoped authorization record"
        raise DeliveryError(message)
    generation = publisher.paths.assert_local(
        text(record(plan["producer"])["verification"])
    ).parent.parent
    with (
        resumable_attempt(
            paths=publisher.paths,
            generation=generation,
            prepared=prepared,
            grant_path=grant,
            encoder=args.resumable_encoder,
            login=lambda clock: github_login(runner.bounded(clock), host="github.com"),
            v44=args.resumable_44,
        ) as (attempt, login),
        github_credentials(
            paths=publisher.paths,
            values=runner.environment,
            run=runner,
            enabled=True,
            login=login(),
        ) as environment,
    ):
        for inherited in (
            "DOCKER_AUTH_CONFIG",
            "GH_TOKEN",
            "GITHUB_TOKEN",
            "GH_ENTERPRISE_TOKEN",
            "GITHUB_ENTERPRISE_TOKEN",
        ):
            environment.pop(inherited, None)
        publisher.run = SystemRunner(publisher.paths, environment).bounded(
            attempt.clock
        )
        result = publisher.publish_stock_base(
            selected=selected, working_tree=args.working_tree, resumable=attempt
        )
    return _base_exit(result)


def _stock_command(
    *,
    args: Arguments,
    paths: ProjectPaths,
    runner: SystemRunner,
    settings: HostSettings,
) -> int:
    """Admit stock inputs before assembling authentication or write authority."""
    selected = args.stock_base_record
    if selected is None:
        message = "Stock-base publication requires its producer record"
        raise DeliveryError(message)
    output = paths.assert_local(selected).parent
    publisher = StockPublisher(paths=paths, output=output, runner=runner)
    plan = base_preflight(
        paths=paths, selected=selected, working_tree=args.working_tree
    )
    if args.resumable_43 or args.resumable_44:
        return _resume_base(args=args, publisher=publisher, runner=runner, plan=plan)
    if args.dry_run:
        sys.stdout.write(json.dumps(plan, indent=2) + "\n")
        return 0
    with github_credentials(
        paths=paths,
        values=settings.values,
        run=runner,
        enabled=args.github_auth,
    ) as environment:
        publisher.run = SystemRunner(paths, environment)
        if args.verify_public:
            with anonymous_credentials(paths, settings.values) as anonymous:
                result = publisher.publish_stock_base(
                    selected=selected,
                    working_tree=args.working_tree,
                    anonymous_runner=SystemRunner(paths, anonymous),
                )
        else:
            result = publisher.publish_stock_base(
                selected=selected, working_tree=args.working_tree
            )
    return _base_exit(result)


def main() -> int:
    """Assemble explicit local dependencies; publication never needs SSH settings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--working-tree",
        action="store_true",
        help="Publish a verified working-tree build selected by its build ID.",
    )
    parser.add_argument(
        "--github-auth",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Use gh credentials in a temporary private Docker configuration.",
    )
    parser.add_argument("--repository", default=REPOSITORY)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--env-file", type=Path)
    parser.add_argument(
        "--build-manifest",
        type=Path,
        help="Select retained exact-image build evidence instead of current output.",
    )
    args = Arguments()
    parser.add_argument(
        "--stock-base-record",
        type=Path,
        help="Select exact verified stock-base evidence.",
    )
    parser.add_argument(
        "--verify-public",
        action="store_true",
        help="Verify public visibility and isolated anonymous exact-base pull.",
    )
    resumable = parser.add_mutually_exclusive_group()
    _ = resumable.add_argument(
        "--resumable-43",
        action="store_true",
        help="Select the approved bounded route for the pinned 43.1 stock base only.",
    )
    _ = resumable.add_argument(
        "--resumable-44",
        action="store_true",
        help="Select the approved bounded route for the pinned 44/v3 stock base only.",
    )
    _ = resumable.add_argument(
        "--chunked",
        action=argparse.BooleanOptionalAction,
        help="Use bounded GHCR ranges for applications by default; disable for Docker.",
    )
    parser.add_argument(
        "--resumable-grant",
        type=Path,
        help="Private contemporaneous authority and live bulk-proof record.",
    )
    parser.add_argument(
        "--resumable-encoder",
        type=Path,
        help="Private offline-built exact Go gzip encoder, needed for missing layers.",
    )
    _ = parser.parse_args(namespace=args)
    if args.chunked is None:
        args.chunked = args.stock_base_record is None and not (
            args.resumable_43 or args.resumable_44
        )
    try:
        _publication_arguments(args)
        settings = HostSettings.resolve(env_file=args.env_file)
        paths = ProjectPaths(args.project_root)
        runner = SystemRunner(paths, settings.values)
        # Admission precedes authentication, including temporary credential writes.
        if args.stock_base_record is not None:
            return _stock_command(
                args=args, paths=paths, runner=runner, settings=settings
            )
        output = selected_output(paths, args.build_manifest)
        publisher = Publisher(paths=paths, output=output, runner=runner)
        plan = application_preflight(
            paths=paths, output=output, runner=runner, working_tree=args.working_tree
        )
        if args.chunked:
            check_application(paths, record(plan["producer"]))
        lock_scope = (
            application_lock(paths)
            if args.chunked and not args.dry_run
            else nullcontext()
        )
        with lock_scope as lock:
            login = (
                github_login(runner, host="github.com") if lock is not None else None
            )
            if lock is not None and login is not None:
                publisher.chunks = ApplicationChunks(
                    paths=paths, login=login, lock_fd=lock
                )
            with github_credentials(
                paths=paths,
                values=settings.values,
                run=runner,
                enabled=args.github_auth and not args.dry_run,
                login=login,
            ) as environment:
                publisher.run = SystemRunner(paths, environment)
                publisher.publish(
                    dry_run=args.dry_run,
                    repository=args.repository,
                    working_tree=args.working_tree,
                )
    except (
        DeliveryError,
        RegistryAuthenticationError,
        ResumeError,
        WireError,
        SettingsError,
    ) as error:
        sys.stderr.write(f"publication refused: {error}\n")
        return 1
    except (OSError, TypeError, ValueError, KeyError):
        sys.stderr.write(
            "publication refused: check build artifacts, source "
            "and configured resources\n"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
