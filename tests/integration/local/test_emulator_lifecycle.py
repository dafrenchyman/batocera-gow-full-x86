"""Behavioral stock-exit transitions, not native emulator qualification."""

import dataclasses
import errno
import math
import os
import select
import signal
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.emulator_probe import Clock as ProductionClock
from batocera_gow.runtime.diagnostics.emulator_probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.transport_probe import ProbeError
from batocera_gow.runtime.emulator_lifecycle import (
    BlankCheckpointError,
    EmulatorLifecycle,
    ExitBudgets,
    Observation,
    PrivateOutput,
    ProcessIdentity,
    TransitionError,
    stock_termination,
)
from batocera_gow.runtime.input_transport import process_stat
from batocera_gow.runtime.selection import ImageSelection

EXECUTABLE_FIXTURES = Path(__file__).with_name("input_executable_fixtures")


@pytest.mark.parametrize(
    ("fault", "kind"),
    [
        ("none", "exited"),
        ("signal", "signaled"),
        ("legacy-selection", None),
        ("private-traceback", None),
        ("nonzero", None),
        ("trailing", None),
        ("duplicate", None),
        ("truncated", None),
        ("wrong-namespace", None),
    ],
)
def test_v44_diagnostic_uses_its_stock_namespace_and_rejects_damaged_envelopes(
    fault: str, kind: str | None
) -> None:
    """Stock44 diagnostics cannot borrow legacy or incomplete successful records."""
    prefix = b"[2026-11-22 01:02:03] "
    first = (
        prefix + b"[INFO   ] (batocera_launch.launch:launch:53): Batocera version: 44\n"
    )
    final = prefix + (
        b"[DEBUG  ] (batocera_launch.launch:launch:87): "
        b"Exiting batocera-launch with status 0\n"
    )
    middle = b""
    if fault == "signal":
        middle = prefix + (
            b"[DEBUG  ] (batocera_launch.launch:launch:84): "
            b"Emulator terminated by signal (Terminated: 15)\n"
        )
    elif fault == "private-traceback":
        middle = b"Traceback (most recent call last):\nprivate content\n"
    elif fault == "nonzero":
        final = final.replace(b"status 0", b"status 1")
    output = first + middle + final
    if fault == "trailing":
        output += b"private trailing output\n"
    elif fault == "duplicate":
        output += final
    elif fault == "truncated":
        output = output[:-1]
    elif fault == "wrong-namespace":
        output = output.replace(b"batocera_launch.launch", b"private.lookalike")
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if fault == "legacy-selection"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    result = stock_termination(output, selection=selection)
    assert result.kind == kind
    assert (result.reason is None) is (kind is not None)
    assert "private" not in repr(result)


@pytest.mark.parametrize(
    ("markers", "expected"),
    [
        (b'[INFO] [GLCore] Found GL context: "gl_sdl".\n', "gl_sdl"),
        (b'[INFO] [GL] Found GL context: "wayland".\n', "wayland"),
        (
            b'[GL] Found GL context: "gl_sdl"\n[GLCore] Found GL context: "gl_sdl"\n',
            "gl_sdl",
        ),
        (b"[INFO] renderer has no context marker\n", None),
        (b'[GLCore] Found GL context: "foreign"\n', "refused"),
        (
            b'[GL] Found GL context: "gl_sdl"\n[GLCore] Found GL context: "wayland"\n',
            "refused",
        ),
    ],
)
def test_live_gl_route_uses_real_stock_marker_bytes(
    tmp_path: Path, markers: bytes, expected: str | None
) -> None:
    """Actual pipe bytes, not desired configuration, select one supported route."""
    reader, writer = os.pipe()
    try:
        assert os.write(writer, markers) == len(markers)
    finally:
        os.close(writer)
    with os.fdopen(reader, "rb") as stream, closing(PrivateOutput(stream)) as output:
        assert output.read_complete(timeout=1) == markers
        probe = EmulatorProbe(
            directory=tmp_path,
            case="mrboom-mrboom",
            image_selection=ImageSelection("44", "v3", "stock-labwc"),
        )
        probe.launcher_output = output
        if expected == "refused":
            with pytest.raises(ProbeError):
                probe.live_gl_context()
        else:
            assert probe.live_gl_context() == expected


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "foreign-operand",
        "unknown-frame",
        "additional-fatal",
        "unhandled-outside",
        "native",
        "missing-final-pin",
        "missing-boundary",
    ],
)
def test_stock43_handled_syslog_blocks_remain_warnings_not_launch_failures(
    fault: str,
) -> None:
    """Source-caught errors cannot hide foreign frames, operands or fatal output."""
    blocks = (
        Path(__file__).with_name("emulator_media_helpers")
        / "stock43_handled_evmapy.txt"
    ).read_bytes()
    if fault == "foreign-operand":
        blocks = blocks.replace(
            b"/var/run/evmapy/event11.json", b"/private/foreign.json"
        )
    elif fault == "unknown-frame":
        blocks = blocks.replace(b"in _connect_unixsocket", b"in foreign_handler", 1)
    elif fault == "additional-fatal":
        blocks += b"Traceback (most recent call last):\nRuntimeError: fatal\n"
    elif fault == "unhandled-outside":
        blocks += (
            b"Traceback (most recent call last):\n"
            b"FileNotFoundError: [Errno 2] foreign\n"
        )
    elif fault == "missing-boundary":
        blocks = blocks.replace(b"Arguments: ()\n", b"", 1)
    prefix = b"2026-11-30 01:02:03,000 "
    output = (
        prefix
        + b"INFO (emulatorlauncher.py:200):launch Batocera version: 43.1\n"
        + blocks
        + prefix
        + b"DEBUG (emulatorlauncher.py:686):launch Exiting configgen with status 0\n"
    )
    decision = stock_termination(
        output,
        selection=(
            ImageSelection("44", "v3", "stock-labwc")
            if fault == "native"
            else ImageSelection("43.1", "generic", "xwayland-openbox")
        ),
        legacy_final_event=None if fault == "missing-final-pin" else "event11",
    )
    if fault == "none":
        assert decision.kind == "exited"
        assert decision.reason is None
        assert decision.warnings == ("handled-stock-evmapy-syslog-unavailable",)
        assert decision.logging_error is not None
    else:
        assert decision.kind is None


