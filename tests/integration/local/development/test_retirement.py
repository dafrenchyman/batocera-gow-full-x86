"""Test retirement."""

import base64
import json
import os
import shutil
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
    retention_target_identity,
)
from tests.integration.local.development.retirement_fixtures import (
    install_snapshot_visibility,
    reconcile_snapshot_history,
    retire_with_reordered_docker_mounts,
)
from tests.integration.local.development.snapshot_fixtures import snapshot
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
)
from tests.integration.local.native.validation.coordination_fixtures import config


def test_generated_snapshot_first_and_repeated_cleanup_preserve_original_epochs(
    source: Path,
    installed: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real generated upload bindings survive retirement and repeated recovery."""
    parent = tmp_path / "snapshots"
    parent.mkdir(mode=0o700)
    development = snapshot(source, installed, parent)
    root = tmp_path / "target"
    root.mkdir(mode=0o700)
    state = OwnedState(
        root=root,
        run_id="0123456789abcdef-image-reservation",
        token="a" * 64,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    allocation: dict[str, object] = {
        "case_id": state.run_id,
        "run_id": state.run_id,
        "token": state.token,
        "host_root": str(root),
        "local_root": str(root),
        "pin": pin,
        "root_pin": pin["root"],
        "uid": state.uid,
        "gid": state.gid,
        "image": "sha256:" + "a" * 64,
        "build_id": "b" * 32,
        "target_kind": "ssh",
        "target": "fixture",
        "target_identity": retention_target_identity(),
        "local_namespace": None,
        "execution_mode": "development",
        "development_snapshot": None,
        "development_mounts": [],
        "retention_snapshot": None,
        "retention_resources": {
            "containers": [],
            "lobbies": [],
            "development_snapshot": None,
            "shared_container": None,
        },
    }
    install_snapshot_visibility(tmp_path, monkeypatch)
    upload = SnapshotUpload(state.path, development.identifier)
    request = {**allocation, "snapshot_id": development.identifier, "timeout": 5}
    try:
        DockerObservation({**request, "action": "image_development_begin"}).dispatch()
        files = [
            {
                "name": path.relative_to(development.path / "runtime").as_posix(),
                "content": base64.b64encode(path.read_bytes()).decode("ascii"),
            }
            for path in sorted((development.path / "runtime").rglob("*"))
            if path.is_file()
        ]
        DockerObservation(
            {**request, "action": "image_development_put", "files": files}
        ).dispatch()
        frozen = DockerObservation(
            {
                **request,
                "action": "image_development_freeze",
                "files": [value["name"] for value in files],
            }
        ).dispatch()
        # The allocation remains snapshot-less. Its supplementary freeze pin
        # is the same original fact as the separately saved upload epoch.
        allocation["retention_snapshot"] = frozen["retention_snapshot"]
        mounts = development.mounts(str(upload.path / "runtime"))
        native = replace(
            config(),
            image=str(allocation["image"]),
            build_id=str(allocation["build_id"]),
            host_root=str(root),
            local_root=str(root),
            uid=state.uid,
            gid=state.gid,
            target="fixture",
            session_required=False,
            roots=None,
            execution_mode="development",
            development_snapshot=development.identifier,
            development_mounts=tuple(mounts),
        )
        owner = {
            **allocation,
            "target_identity": None,
            "name": "image-reservation",
            "payload": {},
            "runner": {},
            "development_snapshot": development.identifier,
            "development_mounts": mounts,
            "configuration": native.context_record(),
        }
        cleanup = {
            **owner,
            "action": "image_remove_state",
            "timeout": 5,
            "retention_original": allocation,
            "retention_upload": {
                "request": owner,
                "snapshot": frozen["retention_snapshot"],
            },
        }
        saved = json.dumps(cleanup, sort_keys=True)
        assert len(mounts) > 1
        retired = retire_with_reordered_docker_mounts(
            request={
                **request,
                "action": "image_development_retire",
                "retention_snapshot": frozen["retention_snapshot"],
            },
            tmp_path=tmp_path,
        )
        assert retired["non_use_verified"] is True
        assert not upload.path.exists()

        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            context = RunContext(
                artifacts,
                {
                    "image": native.image,
                    "build_id": native.build_id,
                    "selection": native.image_selection.record(),
                    "target": "fixture",
                    "target_kind": "ssh",
                    "target_identity": None,
                    "host_root": str(root),
                    "configuration": native.context_record(),
                    "owned_requests": {"image-reservation": owner},
                    "retention_snapshot": frozen["retention_snapshot"],
                },
            )
            context.state["retention_originals"] = [allocation]
            context.failed(
                "original-outer-cleanup", OSError("original failed outer cleanup")
            )
            context.settled("failed", cleanup_complete=False)
            original_context = (artifacts.path / "run-context.json").read_bytes()
            reconcile_snapshot_history(
                artifact_root=artifacts.path,
                root=root,
                state=state,
                upload=upload,
                output_root=tmp_path / "independent",
            )
            assert (
                artifacts.path / "run-context.json"
            ).read_bytes() == original_context
        assert json.dumps(cleanup, sort_keys=True) == saved
        assert allocation["development_snapshot"] is None
        assert allocation["development_mounts"] == []
        changed = json.loads(saved)
        changed["retention_original"]["retention_snapshot"]["pin"][1] += 1
        with pytest.raises(NativeError, match="cannot be replaced"):
            DockerObservation(changed).dispatch()
    finally:
        development.retire(consumers=[], visibility_complete=True)
        if state.path.exists():
            for path in state.path.rglob("*"):
                if path.is_dir():
                    path.chmod(0o700)
            shutil.rmtree(state.path)
