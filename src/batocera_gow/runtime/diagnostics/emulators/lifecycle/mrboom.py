"""MrBoom title/menu/title and independently observed stock completion."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .contracts import Clock, ExitBudgets, Runtime, TransitionError
from .transitions import EmulatorLifecycle

_MRBOOM_HOOK_SECONDS = 4.0
_CONTEXT_FIELDS = 2


@dataclass(frozen=True)
class MrBoomCompletion:
    """Independent post-exit window, context and stock-dispatcher observations."""

    window_absent: bool
    default_context_reset: bool
    hook_receipt: dict[str, object] | None


class MrBoomRuntime(Runtime, Protocol):
    """The existing native runtime with stock menu and read-only completion."""

    def menu(self) -> bool:
        """Press/release the ordinary stock Guide menu combination."""
        ...

    def completion(self) -> MrBoomCompletion:
        """Read independent completion evidence without waking or retiring input."""
        ...


def _completed_mrboom_hook(receipt: dict[str, object] | None) -> bool:
    """Reject incomplete callbacks independently of stock ignoring hook exits."""
    if receipt is None:
        return False
    duration = receipt.get("request_seconds")
    notification = receipt.get("notification_observed")
    baseline = receipt.get("baseline_context")
    required = (
        "stock_dispatched",
        "independent",
        "effective_executable",
        "request_accepted",
        "metadata_change",
        "emulator_exited",
        "default_context_reset",
    )
    return (
        receipt.get("status") == "passed"
        and receipt.get("event") == "gameStop"
        and receipt.get("arguments")
        == [
            "gameStop",
            "mrboom",
            "libretro",
            "mrboom",
            "/userdata/roms/mrboom/MrBoom.libretro",
        ]
        and isinstance(duration, (int, float))
        and not isinstance(duration, bool)
        and 0 <= duration <= _MRBOOM_HOOK_SECONDS
        and isinstance(baseline, list)
        and len(baseline) == _CONTEXT_FIELDS
        and isinstance(baseline[0], str)
        and bool(baseline[0])
        and isinstance(baseline[1], dict)
        and bool(baseline[1])
        and baseline == receipt.get("reset_context")
        and all(receipt.get(field) is True for field in required)
        and bool(receipt.get("device_before"))
        and receipt.get("device_before") == receipt.get("device_after")
        and bool(receipt.get("admission_before"))
        and receipt.get("admission_before") == receipt.get("admission_after")
        and isinstance(notification, dict)
        and notification.get("action") == "change"
    )


class MrBoomLifecycle(EmulatorLifecycle):
    """Observe title/menu/title and assisted stock exit without forced teardown.

    Captures remain explicitly unreviewed. A host-side digest-bound visual review
    must separately identify the real title and Quick Menu before qualification.
    """

    def __init__(
        self,
        *,
        runtime: MrBoomRuntime,
        clock: Clock,
        selection: ImageSelection,
        before_output: Callable[[float], None] | None = None,
    ) -> None:
        """Reuse normal readiness but retain the original ten-second exit bound."""
        super().__init__(
            runtime=runtime,
            clock=clock,
            budgets=ExitBudgets(exit=10),
            before_output=before_output,
        )
        self.interaction_runtime: MrBoomRuntime = runtime
        self.stock = StockContract(selection)

    def _completion(
        self, *, pinned: ProcessIdentity, started: float
    ) -> tuple[MrBoomCompletion, float]:
        """Require every completion fact before the same absolute exit deadline."""
        deadline = started + self.budgets.exit
        while True:
            self.runtime.permission()
            row = self.runtime.observe()
            if row.emulator != pinned or row.forced_teardown:
                message = "MrBoom original emulator changed or was forcibly stopped"
                raise TransitionError(message)
            if row.launcher_code is not None and row.launcher_code != 0:
                message = "MrBoom stock launcher failed after exit input"
                raise TransitionError(message)
            if row.launcher_code == 0 and row.alive:
                message = "MrBoom launcher returned while the original emulator lived"
                raise TransitionError(message)
            completion = self.interaction_runtime.completion()
            now = self.clock.now()
            if now >= deadline:
                message = "MrBoom ten-second exit deadline expired"
                raise TransitionError(message)
            if (
                not row.alive
                and row.launcher_code == 0
                and completion.window_absent
                and completion.default_context_reset
                and (
                    completion.hook_receipt is None
                    if self.stock.legacy
                    else _completed_mrboom_hook(completion.hook_receipt)
                )
            ):
                return completion, now - started
            self.pause(deadline)

    def run(self) -> dict[str, object]:
        """Retain separate captures and fail closed on any later observer error."""
        pinned, _ = next(self._ready_output())
        title, display = self._capture_live_output(pinned, name="mrboom-title")
        self.runtime.permission()
        if self.interaction_runtime.menu() is not True:
            message = "MrBoom stock menu press/release incomplete"
            raise TransitionError(message)
        first, _ = self._capture_live_output(pinned, name="mrboom-menu-open-1")
        # Two distinct bounded observations do not claim measured frame cadence.
        self.clock.sleep(1)
        self.runtime.permission()
        second, _ = self._capture_live_output(pinned, name="mrboom-menu-open-2")
        if self.interaction_runtime.menu() is not True:
            message = "MrBoom stock return-to-title press/release incomplete"
            raise TransitionError(message)
        closed, _ = self._capture_live_output(pinned, name="mrboom-menu-closed")
        self.runtime.permission()
        started = self.clock.now()
        if self.runtime.guide_start() is not True:
            message = "MrBoom stock exit press/release incomplete"
            raise TransitionError(message)
        completion, seconds = self._completion(pinned=pinned, started=started)
        captures = [title, first, second, closed]
        return {
            "emulator": {"pid": pinned.pid, "start": pinned.start},
            "stock_launch_display": display,
            "live_before_chord_seconds": self.budgets.before_chord,
            "native_guide_start": True,
            "same_emulator_exited": True,
            "launcher_code": 0,
            "forced_teardown": False,
            "captures": captures,
            "interaction": {
                "passed": True,
                "observer_error": None,
                "visual_acceptance": "unreviewed",
                "menu_open": {"delivered": True, "captures": [first, second]},
                "menu_closed": {"delivered": True, "capture": closed},
                "exit_seconds": seconds,
                "window_absent": completion.window_absent,
                "default_context_reset": completion.default_context_reset,
                "hook_receipt": completion.hook_receipt,
                "compatibility_path": self.stock.completion_path,
                "autonomous_launcher_exit": self.stock.legacy,
            },
        }