@pytest.mark.parametrize(
    "marker",
    [
        b"unknown prefix --- Logging error ---\n",
        b"--- Logging error --- unknown suffix\n",
    ],
)
@pytest.mark.parametrize("handled", [False, True])
def test_unknown_logging_markers_cannot_borrow_valid_stock_completion(
    marker: bytes, *, handled: bool
) -> None:
    """Every marker must belong to a consumed formal envelope, not a known neighbor."""
    blocks = (
        (
            Path(__file__).with_name("emulator_media_helpers")
            / "stock43_handled_evmapy.txt"
        ).read_bytes()
        if handled
        else b""
    )
    output = (
        stock_log(b"INFO (emulatorlauncher.py:200):launch Batocera version: 43.1")
        + blocks
        + marker
        + stock_log(
            b"DEBUG (emulatorlauncher.py:686):launch Exiting configgen with status 0"
        )
    )
    decision = stock_termination(output, legacy_final_event="event11")
    assert decision.kind is None
    assert decision.reason == "logging-error"
    assert decision.warnings == ()


class Clock:
    """Advance deterministic monotonic time without wall-clock sleeps."""

    def __init__(self) -> None:
        """Start the monotonic fixture at zero seconds."""
        self.value: float = 0.0

    def now(self) -> float:
        """Return controlled monotonic seconds for lifecycle deadlines."""
        return self.value

    def sleep(self, seconds: float) -> None:
        """Advance fixture time by the requested polling interval."""
        self.value += seconds


class Runtime:
    """Model independent process, display and input boundaries with failure knobs."""

    def __init__(self) -> None:
        """Start one pinned emulator with independent failure controls."""
        self.emulator: ProcessIdentity = ProcessIdentity(41, 100)
        self.stage: str = "playing"
        self.effects: list[str] = []
        self.failure: str = "none"
        self.observations: int = 0
        self.chord_at: int | None = None

    def permission(self) -> None:
        """Revoke the simulated input lease only after the configured transition."""
        if self.failure == "lease-lost" and self.stage != "playing":
            message = "Input permission revoked"
            raise InterruptedError(message)

    def observe(self) -> Observation:
        """Sample process state without treating diagnostics as exit proof."""
        self.observations += 1
        playing = self.stage == "playing"
        alive = playing or self.failure == "ineffective-exit"
        identity = self.emulator
        if self.failure == "wrong-pid" and self.stage != "playing":
            identity = ProcessIdentity(42, 101)
        if self.failure == "pid-reuse" and self.stage != "playing":
            identity = ProcessIdentity(41, 101)
        code = None if alive else 0
        if self.failure == "launcher-error":
            code = 2
        if self.failure == "post-launcher-error" and not playing:
            code = 2
        if self.failure == "launcher-pending":
            code = None
        if self.failure == "live-launcher-zero" and not playing:
            alive, code = True, 0
        if self.failure in ("pre-crash", "self-exit") and self.observations >= 2:
            alive, code = False, -11 if self.failure == "pre-crash" else 0
        termination = None
        if not alive and self.failure != "missing-termination":
            termination = (
                "signaled" if self.failure == "signaled-after-chord" else "exited"
            )
        return Observation(
            identity,
            alive,
            code,
            self.emulator.pid,
            self.failure != "wrong-core",
            self.failure != "blank-output",
            self.failure != "withheld-readiness",
            self.failure == "forced-teardown" and not playing,
            emulator_termination=termination,
        )

    def checkpoint(self, name: str) -> dict[str, object]:
        """Record a capture boundary or fail without fabricating evidence."""
        self.effects.append(name)
        if self.failure == "capture-lost":
            message = "Owned capture unavailable"
            raise OSError(message)
        if self.failure == "death-during-capture" and self.stage == "playing":
            self.failure = "self-exit"
        return {"path": name + ".png"}

    def guide_start(self) -> bool:
        """Send owned exit input and record its causal barrier."""
        if self.failure == "withhold-chord":
            return False
        self.effects.append("native-guide-start")
        self.chord_at = self.observations
        self.stage = "chord"
        return True


def exercise(runtime: Runtime) -> dict[str, object]:
    """Run the public transition against controlled external observations."""
    return EmulatorLifecycle(
        runtime,
        Clock(),
        ExitBudgets(startup=1, before_chord=0.2, exit=1, poll=0.05),
    ).run()


@pytest.mark.parametrize("elapsed", [0.2, 1.0])
def test_required_observation_uses_existing_startup_deadline(elapsed: float) -> None:
    """Required acquisition consumes, rather than resets, normal readiness time."""
    clock, runtime = Clock(), Runtime()
    observed_deadlines: list[float] = []

    def before_output(deadline: float) -> None:
        observed_deadlines.append(deadline)
        assert runtime.observations == 0
        clock.sleep(elapsed)

    lifecycle = EmulatorLifecycle(
        runtime,
        clock,
        ExitBudgets(startup=1, before_chord=0.2, exit=1, poll=0.05),
        before_output=before_output,
    )
    if elapsed < 1:
        assert lifecycle.run()["same_emulator_exited"] is True
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    else:
        with pytest.raises(TransitionError, match="transition deadline expired"):
            lifecycle.run()
        assert runtime.effects == []
        assert runtime.observations == 0
    assert observed_deadlines == [1.0]


