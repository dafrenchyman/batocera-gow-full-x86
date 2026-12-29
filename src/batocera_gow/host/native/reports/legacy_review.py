"""Publish independently reviewed native artifacts without changing raw history."""

import json
import uuid
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.reports.limits import LIMITS
from batocera_gow.host.native.reports.matrix_contracts import XEMU_CASE, XENIA_CASE
from batocera_gow.host.native.reports.retired import refuse_new_review
from batocera_gow.host.native.reports.review_admission import (
    mrboom_review_qualification,
    prepare_guest_review,
    prepare_mrboom_review,
)
from batocera_gow.host.native.reports.review_originals import (
    NATIVE_REPORT_SCHEMA,
    capture_origins,
    read_review_stock_inventory,
)
from batocera_gow.host.native.retention.protection import protect_evidence
from batocera_gow.host.native.retention.review import review_artifacts
from batocera_gow.host.qualification.signatures import NativeObservations, Qualification

if TYPE_CHECKING:
    from batocera_gow.host.native.context import RunContext


@dataclass(frozen=True)
class GuestReviewInputs:
    """Bind the original report, selected stock catalog and current saved reader."""

    report_path: Path
    stock_manifest: Path
    project_root: Path
    read_current: Callable[[Path], dict[str, object]]


def review_mrboom_artifacts(
    report_path: Path,
    stock_manifest: Path,
    *,
    reviewer: str,
    accepted: Sequence[str],
    read_current: Callable[[Path], dict[str, object]],
) -> Path:
    """Publish separately reviewed evidence locally without touching raw history."""
    with protect_evidence((report_path,), exclusive=True):
        refuse_new_review(report_path.parent)
        reviewed, blobs = prepare_mrboom_review(
            report_path=report_path,
            stock_inventory=read_review_stock_inventory(stock_manifest),
            reviewer=reviewer,
            accepted=accepted,
            read_current=read_current,
        )
        probe = record(json.loads(blobs["mrboom-mrboom-emulator-probe.json"]))
        qualified, observations = mrboom_review_qualification(reviewed, probe)
        return _publish_native_review(
            report_path=report_path,
            name="mrboom-mrboom",
            reviewed=reviewed,
            blobs=blobs,
            qualified=qualified,
            observations=observations,
        )


def review_xenia_artifacts(
    inputs: GuestReviewInputs,
    *,
    reviewer: str,
    judgments: dict[str, object],
) -> Path:
    """Publish independently reviewed fresh/cold proof without native operations."""
    report_path = inputs.report_path
    stock_manifest = inputs.stock_manifest
    project_root = inputs.project_root
    read_current = inputs.read_current
    with protect_evidence((report_path,), exclusive=True):
        refuse_new_review(report_path.parent)
        reviewed, blobs, qualified, observations = prepare_guest_review(
            report_path=report_path,
            stock_inventory=read_review_stock_inventory(stock_manifest),
            reviewer=reviewer,
            name=XENIA_CASE,
            judgments=judgments,
            project_root=project_root,
            read_current=read_current,
        )
        return _publish_native_review(
            report_path=report_path,
            name=XENIA_CASE,
            reviewed=reviewed,
            blobs=blobs,
            qualified=qualified,
            observations=observations,
        )


def review_xemu_artifacts(
    inputs: GuestReviewInputs,
    *,
    reviewer: str,
    judgments: dict[str, object],
) -> Path:
    """Publish selected-guest xemu review only after all native gates replay."""
    report_path = inputs.report_path
    stock_manifest = inputs.stock_manifest
    project_root = inputs.project_root
    read_current = inputs.read_current
    with protect_evidence((report_path,), exclusive=True):
        refuse_new_review(report_path.parent)
        reviewed, blobs, qualified, observations = prepare_guest_review(
            report_path=report_path,
            stock_inventory=read_review_stock_inventory(stock_manifest),
            name=XEMU_CASE,
            reviewer=reviewer,
            judgments=judgments,
            project_root=project_root,
            read_current=read_current,
        )
        return _publish_native_review(
            report_path=report_path,
            name=XEMU_CASE,
            reviewed=reviewed,
            blobs=blobs,
            qualified=qualified,
            observations=observations,
        )


def _publish_native_review(  # noqa: PLR0913 - keep raw, derived and exact qualification authorities explicit.
    *,
    report_path: Path,
    name: str,
    reviewed: dict[str, object],
    blobs: dict[str, bytes],
    qualified: Qualification,
    observations: NativeObservations,
) -> Path:
    """Use one private review publication transaction for every reviewed case."""
    reviewed_bytes = json.dumps(reviewed, indent=2, sort_keys=True).encode() + b"\n"
    origins = capture_origins(reviewed)
    with ExitStack() as stack:
        context: RunContext | None = None
        if reviewed.get("schema") == NATIVE_REPORT_SCHEMA:
            artifacts, context = stack.enter_context(
                review_artifacts(report_path, name)
            )
        else:
            artifacts = stack.enter_context(
                Artifacts(report_path.parent, uuid.uuid4().hex)
            )
        for artifact_name, data in blobs.items():
            artifacts.put_relative(origins[artifact_name].as_posix(), data)
        artifacts.put("original-report.json", read_private_artifact(report_path))
        if reviewed.get("schema") == NATIVE_REPORT_SCHEMA:
            for value in sequence(reviewed.get("service_health_observations", [])):
                relative = Path(text(value))
                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                    or not relative.parts
                ):
                    message = "Reviewed health origin escapes its original run"
                    raise NativeError(message)
                artifacts.put_relative(
                    relative.as_posix(),
                    read_private_artifact(report_path.parent / relative),
                )
            original_context = read_private_artifact(
                report_path.parent / "run-context.json"
            )
            artifacts.put("original-run-context.json", original_context)
        artifacts.put(
            name + "-qualification.json",
            json.dumps(
                {
                    "schema": 1,
                    "report": "report.json",
                    "qualification": asdict(qualified),
                    "observations": asdict(observations),
                    "limits": LIMITS,
                },
                indent=2,
                sort_keys=True,
            ).encode()
            + b"\n",
        )
        artifacts.put("report.json", reviewed_bytes)
        if context is not None:
            context.settled(
                text(reviewed.get("status")),
                cleanup_complete=True,
                keep_foreground=True,
            )
        return artifacts.path
