"""Assemble native sessions and retain preparation failures before target effects."""

import json
import os
import signal
import sys
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.common import docker_command
from batocera_gow.host.native.artifacts.emergency import retain_emergency_failure
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.cli_arguments import IntegrationArguments
from batocera_gow.host.native.cli_configuration import (
    cli_configuration,
    cli_settings,
    cli_transport,
    resolve_cli_settings,
)
from batocera_gow.host.native.configuration import Budgets
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.delivery.archive import (
    IMAGE_BYTE_CEILING,
    image_byte_limit,
)
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.output.workflow import WorkflowCleanup
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.qualification.execution_context import (
    observe as observe_host_context,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.emulators.media.models import MediaError

if TYPE_CHECKING:
    from batocera_gow.host.native.session import NativeSession


def _cli_invocation_context(args: IntegrationArguments) -> dict[str, object]:
    """Describe requested policy without promoting unobserved inputs to authority."""
    return {
        "run_id": uuid.uuid4().hex,
        "selectors": list(args.selectors),
        "mode": args.mode,
        "effective_debug": "1" if args.debug == "on" else "0",
        "debug_source": "integration-cli",
        "stage": "preparation",
        "actions_began": False,
        "image": None,
        "build_id": None,
        "selection": None,
        "target": None,
        "target_identity": None,
        "host_root": None,
        "host_execution_context": None,
    }


def _cli_failure_summary(operation: str, error: BaseException) -> dict[str, object]:
    """Expose attribution and errno, never original text, operands or environment."""
    return {
        "operation": operation,
        "class": type(error).__name__,
        "errno": error.errno if isinstance(error, OSError) else None,
    }


def _publish_cli_preparation_failure(
    *,
    error: BaseException,
    operation: str,
    context: RunContext | None,
    envelope: dict[str, object],
) -> None:
    """Retain the primary cause, with independent private publication if necessary."""
    envelope["last_entered"] = operation
    public: dict[str, object] = {
        "status": "failed",
        "failure": _cli_failure_summary(operation, error),
        "hint": "Check native invocation inputs; inspect the private failure context",
    }
    publication_failures: list[dict[str, object]] = []
    private_context: Path | None = None
    if context is not None:
        try:
            context.failed(operation=operation, error=error)
            context.settled("failed", cleanup_complete=True)
            private_context = context.artifacts.path / "run-context.json"
        except (NativeError, OSError, ValueError, TypeError) as publication:
            publication_failures.append(
                failure_record("publish-preparation", publication)
            )
        finally:
            context.close()
    if private_context is None:
        try:
            retained = retain_emergency_failure(
                primary_failure=failure_record(operation, error),
                publication_failure=(
                    publication_failures[0] if publication_failures else None
                ),
                original_run=(
                    Path(text(envelope["artifact_directory"]))
                    if "artifact_directory" in envelope
                    else None
                ),
                last_context=context.state if context is not None else envelope,
                preparation={"status": "failed", "actions_began": False},
            )
            private_context = retained / "foreground-failure.json"
        except (NativeError, OSError, ValueError, TypeError) as publication:
            publication_failures.append(
                failure_record("publish-independent-preparation", publication)
            )
    if private_context is not None:
        public["private_failure_context"] = str(private_context)
    else:
        public["private_failure_context_unavailable"] = True
        public["hint"] = (
            "Private evidence publication failed; check local evidence storage"
        )
    if publication_failures:
        public["publication_failures"] = [
            {key: failure.get(key) for key in ("operation", "class", "errno")}
            for failure in publication_failures
        ]
    sys.stderr.write(json.dumps(public, sort_keys=True) + "\n")


def _require_cli_authorization(*, authorized: bool) -> None:
    """Require explicit native opt-in before reading target configuration."""
    if not authorized:
        message = "Explicit --authorize-native is required before target effects"
        raise NativeError(message)


def prepare_image_cli(args: IntegrationArguments) -> int:
    """Prepare one exact image over SSH and report delivery after settlement."""
    # Session assembly is deferred until an execution command is selected.
    from batocera_gow.host.native.preparation.opening import open_native_session  # noqa: PLC0415

    operation = "resolve-settings"
    run_id = uuid.uuid4().hex
    receipt: Path | None = None
    try:
        settings = cli_settings(args)
        operation = "validate-image-byte-limit"
        image_byte_limit(
            int(
                settings.get("BATOCERA_GOW_IMAGE_BYTE_LIMIT", str(IMAGE_BYTE_CEILING))
                or ""
            )
        )
        root = args.project_root.resolve()
        output = Path(
            settings.get("BATOCERA_GOW_OUTPUT")
            or root / "output/diagnostics/integration"
        )
        receipt = output.absolute() / run_id / "run-context.json"
        operation = "prepare-image"
        with open_native_session(
            settings=settings,
            project_root=root,
            authorized_target=args.native_authorized_target,
            authorized_root=args.native_authorized_root,
            enabled=args.authorize_native,
            worker_environment=os.environ,
            session_required=False,
            run_id=run_id,
            retire_obsolete_images=args.retire_obsolete_images,
        ) as session:
            operation = "finalize-image-preparation"
    except (NativeError, MediaError, OSError, ValueError, TypeError) as error:
        if receipt is not None and receipt.is_file():
            sys.stderr.write(
                json.dumps(
                    {
                        "run_id": run_id,
                        "status": "failed",
                        "failure": _cli_failure_summary(operation, error),
                        "private_failure_context": str(receipt),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        else:
            _publish_cli_preparation_failure(
                error=error,
                operation=operation,
                context=None,
                envelope={"run_id": run_id, "stage": "preparation"},
            )
        return 2

    return _report_image_preparation(session)


def _report_image_preparation(session: "NativeSession") -> int:
    """Reduce delivery independently of the empty runtime-case aggregate."""
    report = session.finish()
    preparation = record(report["preparation"])
    reused = preparation.get("reused")
    delivered = (
        session.prepared
        and preparation.get("status") == "passed"
        and type(reused) is bool
    )
    cleanup = report["cleanup_complete"] is True
    evidence = report["evidence_complete"] is True
    passed = delivered and cleanup and evidence
    summary = {
        "run_id": session.artifacts.path.name,
        "image": session.snapshot.image,
        "build_id": session.snapshot.build_id,
        "status": "passed" if passed else "failed",
        "delivery": ("reused" if reused is True else "loaded") if delivered else None,
        "cleanup_complete": cleanup,
        "evidence_complete": evidence,
        "private_evidence": str(
            session.artifacts.path / "image-preparation-private.json"
        ),
        "private_context": str(session.artifacts.path / "run-context.json"),
    }
    sys.stdout.write(json.dumps(summary, sort_keys=True) + "\n")
    return 0 if passed else 1


def _local_workflow_cleanup(
    args: IntegrationArguments, settings: HostSettings, snapshot: BuildSnapshot
) -> "WorkflowCleanup | None":
    """Assemble local cleanup only after the run's selected build is admitted."""
    if args.target != "local":
        return None

    if args.build_manifest is None or args.stock_manifest is None:
        message = "Local cleanup requires the verified build and stock manifests"
        raise NativeError(message)
    return WorkflowCleanup.configured(
        settings=settings,
        snapshot=snapshot,
        manifest=args.build_manifest,
        stock=args.stock_manifest,
    )


def run_cli(args: IntegrationArguments, budgets: Budgets) -> int:
    """Commit private invocation context before fallible native preparation."""
    # Session assembly is deferred until an execution command is selected.
    from batocera_gow.host.native.session import NativeSession  # noqa: PLC0415

    envelope = _cli_invocation_context(args)
    context: RunContext | None = None
    artifacts: Artifacts | None = None
    operation = "authorize-native"
    try:
        try:
            _require_cli_authorization(authorized=args.authorize_native)
            operation = "resolve-settings"
            settings = cli_settings(args)
            args.output = Path(
                settings.get("BATOCERA_GOW_OUTPUT")
                or args.project_root / "output/diagnostics/integration"
            )
            operation = "allocate-private-context"
            artifacts = Artifacts(args.output, text(envelope["run_id"]))
            envelope["artifact_directory"] = str(artifacts.path)
            context = RunContext(artifacts, envelope)
            operation = "observe-host-context"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            envelope["host_execution_context"] = observe_host_context()
            context.state["host_execution_context"] = envelope["host_execution_context"]
            context.completed(operation)
            operation = "resolve-native-settings"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            ssh, roots = resolve_cli_settings(args, settings)
            context.completed(operation)
            operation = "verify-selected-build"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            config, snapshot, _selections = cli_configuration(
                args=args, budgets=budgets, roots=roots, settings=settings
            )
            context.completed(operation)
            operation = "assemble-native-session"
            context.entered(
                operation=operation, stage="preparation", case_id=None, facts={}
            )
            transport = cli_transport(ssh)
            cleanup = _local_workflow_cleanup(
                args=args, settings=settings, snapshot=snapshot
            )
            artifacts.put(
                "invocation-preparation.json",
                json.dumps(context.state, sort_keys=True).encode() + b"\n",
            )
            context.close()
            envelope.update(context.state)
            context = None
            session = NativeSession(
                snapshot=snapshot,
                config=config,
                transport=transport,
                images=DockerImages(docker_command(settings.values)),
                artifacts=artifacts,
                workflow_cleanup=cleanup,
            )
        except (NativeError, MediaError, OSError, ValueError) as error:
            _publish_cli_preparation_failure(
                error=error, operation=operation, context=context, envelope=envelope
            )
            return 2
        return _execute_cli_session(args=args, session=session)
    finally:
        if context is not None:
            context.close()
        if artifacts is not None:
            artifacts.close()


def _execute_cli_session(
    *, args: IntegrationArguments, session: "NativeSession"
) -> int:
    """Execute the prepared canonical owner with borrowed signal handlers."""
    run_id = session.artifacts.path.name

    cancel_signal: int | None = None

    def interrupted(signum: int, _frame: object) -> None:
        nonlocal cancel_signal
        cancel_signal = signum
        raise InterruptedError("Operator signal " + str(signum))

    previous = {
        s: signal.signal(s, interrupted) for s in (signal.SIGINT, signal.SIGTERM)
    }
    try:
        with session:
            session.run(*args.selectors)
        report = session.finish()
        sys.stdout.write(
            json.dumps(
                {
                    "run_id": run_id,
                    "status": report["status"],
                }
            )
            + "\n"
        )
        if cancel_signal is not None:
            return 128 + cancel_signal
        return 0 if report["status"] == "passed" else 1
    except BaseException:
        if session.emergency_contexts:
            sys.stderr.write(
                json.dumps(
                    {
                        "run_id": run_id,
                        "status": "failed",
                        "private_failure_contexts": [
                            str(path) for path in session.emergency_contexts
                        ],
                    }
                )
                + "\n"
            )
        raise
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        session.context.close()