def test_required_observation_failure_is_original_and_precedes_runtime_use() -> None:
    """A required collector refusal cannot be reduced to an ordinary game pass."""
    runtime = Runtime()
    failure = PermissionError(errno.EACCES, "required observation denied")

    def before_output(_deadline: float) -> None:
        raise failure

    with pytest.raises(PermissionError) as caught:
        EmulatorLifecycle(
            runtime, Clock(), ExitBudgets(), before_output=before_output
        ).run()
    assert caught.value is failure
    assert runtime.observations == 0
    assert runtime.effects == []


def test_chord_follows_live_output_barrier_and_observes_same_emulator_exit() -> None:
    """Require continuous live output before input and report the pinned exit."""
    runtime = Runtime()
    result = exercise(runtime)
    assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    minimum_observations = 5
    assert runtime.chord_at is not None
    assert runtime.chord_at >= minimum_observations
    assert result["emulator"] == {"pid": 41, "start": 100}
    assert result["same_emulator_exited"] is True
    assert result["launcher_code"] == 0


@pytest.mark.parametrize("case", ["recovers", "persistent", "replaced"])
def test_prechord_capture_waits_for_rendered_pixels_from_the_pinned_emulator(
    case: str,
) -> None:
    """Recover only with fresh pixels from the same live emulator before input."""

    class BlankingRuntime(Runtime):
        def checkpoint(self, name: str) -> dict[str, object]:
            first = not self.effects
            capture = super().checkpoint(name)
            if case == "replaced":
                self.emulator = ProcessIdentity(41, 101)
            if first or case == "persistent":
                raise BlankCheckpointError
            return capture

    runtime = BlankingRuntime()
    if case == "recovers":
        assert exercise(runtime)["same_emulator_exited"] is True
        assert runtime.effects == [
            "emulator-before-exit",
            "emulator-before-exit",
            "native-guide-start",
        ]
    else:
        match = "deadline expired" if case == "persistent" else "changed or died"
        with pytest.raises(TransitionError, match=match):
            exercise(runtime)
        assert "native-guide-start" not in runtime.effects


@pytest.mark.parametrize(
    "failure",
    [
        "launcher-error",
        "pre-crash",
        "self-exit",
        "withheld-readiness",
        "wrong-core",
        "blank-output",
        "capture-lost",
        "death-during-capture",
    ],
)
def test_prechord_failure_never_injects(failure: str) -> None:
    """Leave native input untouched when any pre-chord observation fails."""
    runtime = Runtime()
    runtime.failure = failure
    with pytest.raises((TransitionError, OSError)):
        exercise(runtime)
    assert "native-guide-start" not in runtime.effects


@pytest.mark.parametrize(
    "failure",
    [
        "ineffective-exit",
        "wrong-pid",
        "pid-reuse",
        "forced-teardown",
        "lease-lost",
        "post-launcher-error",
        "launcher-pending",
        "live-launcher-zero",
        "withhold-chord",
    ],
)
def test_incomplete_same_process_exit_fails(failure: str) -> None:
    """Reject incomplete input, lost ownership or an unobserved pinned exit."""
    runtime = Runtime()
    runtime.failure = failure
    with pytest.raises((TransitionError, InterruptedError)):
        exercise(runtime)
    assert runtime.effects == (
        ["emulator-before-exit"]
        if failure == "withhold-chord"
        else ["emulator-before-exit", "native-guide-start"]
    )


@pytest.mark.parametrize("diagnostic", ["signaled-after-chord", "missing-termination"])
def test_diagnostic_classification_does_not_veto_observed_exit(diagnostic: str) -> None:
    """Keep diagnostic rejection independent of observed shortcut acceptance."""
    runtime = Runtime()
    runtime.failure = diagnostic
    result = exercise(runtime)
    assert result["same_emulator_exited"] is True
    assert result["launcher_code"] == 0
    assert "emulator_termination" not in result
    assert runtime.effects == ["emulator-before-exit", "native-guide-start"]


def test_prechord_readiness_recovery_requires_a_new_continuous_interval() -> None:
    """An earlier live/output sample cannot survive a later pre-chord gap."""
    clock = Clock()

    class InterruptedReadiness(Runtime):
        """Lose and recover readiness within the continuous pre-chord interval."""

        def __init__(self) -> None:
            """Retain the observed gap and actual input-delivery time."""
            super().__init__()
            self.gap_observed: bool = False
            self.chord_time: float | None = None

        def observe(self) -> Observation:
            """Expose a temporary readiness gap without changing process identity."""
            row = super().observe()
            gap_start, gap_end = 0.1, 0.25
            if self.stage == "playing" and gap_start <= clock.now() < gap_end:
                self.gap_observed = True
                return dataclasses.replace(row, core_loaded=False)
            return row

        def guide_start(self) -> bool:
            """Record the actual chord time after readiness has recovered."""
            self.chord_time = clock.now()
            return super().guide_start()

    runtime = InterruptedReadiness()
    result = EmulatorLifecycle(
        runtime,
        clock,
        ExitBudgets(startup=1, before_chord=0.2, exit=1, poll=0.05),
    ).run()
    assert runtime.gap_observed is True
    earliest_chord = 0.45
    assert runtime.chord_time is not None
    assert runtime.chord_time >= earliest_chord
    assert result["same_emulator_exited"] is True


