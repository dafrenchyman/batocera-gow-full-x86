"""Pin stock context, final admission and neutral independent readers."""

from typing import TYPE_CHECKING

from batocera_gow.runtime.input.context import context_file, default_context_name
from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.events import drain_input_events

from .contracts import KEY_MENU, KEY_SPACE, PAIR_SIZE
from .legacy import LegacyDiagnosticOwner

if TYPE_CHECKING:
    from .transaction import TransportTransaction


class TransportPreparation:
    """Borrow one TransportDiagnostic; never copy its mutable lifetime."""

    def __init__(self, diagnostic: "TransportTransaction") -> None:
        """Borrow the diagnostic until its own close and final publication finish."""
        self.diagnostic = diagnostic

    def prepare(self) -> tuple[list[object], dict[str, object] | None]:
        """Pin the original context and neutral independent readers."""
        diagnostic = self.diagnostic
        service = diagnostic.service
        diagnostic.final, diagnostic.admission = diagnostic.inputs.final_state()
        if service.final.node is not None:
            diagnostic.node_info = service.final.node.path.stat()
        state = (
            service.state()
            if isinstance(service, LegacyDiagnosticOwner)
            else service.stock.state()
        )
        context = state["numeric_context"]
        if (
            service.active is None
            or service.active.node is None
            or service.active.events is None
            or KEY_MENU not in service.active.events["1"]
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and (service.controls.pad is None or service.controls.pad.edges.held)
            )
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and service.stock.launcher is not None
            )
            or not isinstance(context, list)
            or len(context) != PAIR_SIZE
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and context[0] != default_context_name()
            )
            or not isinstance(context[1], dict)
            or context[1].get("menu") not in (KEY_SPACE, [KEY_SPACE])
            or service.final.node is None
            or (
                not isinstance(service, LegacyDiagnosticOwner)
                and service.final_child is None
            )
        ):
            message = (
                "Transport prepare requires restored stock default "
                "and neutral owned source"
            )
            raise RuntimeError(message)
        observed_context_file = diagnostic.inputs.context_file()
        diagnostic.shortcut = service.active.state()
        diagnostic.shortcut_reader = service.active.node.open()
        diagnostic.final_reader = service.final.node.open()
        if read_ioctl_bits(
            descriptor=diagnostic.shortcut_reader, request=0x80604518, size=96
        ) or read_ioctl_bits(
            descriptor=diagnostic.final_reader, request=0x80604518, size=96
        ):
            message = "Transport prepare requires neutral shortcut and SAME final"
            raise RuntimeError(message)
        for descriptor in (diagnostic.shortcut_reader, diagnostic.final_reader):
            events, removed = drain_input_events(descriptor)
            if events or removed:
                message = "Transport prepare found pre-case events or removed reader"
                raise RuntimeError(message)
        return context, observed_context_file

    def final_state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        """Observe the original final and its admission without taking ownership."""
        diagnostic = self.diagnostic
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            return diagnostic.service.final_state()
        return diagnostic.service.stock.keyboard.state()

    def context_file(self) -> dict[str, object] | None:
        """Read only the selected owner's context record."""
        diagnostic = self.diagnostic
        path = (
            diagnostic.service.context_path
            if isinstance(diagnostic.service, LegacyDiagnosticOwner)
            else None
        )
        return context_file(diagnostic.service.uid, path)
