"""Native pointer contract."""

from typing import Protocol

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.process_pins import OwnedProcess

from .scenarios_contract import PointerOwner
from .x11_receiver import Receiver


class NativePointerOwner(PointerOwner, Protocol):
    """Borrow only the operations and state used by this responsibility."""

    compositor: OwnedProcess | None

    desktop: Desktop | None

    def finish_pointer_observation(self, trace: dict[str, object]) -> None:
        """Finish the already armed pointer observation within its original deadline."""
        ...

    mode: ProducerMode | None

    def observe_prepared_motion(
        self,
        *,
        receiver: Receiver,
        preparation: dict[str, object],
        position: tuple[int, int],
        deadline: float,
    ) -> None:
        """Observe the preparation movement without accepting unrelated input events."""
        ...

    pointer_arm_pending: bool

    pointer_context: dict[str, object] | None

    pointer_trace: dict[str, object] | None

    selected_case: str | None