def test_xenia_preparation_does_not_consume_its_emulator_render_interval() -> None:
    """A late original actor still receives its finite output interval."""
    clock = Clock()

    class PreparedRuntime(Runtime):
        """Expose preparation followed by one original actor's rendered output."""

        def observe(self) -> Observation:
            """Keep the emulator absent until preparation actually finishes."""
            row = super().observe()
            if clock.now() < 37.5:
                return dataclasses.replace(
                    row,
                    emulator=None,
                    alive=False,
                    active_pid=None,
                    core_loaded=False,
                    rendered_content=False,
                )
            return dataclasses.replace(
                row, rendered_content=clock.now() >= 45, emulator_pinned_at=37.5
            )

    runtime = PreparedRuntime()
    result = EmulatorLifecycle(
        runtime=runtime, clock=clock, budgets=ExitBudgets(preparation=60)
    ).run()
    assert result["same_emulator_exited"] is True
    assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    assert clock.now() >= 47


class PreparationRuntime(Runtime):
    """Model one finite preparation and immutable original-actor pin."""

    def __init__(
        self,
        clock: Clock,
        *,
        prepared_at: float = 0.1,
        first_use: float = 0,
        render_after: float = 0,
        fault: str = "none",
    ) -> None:
        """Borrow a phase clock and independently controlled stage durations."""
        super().__init__()
        self.clock: Clock = clock
        self.prepared_at: float = prepared_at
        self.first_use: float = first_use
        self.render_after: float = render_after
        self.fault: str = fault
        self.pinned_at: float | None = None
        self.pinned_observations: int = 0

    def observe(self) -> Observation:
        """Charge first-use work from the pin, never from callback completion."""
        row = super().observe()
        if self.clock.now() < self.prepared_at:
            return dataclasses.replace(
                row,
                emulator=None,
                alive=False,
                active_pid=None,
                core_loaded=False,
                rendered_content=False,
            )
        if self.pinned_at is None:
            self.pinned_at = self.clock.now()
            self.clock.sleep(self.first_use)
        self.pinned_observations += 1
        row = dataclasses.replace(
            row,
            emulator_pinned_at=self.pinned_at,
            rendered_content=self.clock.now() >= self.pinned_at + self.render_after,
        )
        if self.pinned_observations > 1 and self.stage == "playing":
            if self.fault == "replacement":
                row = dataclasses.replace(row, emulator=ProcessIdentity(42, 101))
            elif self.fault == "pid-reuse":
                row = dataclasses.replace(row, emulator=ProcessIdentity(41, 101))
            elif self.fault == "missing":
                row = dataclasses.replace(row, emulator=None)
            elif self.fault == "dead":
                row = dataclasses.replace(row, alive=False)
            elif self.fault == "pin-reset":
                row = dataclasses.replace(row, emulator_pinned_at=self.clock.now())
        return row


def preparation_transition(runtime: PreparationRuntime) -> dict[str, object]:
    """Exercise selected-Xenia accounting from its original phase-entry clock."""
    return EmulatorLifecycle(
        runtime=runtime,
        clock=runtime.clock,
        budgets=ExitBudgets(
            preparation=2, startup=1, before_chord=0.2, exit=1, poll=0.05
        ),
        preparation_started=0,
    ).run()


@pytest.mark.parametrize("prepared_at", [0, 1.9, 1.95])
def test_original_pin_before_preparation_expiry_gets_one_render_budget(
    prepared_at: float,
) -> None:
    """Crossing preparation expiry after the pin cannot steal rendering time."""
    runtime = PreparationRuntime(Clock(), prepared_at=prepared_at, render_after=0.3)
    result = preparation_transition(runtime)
    timing = result["startup_timing"]
    assert isinstance(timing, dict)
    assert runtime.pinned_at is not None
    assert timing["preparation_started"] == 0
    assert timing["preparation_deadline"] == 2
    assert timing["emulator_pinned"] == runtime.pinned_at
    assert timing["render_deadline"] == runtime.pinned_at + 1
    assert timing["output_ready"] < timing["render_deadline"]
    assert result["same_emulator_exited"] is True


@pytest.mark.parametrize("prepared_at", [2, 2.05, math.inf])
def test_preparation_expiry_never_restarts_at_first_emulator(
    prepared_at: float,
) -> None:
    """No emulator, exact-boundary and late pins all refuse without input."""
    runtime = PreparationRuntime(Clock(), prepared_at=prepared_at)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.clock.now() == 2
    assert runtime.effects == []


@pytest.mark.parametrize("first_use", [0.85, 1, 1.1])
def test_first_use_and_continuous_readiness_consume_original_render_budget(
    first_use: float,
) -> None:
    """Callback completion and first readiness cannot reset the render deadline."""
    runtime = PreparationRuntime(Clock(), first_use=first_use)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.effects == []


@pytest.mark.parametrize(
    "fault", ["replacement", "pid-reuse", "missing", "dead", "pin-reset"]
)
def test_preparation_split_never_tolerates_loss_or_reset_of_original_pin(
    fault: str,
) -> None:
    """One observed original actor cannot be replaced, recovered or recharged."""
    runtime = PreparationRuntime(Clock(), fault=fault)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.effects == []


def test_launch_work_remains_inside_preparation_from_phase_entry() -> None:
    """Starting observation later cannot move the absolute preparation boundary."""
    clock = Clock()
    clock.sleep(1.5)
    runtime = PreparationRuntime(clock, prepared_at=2.1)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert clock.now() == 2
    assert runtime.effects == []


@pytest.mark.parametrize("receipt", [None, True, -1, 100, math.nan, math.inf])
def test_preparation_requires_a_current_finite_original_pin_receipt(
    receipt: float | None,
) -> None:
    """Missing, stale, future or malformed pin clocks never admit native input."""
    clock = Clock()

    class InvalidReceipt(PreparationRuntime):
        """Preserve actual actor state while corrupting only its pin receipt."""

        def observe(self) -> Observation:
            """Return an invalid boundary only once an emulator exists."""
            row = super().observe()
            return dataclasses.replace(row, emulator_pinned_at=receipt)

    runtime = InvalidReceipt(clock)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.effects == []


