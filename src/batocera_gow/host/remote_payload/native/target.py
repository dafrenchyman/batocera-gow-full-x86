"""Exact native operation dispatch after namespace and pinned-state admission."""

import os
from typing import TYPE_CHECKING, Protocol

from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.remote_payload.native import (
    development,
    diagnostics,
    images,
    session,
    system,
)
from batocera_gow.host.remote_payload.native.cleanup import CleanupOperations
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.image_receiver import receive_image
from batocera_gow.host.remote_payload.native.namespace import LocalNamespace
from batocera_gow.host.remote_payload.native.observations import (
    evidence as observation_evidence,
)
from batocera_gow.host.remote_payload.native.observations import (
    snapshot as observation_snapshot,
)
from batocera_gow.host.remote_payload.native.retention import (
    observer as retention_observer,
)
from batocera_gow.host.remote_payload.native.state import OwnedState

if TYPE_CHECKING:
    from collections.abc import Callable


class _PinnedOperation(Protocol):
    """Borrow the dispatcher's already admitted state and original pin."""

    def __call__(
        self, *, context: TargetContext, state: OwnedState, pin: dict[str, object]
    ) -> dict[str, object]:
        """Execute one operation without adopting a different capability."""
        ...


class Operations(TargetContext):
    """Select defining operations within one original authenticated request context."""

    def _dispatch_local_namespace(self, action: str) -> dict[str, object] | None:
        """Admit local namespace operations before shared state/handler dispatch."""
        if self.request.get("target_kind") == "local":
            namespace = LocalNamespace(self.request)
            if action == "image_local_root_create":
                return namespace.create()
            if action == "image_local_root_remove":
                return namespace.remove(self.inspect_all())
            if action == "image_local_root_inspect":
                return namespace.inspect(self.inspect_all())
            descriptor = namespace.checked()
            os.close(descriptor)
        elif action.startswith("image_local_root_"):
            message = "Local namespace operation requires explicit local target"
            raise NativeError(message)
        return None

    def _dispatch_owned(self, action: str) -> dict[str, object]:
        """Allocate once or dispatch only after admitting the exact original state."""
        state = self.state()
        if action in ("allocate", "image_allocate"):
            return images.allocate(self, state)
        pin = record(self.request.get("pin"))
        try:
            home = state.checked(pin)
        except FileNotFoundError:
            if action != "image_remove_state" or "receipt_only" in self.request:
                raise
            return development.already_absent_image_state(
                context=self, state=state, pin=pin
            )
        os.close(home)
        if action == "image_stream":
            return receive_image(operations=self, state=state, pin=pin)
        context_handlers: dict[str, Callable[[TargetContext], dict[str, object]]] = {
            "inspect": session.inspect_container,
            "integrity": session.inspect_integrity,
            "stop_container": session.stop_container,
            "remove_container": session.remove_container,
        }
        context_handler = context_handlers.get(action)
        if context_handler is not None:
            return context_handler(self)
        state_handlers: dict[
            str, Callable[[TargetContext, OwnedState], dict[str, object]]
        ] = {
            "create": session.create_lobby,
            "verify_qualified": diagnostics.verify_qualified,
            "image_system_create": system.image_system_create,
            "image_system_observe": system.image_system_observe,
            "image_system_stop": system.image_system_stop,
            "image_system_cleanup": system.image_system_cleanup,
            "image_development_begin": development.image_development_begin,
            "image_development_put": development.image_development_put,
            "image_development_freeze": development.image_development_freeze,
        }
        state_handler = state_handlers.get(action)
        if state_handler is not None:
            return state_handler(self, state)
        handlers: dict[str, _PinnedOperation] = {
            "collect": observation_evidence.collect_evidence,
            "provider-observe": diagnostics.provider_observe_operation,
            "seed_selection": diagnostics.seed_selection,
            "seed_keyboard": diagnostics.seed_keyboard,
            "seed_transport": diagnostics.seed_transport,
            "lease": session.update_lease,
            "revoke": session.update_lease,
            "stop_lobby": session.stop_lobby,
            "remove_state": session.remove_state,
            "image_remove_state": development.image_remove_state,
            "image_system_collect": system.image_system_collect,
            "image_development_retire": development.image_development_retire,
        }
        handler = handlers.get(action)
        if handler is None:
            msg = "Unknown native operation"
            raise NativeError(msg)
        return handler(context=self, state=state, pin=pin)

    def dispatch(self) -> dict[str, object]:
        """Validate shared ownership once before dispatching a checked operation."""
        action = text(self.request.get("action"))
        if action in ("image_cleanup_observe", "image_cleanup_remove"):
            return CleanupOperations(self.request).cleanup()
        if action == "image_retire_settled":
            return development.retire_settled_staging(self)
        if action == "retention_inspect":
            return retention_observer.retention_inspect(self)
        local_result = self._dispatch_local_namespace(action)
        if local_result is not None:
            return local_result
        readonly: dict[str, Callable[[TargetContext], dict[str, object]]] = {
            "snapshot": observation_snapshot.snapshot,
            "preflight": session.preflight,
            "image_snapshot": images.image_snapshot,
            "provider-preflight": diagnostics.provider_preflight_operation,
            "image_status": images.image_status,
        }
        bound = {
            "image_preflight": self.image_preflight,
            "image_capacity": self.image_storage,
        }
        if action in bound:
            return bound[action]()
        handler = readonly.get(action)
        return handler(self) if handler is not None else self._dispatch_owned(action)
