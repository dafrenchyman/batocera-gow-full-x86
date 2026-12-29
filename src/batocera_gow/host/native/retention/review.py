"""One review publication lifetime sharing the original physical quota owner."""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.reports.retirement_records import read_retention_record
from batocera_gow.host.native.retention.workflow import workflow_retention


@contextmanager
def review_artifacts(
    source: Path, case_id: str
) -> Iterator[tuple[Artifacts, "RunContext"]]:
    """Create a durable review workflow sharing original physical quotas."""
    original = read_retention_record(source.parent / "run-context.json")
    with (
        Artifacts.reopen_retention(source.parent) as parent,
        Artifacts(
            root=parent.path,
            run_id=uuid.uuid4().hex,
            parent=parent,
            case_id=parent.case_id or parent.path.name,
        ) as artifacts,
    ):
        context = RunContext(
            artifacts,
            {
                **{
                    key: original.get(key)
                    for key in (
                        "image",
                        "build_id",
                        "selection",
                        "inventory",
                        "selectors",
                        "target",
                        "target_kind",
                        "target_identity",
                        "local_namespace",
                        "host_root",
                        "configuration",
                        "mode",
                    )
                },
                "shared_run_report": original.get("shared_run_report"),
                "review_source_case": case_id,
                "review_source_report": str(source.absolute()),
                "owned_requests": {},
                "case_directories": [],
                "parent_case_directories": [],
            },
        )
        context.entered(
            "review-copy",
            stage="review",
            case_id=case_id,
            facts={"source": str(source.absolute())},
        )
        workflow_retention(
            artifacts=artifacts,
            project_root=Path.cwd(),
            environment=os.environ,
        )
        try:
            yield artifacts, context
            workflow_retention(
                artifacts=artifacts,
                project_root=Path.cwd(),
                environment=os.environ,
            )
        except BaseException as error:
            try:
                context.failed("review", error)
                context.settled("failed", cleanup_complete=True)
            except (OSError, NativeError) as checkpoint_error:
                error.add_note(
                    "Review failure checkpoint was not published: "
                    + type(checkpoint_error).__name__
                )
            raise
        finally:
            context.close()
