"""List or execute canonical native selectors through the installed command."""

import argparse
import json
import sys
from collections.abc import Sequence

from batocera_gow.common.records import NativeError, number
from batocera_gow.host.native.cli_arguments import IntegrationArguments, argument_parser
from batocera_gow.host.native.cli_configuration import (
    NoApplicableCasesError,
    require_cli_applicability,
)
from batocera_gow.host.native.cli_execution import prepare_image_cli, run_cli
from batocera_gow.host.native.cli_saved import (
    recovery_cli,
    report_cli,
    retention_summary,
    review_cli,
)
from batocera_gow.host.native.configuration import Budgets
from batocera_gow.host.native.reports.saved_origins import saved_report_path
from batocera_gow.host.native_request import MAX_RECOVERY_TIMEOUT_SECONDS
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION, resolve_selectors
from batocera_gow.runtime.selection import profile_selection


def _dispatch_cli(args: IntegrationArguments, parser: argparse.ArgumentParser) -> int:
    """Dispatch authorized operations before attempting case selection."""
    if args.operation in ("collect", "cleanup"):
        return recovery_cli(args, parser)
    if args.operation == "report":
        return report_cli(args, parser)
    if args.operation == "prepare-image":
        _require_prepare_image_args(args, parser)
        return prepare_image_cli(args)
    selection = profile_selection(args.image_profile or "batocera-v43.1-generic")
    definitions = resolve_selectors(args.selectors or ("all",))
    if args.operation == "list":
        saved = (
            {
                "diagnostic_retention": retention_summary(
                    [saved_report_path(path) for path in args.from_run]
                )
            }
            if args.from_run
            else {}
        )
        sys.stdout.write(
            json.dumps(
                {
                    "manifest_version": MANIFEST_VERSION,
                    **selection.record(),
                    "cases": [case.record(selection) for case in definitions],
                    "native_effects": False,
                    **saved,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        return 0
    if not args.selectors:
        parser.error("run requires SELECTOR...")
    if args.image_profile is not None:
        require_cli_applicability(selection=selection, definitions=definitions)
    budgets = Budgets(
        **{
            name: number(getattr(args, name + "_seconds"))
            for name in Budgets().as_dict()
        }
    )
    return run_cli(args, budgets)


def _require_prepare_image_args(
    args: IntegrationArguments, parser: argparse.ArgumentParser
) -> None:
    """Require deliberate image selection and permission flags before settings."""
    if args.selectors or args.mode != "packaged" or args.image_profile is not None:
        parser.error("prepare-image selects an image only through --build-manifest")
    if args.target != "ssh":
        parser.error("prepare-image requires an SSH target")
    if args.build_manifest is None:
        parser.error("prepare-image requires an explicit --build-manifest")
    if not (
        args.authorize_native
        and args.native_authorized_target
        and args.native_authorized_root
    ):
        parser.error(
            "prepare-image requires --authorize-native, "
            "--native-authorized-target and --native-authorized-root"
        )


def main(argv: Sequence[str] | None = None) -> int:
    """List or execute canonical selectors; obsolete launch tiers are gone."""
    args = IntegrationArguments()
    parser = argument_parser(args)
    _ = parser.parse_args(args=argv, namespace=args)
    if args.retire_obsolete_images and args.operation != "prepare-image":
        parser.error(
            "--retire-obsolete-images belongs to prepare-image (upload-image.sh)"
        )
    if args.operation != "report" and (
        args.require is not None or args.export_summary is not None
    ):
        parser.error("--require and --export-summary belong to report")
    if args.recovery_timeout_seconds is not None:
        if args.operation != "cleanup" or args.target != "ssh":
            parser.error(
                "--recovery-timeout-seconds is only for SSH cleanup --from-run"
            )
        if not 0 < args.recovery_timeout_seconds <= MAX_RECOVERY_TIMEOUT_SECONDS:
            parser.error(
                "--recovery-timeout-seconds requires positive finite seconds "
                f"up to {MAX_RECOVERY_TIMEOUT_SECONDS}"
            )
    if args.operation == "review":
        return review_cli(args, parser)
    try:
        return _dispatch_cli(args, parser)
    except NoApplicableCasesError as error:
        sys.stderr.write(str(error) + "\n")
        return 2
    except (NativeError, MediaError, OSError, ValueError) as error:
        message = (
            "Unknown integration selector"
            if isinstance(error, ValueError)
            and str(error).startswith("Unknown integration selector:")
            else "Native invocation failed ("
            + type(error).__name__
            + "); check operation inputs"
        )
        sys.stderr.write(message + "\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
