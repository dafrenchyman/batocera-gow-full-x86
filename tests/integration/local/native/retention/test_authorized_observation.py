"""Fresh original-resource authority remains separate from saved allocation data."""

import json
from pathlib import Path

from batocera_gow.host.native.retention.observation import (
    AuthorizedUseObserver,
    UseObservation,
)
from tests.integration.local.native.retention.ownership_fixtures import (
    last_activity,
    owned,
    owner_policy,
)


def test_original_resource_observer_never_replays_saved_authority(
    tmp_path: Path,
) -> None:
    """Saved authority cannot authorize fresh original-resource inspection."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)

    def unauthorized(_request: dict[str, object], _timeout: float) -> dict[str, object]:
        message = "Saved context must not grant a target query"
        raise AssertionError(message)

    observer = AuthorizedUseObserver(
        references=retention.references,
        request=unauthorized,
        target="fresh-target",
        target_kind="ssh",
        host_root="/authorized-root",
    )
    context = json.loads((path / "run-context.json").read_bytes())
    context.update(
        target="old-target",
        target_kind="ssh",
        host_root="/old-root",
        cleanup_complete=True,
    )
    result = observer(path, context)
    assert result.complete is False
    assert result.protected == ("fresh-original-target-authority-unavailable",)


def test_resource_observer_keeps_original_allocation_and_saved_upload_separate(
    tmp_path: Path,
) -> None:
    """Host serialization never promotes a component callback to target proof."""
    path = owned(tmp_path)
    retention = owner_policy(tmp_path / "visibility", now=last_activity(path) + 259201)
    original: dict[str, object] = {
        "case_id": "original-allocation",
        "target": "fresh-target",
        "target_kind": "ssh",
        "host_root": "/authorized-root",
        "development_snapshot": None,
        "development_mounts": [],
        "retention_snapshot": None,
        "retention_resources": {"development_snapshot": None},
    }
    configuration = {
        "development_snapshot": "saved-snapshot",
        "development_mounts": [{"source": "saved-runtime", "target": "/runtime"}],
    }
    owner = {"case_id": "original-allocation", "configuration": configuration}
    snapshot = {"snapshot": "saved-snapshot", "pin": [1, 2, 3, 4, 5]}
    before = json.dumps(original, sort_keys=True)
    calls: list[dict[str, object]] = []

    def observe(request: dict[str, object], _timeout: float) -> dict[str, object]:
        calls.append(request)
        assert request["retention_original"] == original
        assert request["retention_upload"] == {"request": owner, "snapshot": snapshot}
        assert request["development_snapshot"] == configuration["development_snapshot"]
        assert request["development_mounts"] == configuration["development_mounts"]
        assert request["retention_snapshot"] == snapshot
        return {"complete": False, "protected": ["component-is-not-target-proof"]}

    context = json.loads((path / "run-context.json").read_bytes())
    context.update(
        target="fresh-target",
        target_kind="ssh",
        host_root="/authorized-root",
        retention_originals=[original],
        retention_snapshot=snapshot,
        owned_requests={"image-reservation": owner},
    )
    observer = AuthorizedUseObserver(
        references=retention.references,
        request=observe,
        target="fresh-target",
        target_kind="ssh",
        host_root="/authorized-root",
    )
    result = observer(path, context)
    assert len(calls) == 1
    assert result == UseObservation(
        complete=False, protected=("component-is-not-target-proof",)
    )
    assert json.dumps(original, sort_keys=True) == before
