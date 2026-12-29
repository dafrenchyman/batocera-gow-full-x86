"""MrBoom interaction acceptance through the existing lifecycle runtime seam."""

import dataclasses

import pytest

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    Observation,
    TransitionError,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.mrboom import (
    MrBoomCompletion,
    MrBoomLifecycle,
)
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.selection import ImageSelection

from .fixtures import Clock


class MrBoomRuntime:
    """Model independent game, dispatcher and display outcomes, not native proof."""

    def __init__(self, clock: Clock, failure: str = "none") -> None:
        """Keep one owned process and independently controlled completion facts."""
        self.clock = clock
        self.failure = failure
        self.emulator = ProcessIdentity(41, 100)
        self.menu_count = 0
        self.exit_at: float | None = None
        self.captures: list[str] = []
        self.observations = 0

    def permission(self) -> None:
        """Retain the external input lease throughout every observation."""

    def observe(self) -> Observation:
        """Make later observation failures independent from initial readiness."""
        self.observations += 1
        if self.failure == "observer-after-ready" and self.captures:
            message = "Display observer failed after initial readiness"
            raise OSError(message)
        exited = self.exit_at is not None
        return Observation(
            emulator=self.emulator,
            alive=not exited,
            launcher_code=(None if self.failure == "launcher-pending" else 0)
            if exited
            else None,
            active_pid=self.emulator.pid,
            core_loaded=True,
            rendered_content=True,
            transport_ready=True,
            forced_teardown=self.failure == "forced-cleanup" and exited,
        )

    def checkpoint(self, name: str) -> dict[str, object]:
        """Return separate captures whose pixels still require external review."""
        self.captures.append(name)
        return {"path": name + ".png"}

    def menu(self) -> bool:
        """Toggle only the owned game's ordinary stock menu combination."""
        self.menu_count += 1
        return self.failure != "menu-refused"

    def guide_start(self) -> bool:
        """Record the beginning of the original ten-second exit allowance."""
        self.exit_at = self.clock.now()
        return True

    def completion(self) -> MrBoomCompletion:  # noqa: C901 - retain each independent later-failure control explicitly.
        """Observe the callback separately from normalized launcher success."""
        if self.failure == "observer-after-exit":
            message = "Required receipt observer failed"
            raise OSError(message)
        receipt: dict[str, object] = {
            "status": "passed",
            "event": "gameStop",
            "arguments": [
                "gameStop",
                "mrboom",
                "libretro",
                "mrboom",
                "/userdata/roms/mrboom/MrBoom.libretro",
            ],
            "request_seconds": 0.04,
            "notification_observed": {"action": "change"},
            "baseline_context": ["emulationstation", {"menu": [139]}],
            "reset_context": ["emulationstation", {"menu": [139]}],
            "stock_dispatched": True,
            "independent": True,
            "effective_executable": True,
            "request_accepted": True,
            "metadata_change": True,
            "emulator_exited": True,
            "default_context_reset": True,
            "device_before": {"sysname": "input40", "inode": 300},
            "device_after": {"sysname": "input40", "inode": 300},
            "admission_before": [{"fd": 64, "inode": 300}],
            "admission_after": [{"fd": 64, "inode": 300}],
        }
        if self.failure == "skipped-hook":
            receipt["stock_dispatched"] = False
        elif self.failure == "nonexec-hook":
            receipt["effective_executable"] = False
        elif self.failure == "changed-arguments":
            receipt["arguments"] = ["gameStop", "unrelated"]
        elif self.failure == "slow-request":
            receipt["request_seconds"] = 4.01
        elif self.failure == "missing-notification":
            receipt["notification_observed"] = None
        elif self.failure == "name-only-reset":
            receipt["reset_context"] = ["emulationstation", {"menu": [59]}]
        elif self.failure == "refused-request":
            receipt["request_accepted"] = False
        elif self.failure == "changed-device":
            receipt["device_after"] = {"sysname": "input41", "inode": 301}
        elif self.failure == "changed-admission":
            receipt["admission_after"] = [{"fd": 65, "inode": 300}]
        result = MrBoomCompletion(
            window_absent=self.failure != "window-retained",
            default_context_reset=self.failure != "context-retained",
            hook_receipt=None if self.failure == "missing-receipt" else receipt,
        )
        if self.failure == "late-completion":
            return dataclasses.replace(result, window_absent=False)
        return result


