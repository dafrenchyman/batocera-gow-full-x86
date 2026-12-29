"""Publish maintained reconciliation evidence over an isolated image history."""

import uuid
from pathlib import Path

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.output.records import atomic_record
from tests.integration.local.cleanup.image_fixtures import (
    ImageStore,
    actual_image,
    image_build,
)
from tests.integration.local.native.operations.recovery_fixtures import (
    FilesystemTransport,
)


def publish_fixture_reconciliation(
    tmp_path: Path, *, operation: str
) -> tuple[Path, Path, Path, ImageStore]:
    """Use the maintained reconciliation producer over an isolated target."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    host = tmp_path / "host"
    host.mkdir(mode=0o700)
    history = tmp_path / "reconciliations"
    transport = FilesystemTransport()
    with Artifacts(tmp_path / "original-history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": old["image_id"],
                "build_id": old["build_id"],
                "target": transport.target,
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host),
            },
        )
        context.settled("interrupted", cleanup_complete=False)
        original = artifacts.path / "run-context.json"
        before = original.read_bytes()
    result = reconcile_run(
        directory=original.parent,
        operation=operation,
        transport=transport,
        target=transport.target,
        authorized_target=transport.target,
        host_root=str(host),
        authorized_root=str(host),
        enabled=True,
        output_root=history,
        recovery_timeout_seconds=3 if operation == "cleanup" else None,
    )
    assert result["status"] == "completed"
    assert original.read_bytes() == before
    return history, Path(str(result["artifact_directory"])), original, store
