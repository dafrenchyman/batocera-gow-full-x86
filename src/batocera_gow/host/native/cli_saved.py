"""Read-only native report, review and explicit recovery command handlers."""

import argparse
import json
import sys
import time
from collections.abc import Sequence
from importlib.resources import files
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.cli_arguments import IntegrationArguments
from batocera_gow.host.native.cli_configuration import cli_transport
from batocera_gow.host.native.reports.case_review import review_saved_case
from batocera_gow.host.native.reports.legacy_review import (
    GuestReviewInputs,
    review_mrboom_artifacts,
    review_xemu_artifacts,
    review_xenia_artifacts,
)
from batocera_gow.host.native.reports.matrix_contracts import XEMU_CASE, XENIA_CASE
from batocera_gow.host.native.reports.originals import read_reproduction_record
from batocera_gow.host.native.reports.public_summary import (
    export_public_summary,
    public_summary,
)
from batocera_gow.host.native.reports.retired import DiagnosticEvidenceExpiredError
from batocera_gow.host.native.reports.retirement_records import (
    RetirementIncompleteError,
)
from batocera_gow.host.native.reports.saved import (
    compose_saved_runs,
    validate_saved_run,
)
from batocera_gow.host.native.reports.saved_origins import saved_report_path
from batocera_gow.host.native.retention.policy import RetentionPolicy
from batocera_gow.host.native.retention.preview import preview_retention
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.settings import HostSettings


def _require_review_origin(origin: Path | None) -> Path:
    """Require one explicit canonical origin without selecting a fallback."""
    if origin is None:
        message = "Explicit canonical review origin is required"
        raise NativeError(message)
    return origin


def review_cli(args: "IntegrationArguments", parser: argparse.ArgumentParser) -> int:
    """Validate and publish an independent local review without native execution."""
    if args.review_case is not None and "/" in args.review_case:
        if (
            not args.reviewer
            or args.judgments is None
            or args.accept_capture
            or args.selectors
            or len(args.from_run) > 1
            or bool(args.from_run) == (args.review_report is not None)
        ):
            parser.error(
                "Canonical review needs one origin, reviewer and "
                "per-capture content judgments"
            )

        try:
            supplied = read_reproduction_record(args.judgments)
            judgments = supplied
            origin = args.from_run[0] if args.from_run else args.review_report
            origin = _require_review_origin(origin)
            reviewed = review_saved_case(
                report_path=origin,
                case_id=args.review_case,
                reviewer=args.reviewer,
                judgments=judgments,
            )
        except (NativeError, OSError, ValueError, KeyError) as error:
            sys.stderr.write(
                "Native content review refused (" + type(error).__name__ + ")\n"
            )
            return 2
        sys.stdout.write(str(reviewed) + "\n")
        return 0
    if (
        args.review_report is None
        or args.stock_manifest is None
        or not args.reviewer
        or args.review_case is None
        or (args.review_case in (XENIA_CASE, XEMU_CASE) and args.judgments is None)
        or (args.review_case in (XENIA_CASE, XEMU_CASE) and args.accept_capture)
        or (args.review_case == "mrboom-mrboom" and args.judgments is not None)
    ):
        parser.error(
            "Review requires report, stock manifest, reviewer, case and its judgments"
        )
    try:
        if args.review_case in (XENIA_CASE, XEMU_CASE):
            if args.judgments is None:
                parser.error("Guest review requires independent judgments")
            review = (
                review_xenia_artifacts
                if args.review_case == XENIA_CASE
                else review_xemu_artifacts
            )
            reviewed_path = review(
                inputs=GuestReviewInputs(
                    report_path=args.review_report,
                    stock_manifest=args.stock_manifest,
                    project_root=args.project_root,
                    read_current=validate_saved_run,
                ),
                reviewer=args.reviewer,
                judgments=read_reproduction_record(args.judgments),
            )
        else:
            reviewed_path = review_mrboom_artifacts(
                report_path=args.review_report,
                stock_manifest=args.stock_manifest,
                reviewer=args.reviewer,
                accepted=args.accept_capture,
                read_current=validate_saved_run,
            )
    except (NativeError, OSError, ValueError, KeyError) as error:
        sys.stderr.write("Native review refused: " + str(error) + "\n")
        return 2
    sys.stdout.write(str(reviewed_path / "report.json") + "\n")
    return 0


