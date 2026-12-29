"""Prepared native resource admission, retention and guarded settlement."""

import os
import time
import uuid

from batocera_gow.common.images import image_identity
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.preparation.contracts import SessionState
from batocera_gow.host.native.preparation.development import (
    remove_development_workspace,
    retire_local_development,
    retire_target_development,
)
from batocera_gow.host.native.retention.workflow import workflow_retention
from batocera_gow.host.qualification.admission import admit_packaged_manifest


def remove_owned_state(
    session: SessionState,
    coordinator: Coordinator,
    case: NativeCase,
    *,
    require_unentered: bool = False,
) -> None:
    """Require explicit removal, optionally guarded against a late image stream."""
    if not case.pin:
        message = "Native allocation response is unresolved; retain owned state"
        raise NativeError(message)
    result = coordinator.call(
        "image_remove_state",
        time.monotonic() + session.config.budgets.cleanup,
        case,
        startup_resolved=True,
        **({"require_unentered": True} if require_unentered else {}),
    )
    if result.get("removed") is not True:
        message = "Native owned-state cleanup unresolved"
        raise NativeError(message)


def preparation_case(
    coordinator: Coordinator, name: str, *, case_id: str | None = None
) -> NativeCase:
    """Allocate preparation ownership without constructing a frontend runner."""
    return NativeCase(
        name=name,
        case_id=(coordinator.run_id + "-" + name if case_id is None else case_id),
        token=uuid.uuid4().hex + uuid.uuid4().hex,
        payload={},
        runner={},
    )


def allocate_local_namespace(session: SessionState, coordinator: Coordinator) -> None:
    """Adopt the actual target namespace before any fallible checkpoint."""
    if session.config.target_kind != "local":
        return
    session.local_namespace_started = True
    session.retain_reservation = True
    try:
        coordinator.call(
            "image_local_root_create",
            time.monotonic() + session.config.budgets.call,
        )
    finally:
        # The coordinator adopts the actual reply before any writer/deadline.
        session.config = coordinator.config
        namespace = session.config.local_namespace
        if namespace is not None and isinstance(namespace.get("pin"), dict):
            session.retain_reservation = False
    session.context.commit()


def retention_pass(session: SessionState) -> list[dict[str, object]]:
    """Use the current invocation's grant, never an old context's permission."""
    return workflow_retention(
        artifacts=session.artifacts,
        project_root=session.snapshot.root,
        environment=os.environ,
        request=session.transport.request,
        target=session.config.target,
        target_kind=session.config.target_kind,
        host_root=session.config.host_root,
        references=(
            session.workflow_cleanup.output.references
            if session.workflow_cleanup is not None
            else None
        ),
    )


def inspect_selected_image(session: SessionState) -> dict[str, object]:
    """Admit the exact local image before retention or target allocation."""
    session.context.entered(
        "admit-local-image", stage="preparation", case_id=None, facts={}
    )
    if session.definitions and not session.applicable:
        message = "No applicable integration cases for the selected image"
        raise NativeError(message)
    expected = image_identity(session.images.inspect(session.snapshot.image))
    if expected["Id"] != session.snapshot.image:
        message = "Local Docker inspection differs from selected immutable image"
        raise NativeError(message)
    if session.applicable and session.config.execution_mode == "packaged":
        labels = record(expected["Config"]).get("Labels")
        admit_packaged_manifest(
            labels if isinstance(labels, dict) else {},
            session.applicable.values(),
        )
    session.context.completed("admit-local-image")
    return expected


def retain_workflow_output(session: SessionState) -> None:
    """Retire admitted build output before starting workflow retention."""
    if session.workflow_cleanup is not None:
        session.context.entered(
            operation="retain-local-build-output",
            stage="preparation",
            case_id=None,
            facts={},
        )
        retained = session.workflow_cleanup.retire_output()
        session.preparation["local_build_retention"] = retained["status"]
        session.context.completed("retain-local-build-output")
    session.retention_started = True
    retention_pass(session)


def remove_local_namespace(session: SessionState) -> None:
    """Require independent non-use and removal of the original namespace."""
    coordinator = session.coordinator(
        config=session.config,
        artifacts=session.artifacts,
        run_id=uuid.uuid4().hex,
    )
    coordinator.context = session.context
    coordinator.phase = "local:cleanup"
    removed = coordinator.call(
        "image_local_root_remove",
        time.monotonic() + session.config.budgets.cleanup,
    )
    if (
        removed.get("removed") is not True
        or removed.get("non_use_verified") is not True
        or removed.get("local_namespace") != session.config.local_namespace
    ):
        message = "Original local namespace cleanup is unresolved"
        raise NativeError(message)
    session.local_namespace_removed = True
    session.context.state["local_namespace_removed"] = True
    session.context.commit()


def settle_prepared_state(session: SessionState) -> None:
    """Settle original resources in order without releasing unresolved ownership."""
    if session.reservation is not None and not session.retain_reservation:
        coordinator, reservation = session.reservation
        try:
            retire_target_development(session, coordinator, reservation)
            remove_owned_state(session, coordinator, reservation)
            session.reservation = None
        except (NativeError, OSError, ValueError) as error:
            session.blocked = "Native reservation cleanup unresolved"
            session.retain_reservation = True
            session.context.failed("reservation-cleanup", error)
    if (
        session.development is not None
        and not session.remote_development_started
        and not session.retain_reservation
    ):
        try:
            retire_local_development(session)
        except (NativeError, OSError, ValueError) as error:
            session.blocked = "Local development snapshot cleanup unresolved"
            session.retain_reservation = True
            session.context.failed("development-retirement", error)
    if session.development_workspace is not None and not session.retain_reservation:
        try:
            remove_development_workspace(session)
        except (NativeError, OSError, ValueError) as error:
            session.blocked = "Original development workspace cleanup unresolved"
            session.retain_reservation = True
            session.context.failed("development-workspace-cleanup", error)
    if (
        session.local_namespace_started
        and not session.local_namespace_removed
        and session.reservation is None
        and not session.retain_reservation
    ):
        try:
            remove_local_namespace(session)
        except (NativeError, OSError, ValueError) as error:
            session.blocked = "Original local namespace cleanup unresolved"
            session.retain_reservation = True
            session.context.failed("local-namespace-cleanup", error)
