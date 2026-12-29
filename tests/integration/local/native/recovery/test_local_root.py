"""Opt-in real fixed-helper allocation replies and independent root recovery."""

import errno
import json
import os
import stat
import time
import uuid
from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import pytest

import batocera_gow.host.native.session as native_session
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.native.transport.local import (
    LocalTransport,
    local_target_identity,
)
from batocera_gow.host.qualification.admission import BuildSnapshot
from tests.integration.local.native.delivery.preparation_fixtures import Images
from tests.integration.local.native.validation.coordination_fixtures import config

pytestmark = pytest.mark.skipif(
    os.environ.get("GOW_LOCAL_ROOT_CHECKPOINT_TEST") != "1",
    reason="Requires an explicit fresh fixed-helper root allocation/recovery grant",
)


class _ReplyClock(SystemClock):
    def __init__(self) -> None:
        self.started = time.monotonic()
        self.expired = False

    def now(self) -> float:
        return self.started + 1000 if self.expired else time.monotonic()


class _ReplyTransport(LocalTransport):
    def __init__(self, clock: _ReplyClock, *, expire: bool) -> None:
        super().__init__(
            files("batocera_gow.host")
            .joinpath("remote_payload/native/request.py")
            .read_text(),
        )
        self.clock = clock
        self.expire = expire
        self.original_namespace: dict[str, object] | None = None

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        response = super().request(value, timeout)
        if value["action"] == "image_local_root_create":
            self.original_namespace = record(response["local_namespace"])
            self.clock.expired = self.expire
        return response


def _root_session(
    tmp_path: Path,
    transport: LocalTransport,
    artifacts: Artifacts,
) -> NativeSession:
    # The fixed helper, not this test, exclusively creates the root-owned directory.
    root = "/tmp/gow-native-" + uuid.uuid4().hex  # noqa: S108
    native = replace(
        config(("system/userdata-lifecycle",)),
        target_kind="local",
        target="local",
        target_identity=local_target_identity(),
        host_root=root,
        session_required=False,
        roots=None,
        render_node=None,
        video_caps=None,
    )
    native = replace(
        native,
        budgets=replace(native.budgets, call=10, cleanup=20, invocation=1800),
    )
    snapshot = BuildSnapshot(
        root=tmp_path,
        runtime=tmp_path / "unused",
        image=native.image,
        build_id=native.build_id,
    )
    return NativeSession(
        snapshot=snapshot,
        config=native,
        transport=transport,
        images=Images(native.build_id),
        artifacts=artifacts,
    )


@pytest.mark.parametrize("fault", ["checkpoint", "deadline"])
def test_real_namespace_reply_survives_checkpoint_and_deadline_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """Recover the actual original root reply, never a pin inferred by fresh stat."""
    clock = _ReplyClock()
    transport = _ReplyTransport(clock, expire=fault == "deadline")
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        session = _root_session(tmp_path, transport, artifacts)
        completed = session.context.completed

        def complete(action: str, facts: dict[str, object] | None = None) -> None:
            if fault == "checkpoint" and action == "image_local_root_create":
                raise OSError(errno.EIO, "injected-root-completion-publication")
            completed(action, facts)

        monkeypatch.setattr(session.context, "completed", complete)
        monkeypatch.setattr(native_session, "SystemClock", lambda: clock)
        root = Path(session.config.host_root)
        try:
            expected = OSError if fault == "checkpoint" else NativeError
            message = (
                "injected-root-completion" if fault == "checkpoint" else "Deadline"
            )
            with pytest.raises(expected, match=message):
                session.prepare()
            namespace = record(session.config.local_namespace)
            assert namespace == transport.original_namespace
            pin = record(namespace["pin"])
            observed = root.stat()
            assert pin["device"] == observed.st_dev
            assert pin["inode"] == observed.st_ino
            assert observed.st_uid == 0
            assert observed.st_gid == 0
            assert stat.S_IMODE(observed.st_mode) == 0o700
            assert session.retain_reservation is False
            saved = record(
                json.loads(read_private_artifact(artifacts.path / "run-context.json"))
            )
            assert saved["local_namespace"] == namespace
            session.context.settled("interrupted", cleanup_complete=False)
            session.context.close()
            original = read_private_artifact(artifacts.path / "run-context.json")
            result = reconcile_run(
                artifacts.path,
                operation="cleanup",
                transport=transport,
                target="local",
                authorized_target="local",
                host_root=str(root),
                authorized_root=str(root),
                enabled=True,
                output_root=tmp_path / "reconciled",
            )
            assert result["status"] == "completed"
            assert result["acceptance_complete"] is False
            assert result["test_execution_resumed"] is False
            assert not root.exists()
            assert (
                read_private_artifact(artifacts.path / "run-context.json") == original
            )
        finally:
            session.context.close()
            if root.exists() and transport.original_namespace is not None:
                coordinator = Coordinator(
                    session.config,
                    transport,
                    SystemClock(),
                    artifacts,
                    uuid.uuid4().hex,
                )
                request = coordinator.base("image_local_root_remove")
                request["local_namespace"] = transport.original_namespace
                transport.request(request, 10)