@pytest.mark.parametrize("initial", [2, 2.1])
def test_expired_preparation_never_starts_first_use_observation(initial: float) -> None:
    """Work already spent launching remains charged before the first callback."""
    clock = Clock()
    clock.sleep(initial)
    runtime = PreparationRuntime(clock)
    with pytest.raises(TransitionError):
        preparation_transition(runtime)
    assert runtime.observations == 0
    assert runtime.effects == []


@pytest.mark.parametrize("budget", ["exit", "preparation"])
@pytest.mark.parametrize("value", [0, -1, math.inf, math.nan])
def test_unbounded_or_nonpositive_deadlines_are_rejected(
    budget: str, value: float
) -> None:
    """Refuse deadlines that cannot bound an owned lifecycle operation."""
    with pytest.raises(ValueError, match=r"\S"):
        ExitBudgets(**{budget: value})


class ProcessRuntime(Runtime):
    """Use real pidfds and filesystem readiness at the same public boundary."""

    def __init__(self, child: subprocess.Popen[bytes], ready: Path) -> None:
        """Pin the owned child with a pidfd and borrow its readiness path."""
        super().__init__()
        self.child: subprocess.Popen[bytes]
        self.ready: Path
        self.child, self.ready = child, ready
        self.descriptor: int = os.pidfd_open(child.pid)
        self.emulator: ProcessIdentity = ProcessIdentity(child.pid, 1)
        self.emulator_pinned_at: float | None = None
        self.sent: bool = False

    def observe(self) -> Observation:
        """Observe real pidfd liveness and launcher completion independently."""
        row = super().observe()
        alive = not bool(select.select([self.descriptor], [], [], 0)[0])
        code = self.child.poll()
        termination = None
        if code is not None:
            termination = "signaled" if code < 0 else "exited"
        return dataclasses.replace(
            row,
            alive=alive,
            launcher_code=code,
            rendered_content=self.ready.is_file(),
            emulator_termination=termination,
            emulator_pinned_at=self.emulator_pinned_at,
        )

    def guide_start(self) -> bool:
        """Send the exit request through the owned child's input pipe."""
        # This is a host process seam, not synthetic native input proof.
        super().guide_start()
        stream = self.child.stdin
        if stream is None:
            message = "Process fixture has no owned input channel"
            raise RuntimeError(message)
        stream.write(b"exit\n")
        stream.flush()
        self.child.wait(timeout=2)
        return True


@pytest.mark.parametrize("phased", [False, True])
def test_real_process_exit_requires_readiness_and_owned_input(
    tmp_path: Path, *, phased: bool
) -> None:
    """Observe a real pidfd exit only after readiness and owned pipe input."""
    ready = tmp_path / "ready"
    clock = ProductionClock()
    phase_started = clock.now()
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled readiness/exit fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "ready_exit.py"),
            str(ready),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    runtime = ProcessRuntime(child, ready)
    try:
        output = child.stdout
        assert output is not None
        assert select.select([output], [], [], 2)[0], "Process readiness timed out"
        assert output.readline() == b"ready\n"
        assert ready.is_file()
        if phased:
            runtime.emulator = ProcessIdentity(child.pid, process_stat(child.pid)[1])
            runtime.emulator_pinned_at = clock.now()
            result = EmulatorLifecycle(
                runtime=runtime,
                clock=clock,
                budgets=ExitBudgets(
                    preparation=5, startup=2, before_chord=0.02, exit=1, poll=0.01
                ),
                preparation_started=phase_started,
            ).run()
            timing = result["startup_timing"]
            assert isinstance(timing, dict)
            assert timing["preparation_started"] == phase_started
            assert timing["emulator_pinned"] == runtime.emulator_pinned_at
            assert timing["output_ready"] < timing["render_deadline"]
        else:
            result = exercise(runtime)
        assert child.returncode == 0
        assert result["emulator"] == {
            "pid": child.pid,
            "start": runtime.emulator.start,
        }
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    finally:
        os.close(runtime.descriptor)
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=2)
        if child.stdin is not None:
            child.stdin.close()
        if child.stdout is not None:
            child.stdout.close()


class DiagnosticProcessRuntime(ProcessRuntime):
    """Keep real process exit independent of rejected private diagnostics."""

    def __init__(
        self, child: subprocess.Popen[bytes], ready: Path, output: PrivateOutput
    ) -> None:
        """Borrow the private output consumer alongside the pinned child."""
        super().__init__(child, ready)
        self.output: PrivateOutput = output

    def observe(self) -> Observation:
        """Attach only complete private diagnostics to actual process state."""
        row = super().observe()
        complete = (
            self.output.read_complete(timeout=2)
            if row.launcher_code is not None
            else None
        )
        return dataclasses.replace(
            row,
            emulator_termination=(
                stock_termination(complete).kind if complete is not None else None
            ),
        )