class WindowFirstRuntime(MrBoomRuntime):
    """Separate window loss, process death, launcher exit and baseline reset."""

    def __init__(self, clock: Clock, failure: str = "none") -> None:
        """Retain completion samples before each independently delayed boundary."""
        super().__init__(clock=clock, failure=failure)
        self.exit_samples: list[tuple[bool, int | None, bool, bool]] = []
        self.latest_exit: Observation | None = None

    def observe(self) -> Observation:
        """Keep the original process alive after its window has disappeared."""
        row = super().observe()
        if self.exit_at is None:
            return row
        if self.failure == "observer-after-window" and self.exit_samples:
            message = "Display observer failed after original window disappearance"
            raise OSError(message)
        elapsed = self.clock.now() - self.exit_at
        row = dataclasses.replace(
            row,
            alive=elapsed < 1 or self.failure == "process-retained",
            launcher_code=(
                None
                if elapsed < 2
                or self.failure in ("launcher-pending", "process-retained")
                else 0
            ),
            active_pid=None,
            rendered_content=False,
        )
        self.latest_exit = row
        return row

    def completion(self) -> MrBoomCompletion:
        """Keep the missing original window distinct from later completion gates."""
        if self.failure == "completion-after-window" and self.exit_samples:
            message = "Window observer failed after original window disappearance"
            raise OSError(message)
        result = super().completion()
        assert self.exit_at is not None
        result = dataclasses.replace(
            result,
            default_context_reset=(
                self.clock.now() - self.exit_at >= 3
                and self.failure != "context-retained"
            ),
        )
        assert self.latest_exit is not None
        self.exit_samples.append(
            (
                self.latest_exit.alive,
                self.latest_exit.launcher_code,
                result.window_absent,
                result.default_context_reset,
            )
        )
        return result


class LegacyMrBoomRuntime(WindowFirstRuntime):
    """Observe the synchronous43 launcher without pretending it dispatched44 work."""

    def completion(self) -> MrBoomCompletion:
        """Retain all independent completion samples but no native callback."""
        result = super().completion()
        return (
            result
            if self.failure == "foreign-native-receipt"
            else dataclasses.replace(result, hook_receipt=None)
        )


@pytest.mark.parametrize(
    "failure",
    [
        "none",
        "process-retained",
        "window-retained",
        "context-retained",
        "launcher-pending",
        "forced-cleanup",
        "foreign-native-receipt",
    ],
)
def test_legacy_synchronous_exit_requires_every_original_gate(failure: str) -> None:
    """43 needs original death/default/launcher0, never a copied44 hook receipt."""
    clock = Clock()
    runtime = LegacyMrBoomRuntime(clock, failure=failure)
    lifecycle = MrBoomLifecycle(
        runtime=runtime,
        clock=clock,
        selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
    )
    if failure != "none":
        with pytest.raises(TransitionError):
            lifecycle.run()
        assert runtime.exit_at is not None
        assert clock.now() - runtime.exit_at <= 10
        return
    result = lifecycle.run()
    interaction = result["interaction"]
    assert isinstance(interaction, dict)
    assert interaction["hook_receipt"] is None
    assert interaction["autonomous_launcher_exit"] is True
    assert interaction["compatibility_path"] == "unchanged synchronous stock launcher"
    assert interaction["visual_acceptance"] == "unreviewed"
    assert runtime.menu_count == 2
    assert runtime.exit_samples[-1] == (False, 0, True, True)


def test_complete_interaction_still_requires_independent_visual_review() -> None:
    """Keep title/menu/title evidence separate and label assisted completion."""
    clock = Clock()
    runtime = MrBoomRuntime(clock)
    deadlines: list[float] = []

    def before_output(deadline: float) -> None:
        assert runtime.observations == 0
        deadlines.append(deadline)
        clock.sleep(0.25)

    result = MrBoomLifecycle(
        runtime=runtime,
        clock=clock,
        selection=ImageSelection("44", "v3", "stock-labwc"),
        before_output=before_output,
    ).run()
    assert deadlines == [40.0]
    assert runtime.captures == [
        "mrboom-title",
        "mrboom-menu-open-1",
        "mrboom-menu-open-2",
        "mrboom-menu-closed",
    ]
    assert runtime.menu_count == 2
    assert result["same_emulator_exited"] is True
    interaction = result["interaction"]
    assert isinstance(interaction, dict)
    assert interaction["visual_acceptance"] == "unreviewed"
    assert interaction["autonomous_launcher_exit"] is False
    assert interaction["observer_error"] is None
    assert interaction["passed"] is True


