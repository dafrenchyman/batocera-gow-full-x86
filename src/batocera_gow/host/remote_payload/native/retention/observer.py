"""Original-resource observer inspection without removal authority."""

import os
from pathlib import Path

from batocera_gow.common.records import (
    NativeError,
    sequence,
    text,
)
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.retention_matches import RetentionReferenceMatches
from batocera_gow.host.output.visibility import ReferenceVisibilityError
from batocera_gow.host.remote_payload.native.namespace import LocalNamespace
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.retention import (
    bindings as retention_bindings,
)
from batocera_gow.host.remote_payload.native.retention import (
    history as retention_history,
)
from batocera_gow.host.remote_payload.native.retention import (
    presence as retention_presence,
)
from batocera_gow.host.remote_payload.native.retention import (
    references as retention_references,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
    retention_target_identity,
)


def retention_inspect(context: ObservationContext) -> dict[str, object]:
    """Inspect the entire original resource scope without authorizing effects."""
    if (
        context.request.get("retention_original") is None
        and context.request.get("retention_upload") is None
    ):
        return inspect_retention(context)
    state = context.state()
    observation, machine = retention_history.original_retention_observation(
        context, state
    )
    if (
        context.request.get("target_identity") != machine
        or context.request.get("run_id") != state.run_id
        or context.request.get("retention_snapshot")
        != observation.get("retention_snapshot")
        or context.request.get("retention_resources")
        != observation.get("retention_resources")
    ):
        message = "Original readonly lifecycle projection differs"
        raise NativeError(message)
    parent_roots = [
        *sequence(observation.get("retention_parent_roots", [])),
        *sequence(context.request.get("retention_parent_roots", [])),
    ]
    request, socket = context.request, context.socket
    try:
        context.request = {
            **observation,
            "action": "retention_inspect",
            "run_id": state.run_id,
            "target_identity": machine,
            "retention_parent_roots": parent_roots,
        }
        return inspect_retention(context)
    finally:
        context.request, context.socket = request, socket


def _retention_candidates(
    context: ObservationContext,
    state: OwnedState,
    *,
    state_only: bool,
) -> tuple[dict[str, object], list[Path], Path | None]:
    """Project original resource candidates to the requested inspection scope."""
    resources, candidates = retention_bindings.retention_resources(context, state)
    snapshot_path = candidates[1] if len(candidates) > 1 else None
    if state_only:
        candidates = [
            candidate
            for candidate in candidates
            if candidate.is_relative_to(state.path)
        ]
        if snapshot_path is not None and not snapshot_path.is_relative_to(state.path):
            snapshot_path = None
    return resources, candidates, snapshot_path


def inspect_retention(
    context: ObservationContext,
    *,
    state_only: bool = False,
    settled_staging: bool = False,
) -> dict[str, object]:
    """Inspect originals read-only, including when their allocation is gone.

    Missing historical authority or incomplete visibility never establishes
    non-use. No state check, allocation, owner replay or lease access occurs.
    """
    state = context.state()
    pins = retention_bindings.retention_original_pins(context, state)
    resources, candidates, snapshot_path = _retention_candidates(
        context=context,
        state=state,
        state_only=state_only,
    )
    retention_bindings.retention_expected_container(context, state)
    namespace = (
        LocalNamespace(context.request)
        if context.request["target_kind"] == "local"
        else None
    )
    parent_roots = (
        retention_bindings.retention_parent_roots(context) if not state_only else []
    )
    inodes, snapshot_pin = retention_bindings.retention_inodes(
        context=context,
        state=state,
        pins=pins,
        snapshot_path=snapshot_path,
        parent_roots=parent_roots,
    )
    candidates.extend(Path(text(pin["root"])) for pin in parent_roots)
    if namespace is not None and not state_only and not settled_staging:
        retention_bindings.retention_namespace_inodes(
            namespace=namespace,
            pins=pins,
            candidates=candidates,
            inodes=inodes,
        )
    protected: list[str] = []
    structural_presence: dict[str, bool] = {"home": False, "snapshot": False}

    presence_observer = retention_presence.PresenceObservation(context)

    def presence() -> None:
        structural_presence.update(home=False, snapshot=False)
        structural_presence["home"] = presence_observer.state_presence(
            state=state,
            pins=pins,
            protected=protected,
            state_only=state_only,
            settled_staging=settled_staging,
        )
        structural_presence["snapshot"] = (
            retention_presence.retention_snapshot_presence(
                snapshot_pin=snapshot_pin,
                snapshot_path=snapshot_path,
                protected=protected,
                settled_staging=settled_staging,
            )
        )
        retention_presence.retention_parent_presence(parent_roots, protected)

    matches: RetentionReferenceMatches | None = None
    try:
        presence()
        containers = context.inspect_all()
        shared = retention_references.retention_shared(
            context=context, state=state, resources=resources, containers=containers
        )
        matches = RetentionReferenceMatches(
            root=state.root.parent
            if namespace is not None and not state_only and not settled_staging
            else state.root,
            candidates=candidates,
            inodes=inodes,
            shared=shared,
        )
        retention_presence.retention_container_presence(
            context=context,
            state=state,
            resources=resources,
            containers=containers,
            protected=protected,
        )
        retention_references.retention_bind_uses(
            matches=matches,
            containers=containers,
            shared=shared,
            shared_container=resources["shared_container"],
        )
        if shared is not None:
            retention_presence.retention_lobbies(
                context=context, state=state, resources=resources, protected=protected
            )
        scan_local(matches, Path("/proc"), Path("/sys"))
        protected.extend(matches.protected.values())
        # A changing inventory or root is uncertainty, never a negative
        # observation. No cleanup flags or old startup grants are consulted.
        retention_references.require_stable_retention_inventory(
            context=context,
            state=state,
            resources=resources,
            containers=containers,
            shared=shared,
        )
        if shared is not None:
            retention_presence.retention_lobbies(
                context=context, state=state, resources=resources, protected=protected
            )
        presence()
        if retention_target_identity() != context.request["target_identity"]:
            message = "Retention target identity changed during observation"
            raise NativeError(message)
    except (ReferenceVisibilityError, OSError, ValueError) as error:
        return {
            "complete": False,
            "protected": sorted(
                {
                    *protected,
                    "original resource visibility incomplete: "
                    + (
                        error.operation
                        if isinstance(error, ReferenceVisibilityError)
                        else type(error).__name__
                        + (
                            f" errno={error.errno}"
                            if isinstance(error, OSError)
                            else ""
                        )
                    ),
                }
            ),
            "visibility_error": error.private_facts()
            if isinstance(error, ReferenceVisibilityError)
            else {
                "error_class": type(error).__name__,
                **(
                    {
                        "errno": error.errno,
                        "filename": os.fsdecode(error.filename)[:4096]
                        if error.filename is not None
                        else None,
                        "strerror": error.strerror[:1024]
                        if error.strerror is not None
                        else None,
                    }
                    if isinstance(error, OSError)
                    else {}
                ),
            },
            "visibility_events": matches.visibility_events
            if matches is not None
            else [],
        }
    return {
        "complete": True,
        "protected": sorted(set(protected)),
        "visibility_events": matches.visibility_events,
        "target_identity": context.request["target_identity"],
        **({"structural_presence": structural_presence} if settled_staging else {}),
        "bindings": {
            "state": str(state.path),
            "root_pin": pins["root"],
            "resources": resources,
        },
    }
