"""Observe original resource upload fixtures."""

import base64
import json
import shutil

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations


@pytest.fixture
def uploaded_cleanup(
    original: tuple[dict[str, object], OwnedState],
) -> tuple[dict[str, object], OwnedState, SnapshotUpload]:
    """Keep the real allocation and later real freeze as separate saved epochs."""
    request, state = original
    request.update(
        pin=state.allocate(),
        execution_mode="development",
        development_snapshot=None,
        development_mounts=[],
        retention_snapshot=None,
        local_namespace=None,
    )
    allocation = native_records.record(json.loads(json.dumps(request)))
    upload = SnapshotUpload(state.path, "e" * 32)
    upload.begin()
    payloads = {
        ".development-snapshot.json": json.dumps(
            {
                "mode": "development",
                "snapshot": upload.identifier,
                "mounts": ["batocera_gow"],
            }
        ).encode(),
        "batocera_gow/__init__.py": b"",
    }
    upload.put(
        [
            {"name": name, "content": base64.b64encode(data).decode("ascii")}
            for name, data in payloads.items()
        ]
    )
    frozen = Operations(
        {
            **request,
            "action": "image_development_freeze",
            "snapshot_id": upload.identifier,
            "files": list(payloads),
        }
    ).dispatch()
    owner: dict[str, object] = {
        **request,
        "action": "image_remove_state",
        "target_identity": None,
        "local_root": "/etc/wolf",
        "development_snapshot": upload.identifier,
        "development_mounts": [
            {
                "source": str(upload.path / "runtime/batocera_gow"),
                "destination": "/opt/gow-full-x86/batocera_gow",
                "mode": "ro",
            }
        ],
    }
    owner["configuration"] = {
        key: owner[key]
        for key in (
            "image",
            "build_id",
            "host_root",
            "uid",
            "gid",
            "target_kind",
            "target",
            "target_identity",
            "local_namespace",
            "local_root",
            "execution_mode",
            "development_snapshot",
            "development_mounts",
        )
    }
    owner = native_records.record(json.loads(json.dumps(owner)))
    cleanup = {
        **owner,
        "retention_original": allocation,
        "retention_upload": {
            "request": owner,
            "snapshot": frozen["retention_snapshot"],
        },
    }
    return cleanup, state, upload


def remove_uploaded_state(state: OwnedState) -> None:
    """Simulate settled independent cleanup of only this test's original state."""
    for path in state.path.rglob("*"):
        if path.is_dir():
            path.chmod(0o700)
    shutil.rmtree(state.path)


def public_upload_request(cleanup: dict[str, object]) -> dict[str, object]:
    """Project only saved upload facts while keeping the original machine channel."""
    allocation = native_records.record(cleanup["retention_original"])
    proof = native_records.record(cleanup["retention_upload"])
    owner = native_records.record(proof["request"])
    configuration = native_records.record(owner["configuration"])
    resources = native_records.record(allocation["retention_resources"])
    return {
        **allocation,
        "action": "retention_inspect",
        "run_id": allocation["case_id"],
        "development_snapshot": configuration["development_snapshot"],
        "development_mounts": configuration["development_mounts"],
        "retention_snapshot": proof["snapshot"],
        "retention_resources": {
            **resources,
            "development_snapshot": configuration["development_snapshot"],
        },
        "retention_original": allocation,
        "retention_upload": proof,
    }


@pytest.fixture
def intermediate_upload_cleanup(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
) -> tuple[dict[str, object], OwnedState, SnapshotUpload]:
    """Mirror the real freeze-pin checkpoint before configuration advancement."""
    cleanup, state, upload = uploaded_cleanup
    allocation = native_records.record(cleanup["retention_original"])
    proof = native_records.record(cleanup["retention_upload"])
    captured = native_records.record(json.loads(json.dumps(proof["snapshot"])))
    intermediate = {**allocation, "retention_snapshot": captured}
    assert intermediate["development_snapshot"] is None
    assert intermediate["development_mounts"] == []
    assert (
        native_records.record(intermediate["retention_resources"])[
            "development_snapshot"
        ]
        is None
    )
    assert captured == proof["snapshot"]
    return {**cleanup, "retention_original": intermediate}, state, upload