def test_observed_process_exit_passes_with_logging_error_and_no_frontend(
    tmp_path: Path,
) -> None:
    """Exercise exit acceptance, not native input, graceful shutdown or recovery."""
    ready = tmp_path / "ready"
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled logging-error fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "logging_error_exit.py"),
            str(ready),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stream = child.stderr
    assert stream is not None
    retained = PrivateOutput(stream)
    runtime = DiagnosticProcessRuntime(child, ready, retained)
    try:
        output = child.stdout
        assert output is not None
        assert select.select([output], [], [], 2)[0], "Process readiness timed out"
        assert output.readline() == b"ready\n"
        assert runtime.observe().alive is True
        result = exercise(runtime)
        assert child.returncode == 0
        assert runtime.observe().alive is False
        complete = retained.read_complete(timeout=2)
        assert complete is not None
        classification = stock_termination(complete)
        assert classification.kind is None
        assert classification.reason == "logging-error"
        assert result["emulator"] == {"pid": child.pid, "start": 1}
        assert result["same_emulator_exited"] is True
        assert result["launcher_code"] == 0
        assert result.get("emulator_termination") is None
        assert result.get("frontend_ready") is not True
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
        minimum_observations = 5
        assert runtime.chord_at is not None
        assert runtime.chord_at >= minimum_observations
    finally:
        os.close(runtime.descriptor)
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=2)
        retained.close()
        if child.stdin is not None:
            child.stdin.close()
        if child.stdout is not None:
            child.stdout.close()


def stock_log(*messages: bytes) -> bytes:
    """Use the inspected stock logger envelope, without native-proof claims."""
    return b"".join(
        b"2026-10-29 12:00:00,000 " + message + b"\n" for message in messages
    )


@pytest.mark.parametrize(
    ("output", "expected", "reason"),
    [
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            "exited",
            None,
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:808):launch "
                    b"Emulator terminated by signal (Terminated: 15)"
                ),
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            "signaled",
            None,
        ),
        (b"", None, "unterminated-output"),
        (
            stock_log(
                b"DEBUG (emulatorlauncher.py:810):launch "
                b"Exiting configgen with status 0"
            ),
            None,
            "launch-record-count",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                b"ERROR (emulatorlauncher.py:780):launch configgen exception: ",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "exception-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            )[:-1],
            None,
            "unterminated-output",
        ),
        (b"--- Logging error ---\n", None, "logging-error"),
        (
            b"private prefix emulatorlauncher.py malformed\n",
            None,
            "malformed-launcher-record",
        ),
        (
            b"private prefix Traceback (most recent call last):\n",
            None,
            "unscoped-termination-marker",
        ),
        (
            stock_log(
                b"DEBUG (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "invalid-version-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 1"
                ),
            ),
            None,
            "invalid-final-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            )
            + b"private trailing output\n",
            None,
            "trailing-output",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                b"WARNING (emulatorlauncher.py:808):launch private unknown record",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "unrecognized-launch-record",
        ),
        (
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ),
            None,
            "launch-record-count",
        ),
    ],
)
def test_stock_termination_requires_complete_unambiguous_launcher_records(
    output: bytes, expected: str | None, reason: str | None
) -> None:
    """Classify only bounded complete stock bytes and retain fixed rejection reasons."""
    classification = stock_termination(output)
    assert classification.kind == expected
    assert classification.reason == reason


@pytest.mark.parametrize(
    ("exception", "category", "condition", "number"),
    [
        (
            b"TypeError: not all arguments converted during string formatting",
            "TypeError",
            "format-arguments",
            None,
        ),
        (
            b"ValueError: I/O operation on closed file.",
            "ValueError",
            "closed-stream",
            None,
        ),
        (
            b"UnicodeEncodeError: private-title-secret",
            "UnicodeEncodeError",
            "encoding-error",
            None,
        ),
        (
            b"BrokenPipeError: [Errno 32] private-title-secret",
            "BrokenPipeError",
            "os-error",
            32,
        ),
        (b"OSError: [Errno 5] private-title-secret", "OSError", "os-error", 5),
        (b"OSError: [Errno 99999] private-title-secret", "OSError", "unknown", None),
        (b"OSError: [Errno 0] private-title-secret", "OSError", "unknown", None),
        (b"TypeError: private-title-secret", "TypeError", "unknown", None),
        (b"ValueError: private-title-secret", "ValueError", "unknown", None),
        (b"PrivateError: private-title-secret", "unknown", "unknown", None),
    ],
)
def test_logging_error_retains_only_fixed_categories_and_pinned_frames(
    exception: bytes, category: str, condition: str, number: int | None
) -> None:
    """Exception messages and unknown frame identities cannot cross the parser."""
    output = (
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        b'  File "/usr/lib/python3.12/logging/__init__.py", line 1163, in emit\n'
        b"    private-title-secret\n"
        b'  File "/private-title-secret", line 123, in private_function\n'
        + exception
        + (
            b"\nCall stack:\n"
            b'  File "/usr/lib/python3.12/site-packages/configgen/utils/'
            b'logger.py", line 47, in write\n'
            b"Message: 'private-title-secret'\nArguments: ('private-title-secret',)\n"
        )
    )
    decision = stock_termination(output)
    assert decision.kind is None
    assert decision.reason == "logging-error"
    evidence = decision.logging_error
    assert evidence is not None
    assert evidence.exception == category
    assert evidence.condition == condition
    assert evidence.errno == number
    assert evidence.frames == (("stdlib-stream-emit", 1163), ("stock-stream-write", 47))
    assert evidence.unknown_frames is True
    assert "private-title-secret" not in repr(dataclasses.asdict(decision))
    assert "private_function" not in repr(dataclasses.asdict(decision))


@pytest.mark.parametrize(
    ("body", "status"),
    [
        (b"Traceback (most recent call last):\nTypeError: private\n", "unknown"),
        (b"x" * 8193, "truncated"),
        (b"\n" * 129, "truncated"),
        (
            (
                b"Traceback (most recent call last):\nTypeError: private\n"
                b"Call stack:\nMessage: private\n"
            ),
            "recognized",
        ),
    ],
)
def test_logging_error_bounds_and_missing_envelope_never_supply_exit(
    body: bytes, status: str
) -> None:
    """Missing boundaries and oversized diagnostics stay explicitly incomplete."""
    decision = stock_termination(b"--- Logging error ---\n" + body + b"\n")
    assert decision.kind is None
    assert decision.reason == "logging-error"
    assert decision.logging_error is not None
    assert decision.logging_error.status == status