def recovery_cli(args: IntegrationArguments, parser: argparse.ArgumentParser) -> int:
    """Reconcile one explicit saved origin with fresh target and root authorization."""
    if len(args.from_run) != 1 or args.selectors:
        parser.error(
            "collect/cleanup require exactly one --from-run and accept no selectors"
        )
    # Explicit recovery borrows the coordinator only at its command boundary.
    from batocera_gow.host.native.recovery.operation import reconcile_run  # noqa: PLC0415

    overrides = {
        "BATOCERA_GOW_" + name: str(value)
        for name, value in (
            ("SSH_TARGET", args.ssh_target),
            ("SSH_IDENTITY_FILE", args.ssh_identity_file),
            ("HOST_ROOT", args.host_root),
        )
        if value is not None
    }
    settings = HostSettings.resolve(env_file=args.env_file, overrides=overrides)
    ssh = settings.ssh() if args.target == "ssh" else None
    root = settings.get("BATOCERA_GOW_HOST_ROOT", "/etc/wolf") or ""
    report = reconcile_run(
        args.from_run[0],
        operation=args.operation,
        transport=cli_transport(ssh),
        parent_transport=SSHTransport(
            ssh,
            files("batocera_gow.host.qualification.parent")
            .joinpath("remote.py")
            .read_text(encoding="utf-8"),
        )
        if ssh is not None
        else None,
        target=ssh.target if ssh is not None else "local",
        authorized_target=args.native_authorized_target,
        host_root=root,
        authorized_root=args.native_authorized_root,
        enabled=args.authorize_native,
        output_root=args.output,
        recovery_timeout_seconds=args.recovery_timeout_seconds,
    )
    sys.stdout.write(
        json.dumps(
            {
                "operation": report["operation"],
                "status": report["status"],
                "acceptance_complete": False,
                "test_execution_resumed": False,
            }
        )
        + "\n"
    )
    return 0 if report["status"] == "completed" else 1


def retention_summary(paths: Sequence[Path]) -> list[dict[str, object]]:
    """Show only disposition in the order of the explicit saved origins."""
    now = time.time()
    policy = RetentionPolicy()
    result: list[dict[str, object]] = []
    for path in paths:
        try:
            state = preview_retention(path.parent, policy=policy, now=now)
        except (NativeError, OSError, ValueError, TypeError):
            result.append({"eligibility": "unavailable", "retirement": None})
        else:
            retirement = state["retirement"]
            result.append(
                {
                    "eligibility": state["eligibility"],
                    "retirement": record(retirement)["status"]
                    if retirement is not None
                    else None,
                }
            )
    return result


def report_cli(args: IntegrationArguments, parser: argparse.ArgumentParser) -> int:
    """Compose explicit complete saved origins without granting native effects."""
    if not args.from_run or args.selectors:
        parser.error(
            "report requires explicit --from-run origins and --require selectors"
        )

    paths = [saved_report_path(path) for path in args.from_run]
    report: dict[str, object]
    if any(path.name == "progress.json" for path in paths):
        summary: dict[str, object] = {
            "status": "incomplete",
            "acceptance_complete": False,
            "foreground_context": "nonterminal",
        }
        report = summary
    else:
        selected = args.require or tuple(
            dict.fromkeys(
                text(record(row).get("case_id"))
                for path in paths
                for row in sequence(
                    record(json.loads(read_private_artifact(path))).get("cases")
                )
            )
        )
        try:
            report = compose_saved_runs(paths, require=selected)
        except (DiagnosticEvidenceExpiredError, RetirementIncompleteError):
            report = {"status": "incomplete", "acceptance_complete": False}
        summary = public_summary(report)
    if args.export_summary is not None:
        export_public_summary(args.export_summary, report)
    else:
        summary["diagnostic_retention"] = retention_summary(paths)
    sys.stdout.write(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return (
        0
        if summary.get("status") == "passed"
        and summary.get("acceptance_complete") is True
        else 1
    )