@pytest.mark.parametrize(
    "failure",
    [
        "missing-receipt",
        "skipped-hook",
        "nonexec-hook",
        "refused-request",
        "changed-device",
        "changed-admission",
        "changed-arguments",
        "slow-request",
        "missing-notification",
        "name-only-reset",
        "window-retained",
        "context-retained",
        "launcher-pending",
        "forced-cleanup",
        "late-completion",
        "menu-refused",
    ],
)
def test_incomplete_exit_or_hook_cannot_qualify(failure: str) -> None:
    """Neither stock exit zero nor earlier render readiness fills missing proof."""
    clock = Clock()
    runtime = MrBoomRuntime(clock=clock, failure=failure)
    with pytest.raises(TransitionError):
        MrBoomLifecycle(
            runtime=runtime,
            clock=clock,
            selection=ImageSelection("44", "v3", "stock-labwc"),
        ).run()
    if runtime.exit_at is not None:
        assert clock.now() - runtime.exit_at <= 10


@pytest.mark.parametrize("failure", ["observer-after-ready", "observer-after-exit"])
def test_late_observer_failure_never_returns_a_stale_pass(failure: str) -> None:
    """A required observer exception propagates despite previous readiness."""
    clock = Clock()
    runtime = MrBoomRuntime(clock=clock, failure=failure)
    with pytest.raises(OSError, match="observer failed"):
        MrBoomLifecycle(
            runtime=runtime,
            clock=clock,
            selection=ImageSelection("44", "v3", "stock-labwc"),
        ).run()


def test_window_disappearing_first_waits_for_process_launcher_and_live_reset() -> None:
    """An expected destroyed window is not failure or sufficient exit proof."""
    clock = Clock()
    runtime = WindowFirstRuntime(clock)
    result = MrBoomLifecycle(
        runtime=runtime,
        clock=clock,
        selection=ImageSelection("44", "v3", "stock-labwc"),
    ).run()
    assert (True, None, True, False) in runtime.exit_samples
    assert (False, None, True, False) in runtime.exit_samples
    assert (False, 0, True, False) in runtime.exit_samples
    assert runtime.exit_samples[-1] == (False, 0, True, True)
    assert result["same_emulator_exited"] is True
    interaction = result["interaction"]
    assert isinstance(interaction, dict)
    seconds = interaction["exit_seconds"]
    assert isinstance(seconds, (int, float))
    assert 3 <= seconds < 10
    assert interaction["passed"] is True


@pytest.mark.parametrize(
    "failure",
    ["process-retained", "window-retained", "context-retained", "launcher-pending"],
)
def test_window_first_exit_still_requires_every_original_completion_gate(
    failure: str,
) -> None:
    """Losing the window cannot bypass original process, launcher or reset proof."""
    clock = Clock()
    runtime = WindowFirstRuntime(clock=clock, failure=failure)
    with pytest.raises(TransitionError):
        MrBoomLifecycle(
            runtime=runtime,
            clock=clock,
            selection=ImageSelection("44", "v3", "stock-labwc"),
        ).run()
    assert runtime.exit_samples
    assert runtime.exit_at is not None
    assert clock.now() - runtime.exit_at <= 10


@pytest.mark.parametrize(
    "failure", ["observer-after-window", "completion-after-window"]
)
def test_observer_error_after_window_loss_cannot_reuse_completion(
    failure: str,
) -> None:
    """A successful absence sample never forgives a required later observer error."""
    clock = Clock()
    runtime = WindowFirstRuntime(clock=clock, failure=failure)
    with pytest.raises(OSError, match="observer failed"):
        MrBoomLifecycle(
            runtime=runtime,
            clock=clock,
            selection=ImageSelection("44", "v3", "stock-labwc"),
        ).run()
    assert runtime.exit_samples == [(True, None, True, False)]