def test_logging_error_does_not_read_message_arguments_as_traceback() -> None:
    """A second error or private payload cannot become the first exception."""
    decision = stock_termination(
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        b"PrivateError: private\nCall stack:\nMessage: private\n"
        b"TypeError: not all arguments converted during string formatting\n"
        b"--- Logging error ---\nValueError: I/O operation on closed file.\n"
    )
    assert decision.logging_error is not None
    assert decision.logging_error.exception == "unknown"
    assert decision.logging_error.condition == "unknown"
    assert decision.logging_error.additional_markers is True


@pytest.mark.parametrize(("count", "status"), [(8, "recognized"), (9, "truncated")])
def test_logging_error_bounds_known_frames(count: int, status: str) -> None:
    """Even repeated recognized frames cannot grow the published record."""
    output = (
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        + b'  File "/usr/lib/python3.12/logging/__init__.py", line 1163, in emit\n'
        * count
        + b"OSError: [Errno 5] private\nCall stack:\nMessage: private\n"
    )
    decision = stock_termination(output)
    assert decision.kind is None
    evidence = decision.logging_error
    assert evidence is not None
    assert evidence.status == status
    maximum_frames = 8
    assert len(evidence.frames) == (maximum_frames if count == maximum_frames else 0)


@pytest.mark.parametrize(
    "frame",
    [
        b'  File "/private/logging/__init__.py", line 1163, in emit',
        b'  File "/usr/lib/python3.12/logging/__init__.py", line 1162, in emit',
        (
            b'  File "/usr/lib/python3.12/logging/__init__.py", '
            b"line 1163, in private_function"
        ),
    ],
)
def test_logging_error_rejects_public_frame_lookalikes(frame: bytes) -> None:
    """A basename, line or function match alone cannot identify a stock frame."""
    decision = stock_termination(
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        + frame
        + b"\nValueError: private\nCall stack:\nMessage: private\n"
    )
    evidence = decision.logging_error
    assert evidence is not None
    assert evidence.frames == ()
    assert evidence.unknown_frames is True


@pytest.mark.parametrize(
    ("size", "status"), [(8192, "recognized"), (8193, "truncated")]
)
def test_logging_error_byte_boundary_includes_message_delimiter(
    size: int, status: str
) -> None:
    """The envelope limit accepts its boundary, not one extra private byte."""
    prefix = b"--- Logging error ---\nTraceback (most recent call last):\n"
    suffix = b"\nTypeError: private\nCall stack:\nMessage: "
    output = (
        prefix
        + b" " * (size - len(prefix) - len(suffix))
        + suffix
        + b"private-title-secret\n"
    )
    decision = stock_termination(output)
    evidence = decision.logging_error
    assert decision.kind is None
    assert evidence is not None
    assert evidence.status == status
    assert "private-title-secret" not in repr(dataclasses.asdict(decision))


@pytest.mark.parametrize(("count", "status"), [(128, "recognized"), (129, "truncated")])
def test_logging_error_line_boundary_is_finite(count: int, status: str) -> None:
    """Short-line diagnostics obey the line limit independently of byte size."""
    output = (
        b"--- Logging error ---\nTraceback (most recent call last):\n"
        + b" \n" * (count - 4)
        + b"TypeError: private\nCall stack:\nMessage: private\n"
    )
    decision = stock_termination(output)
    assert decision.kind is None
    assert decision.logging_error is not None
    assert decision.logging_error.status == status


@pytest.mark.parametrize("prefix", [b"", b"emulator diagnostic without newline"])
@pytest.mark.parametrize(
    "negative",
    [
        (
            b"DEBUG (emulatorlauncher.py:808):launch "
            b"Emulator terminated by signal (SIGTERM)"
        ),
        (b"ERROR (emulatorlauncher.py:780):launch configgen exception: failure"),
        b"WARNING (emulatorlauncher.py:808):launch ambiguous termination",
        (b"DEBUG (emulatorlauncher.py:808):launch Emulator terminated by signal ("),
        b"DEBUG (emulatorlauncher.py:808:launch incomplete termination",
    ],
)
def test_unterminated_stock_records_remain_diagnostic_not_natural_exit_proof(
    prefix: bytes, negative: bytes
) -> None:
    """Reject negative stock records even when adjacent writes lack a newline."""
    output = (
        stock_log(b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1")
        + prefix
        + stock_log(negative)
        + stock_log(
            b"DEBUG (emulatorlauncher.py:810):launch Exiting configgen with status 0"
        )
    )
    assert stock_termination(output).kind != "exited"


@pytest.mark.parametrize("negative", [False, True])
def test_real_merged_stream_preserves_split_stock_records(*, negative: bool) -> None:
    """Separate writes and stderr preserve bounded diagnostic classification."""
    output = stock_log(b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1")
    if negative:
        output += b"emulator diagnostic without newline" + stock_log(
            b"DEBUG (emulatorlauncher.py:808):launch "
            b"Emulator terminated by signal (SIGTERM)"
        )
    output += stock_log(
        b"DEBUG (emulatorlauncher.py:810):launch Exiting configgen with status 0"
    )
    child = subprocess.Popen(  # noqa: S603 - Run only controlled split byte writes.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "split_output.py"),
            output.hex(),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    stream = child.stdout
    assert stream is not None
    retained = PrivateOutput(stream)
    try:
        assert child.wait(timeout=5) == 0
        complete = retained.read_complete(timeout=2)
        assert complete is not None
        assert complete == output
        decision = stock_termination(complete)
        assert decision.kind == (None if negative else "exited")
        assert decision.reason == ("malformed-launcher-record" if negative else None)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        retained.close()


def test_complete_private_stream_at_retention_limit_can_classify_stock_logs() -> None:
    """Exactly 8 MiB remains complete and available for diagnostic parsing."""
    version = stock_log(b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1")
    final = stock_log(
        b"DEBUG (emulatorlauncher.py:810):launch Exiting configgen with status 0"
    )
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled retention-limit fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "retention_limit.py"),
            version.hex(),
            final.hex(),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    stream = child.stdout
    assert stream is not None
    retained = PrivateOutput(stream)
    try:
        assert child.wait(timeout=5) == 0
        complete = retained.read_complete(timeout=2)
        assert complete is not None
        assert len(complete) == 8 * 1024 * 1024
        decision = stock_termination(complete)
        assert decision.kind == "exited"
        assert decision.reason is None
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        retained.close()


def test_oversized_private_stream_drains_while_child_remains_live() -> None:
    """Exceed pipe capacity and the retention cap before waiting for owned input."""
    child = subprocess.Popen(  # noqa: S603 - Controlled output producer in the selected interpreter.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "oversized_output.py"),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    stream, ready, commands = child.stdout, child.stderr, child.stdin
    assert stream is not None
    assert ready is not None
    assert commands is not None
    retained = PrivateOutput(stream)
    try:
        assert select.select([ready], [], [], 5)[0], "Oversize writer blocked"
        assert ready.readline() == b"drained\n"
        assert child.poll() is None
        assert retained.retained_bytes == 8 * 1024 * 1024
        assert retained.read_complete(timeout=0.01) is None
        observation = retained.observation()
        assert observation["overflow"] is True
        assert observation["eof"] is False
        assert observation["read_failed"] is False
        commands.write(b"exit\n")
        commands.flush()
        assert child.wait(timeout=5) == 0
        assert retained.read_complete(timeout=2) is None
        assert retained.observation()["eof"] is True
        assert retained.retained_bytes == 8 * 1024 * 1024
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        retained.close()
        commands.close()
        ready.close()


def test_private_stream_close_failure_still_discards_retained_bytes() -> None:
    """A failed pipe close cannot leave private output retained after cleanup."""
    reader, writer = os.pipe()
    with os.fdopen(writer, "wb", buffering=0) as sink:
        sink.write(b"private emulator output\n")
    with os.fdopen(reader, "rb", buffering=0) as stream:
        retained = PrivateOutput(stream)
        try:
            assert retained.read_complete(timeout=2) == b"private emulator output\n"
            os.close(stream.fileno())
            with pytest.raises(OSError, check=lambda error: error.errno == errno.EBADF):
                retained.close()
            assert retained.retained_bytes == 0
            assert retained.read_complete(timeout=0.01) is None
        finally:
            retained.close()


def test_launcher_completion_without_stream_eof_keeps_classification_unavailable() -> (
    None
):
    """An inherited writer cannot supply complete diagnostic stream bytes."""
    reader, writer = os.pipe()
    retained = PrivateOutput(os.fdopen(reader, "rb", buffering=0))
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled inherited-writer fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "write_output.py"),
            stock_log(
                b"INFO (emulatorlauncher.py:700):launch Batocera version: 43.1",
                (
                    b"DEBUG (emulatorlauncher.py:810):launch "
                    b"Exiting configgen with status 0"
                ),
            ).hex(),
        ],
        stdout=writer,
        stderr=subprocess.STDOUT,
    )
    try:
        assert child.wait(timeout=5) == 0
        # Keep the extra writer open, as a surviving stock descendant could.
        assert retained.read_complete(timeout=0.05) is None
        observation = retained.observation()
        assert observation["eof"] is False
        assert observation["overflow"] is False
        assert observation["read_failed"] is False
        retained.close()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=2)
        os.close(writer)
        retained.close()


class SignaledProcessRuntime(ProcessRuntime):
    """Track a test-sent signal even when the launcher normalizes its status."""

    def observe(self) -> Observation:
        """Keep teardown attribution even when the launcher normalizes status."""
        row = super().observe()
        return dataclasses.replace(
            row,
            launcher_code=0 if not row.alive else None,
            forced_teardown=self.sent,
        )

    def guide_start(self) -> bool:
        """Terminate only the pinned child and record the forced teardown."""
        Runtime.guide_start(self)
        self.sent: bool = True
        signal.pidfd_send_signal(self.descriptor, signal.SIGTERM)
        self.child.wait(timeout=2)
        return True


def test_sent_signal_cannot_pass_even_with_normalized_launcher_zero(
    tmp_path: Path,
) -> None:
    """Reject teardown-induced death despite a normalized zero launcher status."""
    ready = tmp_path / "ready"
    child = subprocess.Popen(  # noqa: S603 - Run only the controlled owned-signal fixture.
        [
            sys.executable,
            str(EXECUTABLE_FIXTURES / "ready_exit.py"),
            str(ready),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    runtime = SignaledProcessRuntime(child, ready)
    try:
        output = child.stdout
        assert output is not None
        assert select.select([output], [], [], 2)[0], "Process readiness timed out"
        assert output.readline() == b"ready\n"
        with pytest.raises(TransitionError):
            exercise(runtime)
        assert child.returncode == -signal.SIGTERM
        assert runtime.observe().launcher_code == 0
        assert runtime.effects == ["emulator-before-exit", "native-guide-start"]
    finally:
        os.close(runtime.descriptor)
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=2)
        if child.stdin is not None:
            child.stdin.close()
        if child.stdout is not None:
            child.stdout.close()
