"""The five stock receiver scenario operations."""

import os
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.integration_cases import RECEIVER_CASES

from .evidence import (
    CHORD_LENGTH,
    COMMAND_RELEASES,
    FULL_CHORD_LENGTH,
    HOLD,
    CaseRow,
    ProbeError,
    ScenarioEvidence,
    buttons,
    chord_events,
    file_identity,
    keys,
    require,
    sources,
)
from .polling import wait_for

if TYPE_CHECKING:
    from .scenarios_contract import PointerOwner, ScenarioOwner


def held_chord(
    self: "ScenarioOwner",
    row: ScenarioEvidence,
    chord: Sequence[str],
    *,
    button: int | None = None,
    pointer: bool = False,
) -> None:
    """Require exact key ordering and held duration, then prove full release."""
    button = self.code("BTN_START") if button is None else button
    down, up = chord_events(chord, "press"), chord_events(chord, "release")
    self.active_receiver().reset_pointer()
    self.combo(button, pressed=True)
    try:
        self.active_receiver().until(
            row, lambda events: len(keys(events)) >= len(down), "chord press"
        )
        require(keys(row["events"]) == down, "unexpected chord press sequence")
        row["events"].extend(self.active_receiver().collect(HOLD))
        require(
            keys(row["events"]) == down,
            "held action released or repeated before controller release",
        )
        row["held_keys_during_hold"] = self.active_receiver().held()
        require(
            row["held_keys_during_hold"] == sorted(chord),
            "X11 held key state differs",
        )
    finally:
        self.combo(button, pressed=False)
    self.active_receiver().until(
        row,
        lambda events: len(keys(events)) >= len(down) + len(up),
        "chord release",
    )
    row["events"].extend(self.active_receiver().collect(0.08))
    require(keys(row["events"]) == down + up, "unexpected full chord event sequence")
    require(
        not buttons(row["events"]),
        "shortcut key leaked as an unexpected pointer button",
    )
    require(not self.active_receiver().held(), "X11 key remained held after release")
    key_rows = [event for event in row["events"] if event["kind"] == "key"]
    row["held_duration_ms"] = (
        key_rows[len(chord)]["server_time_ms"] - key_rows[0]["server_time_ms"]
    ) & 0xFFFFFFFF
    require(
        row["held_duration_ms"] >= HOLD * 1000 - 20,
        "held action duration was shortened",
    )
    if pointer:
        first_key = next(
            index for index, event in enumerate(row["events"]) if event["kind"] == "key"
        )
        require(
            any(
                event["kind"] == "motion" and event["x"] == 0 and event["y"] == 0
                for event in row["events"][:first_key]
            ),
            "stock exit pointer reset did not precede chord",
        )


def pointer_button(self: "PointerOwner", row: CaseRow) -> None:
    """Require a single held BTN_LEFT click with no shortcut-key leakage."""
    self.prepare_pointer_button()
    self.combo(self.code("BTN_SOUTH"), pressed=True)
    try:
        self.active_receiver().until(
            row, lambda events: bool(buttons(events)), "stock context button press"
        )
        row["events"].extend(self.active_receiver().collect(HOLD))
        require(
            buttons(row["events"]) == [[1, "press"]], "button hold sequence differs"
        )
    finally:
        self.combo(self.code("BTN_SOUTH"), pressed=False)
    self.active_receiver().until(
        row,
        lambda events: len(buttons(events)) >= COMMAND_RELEASES,
        "stock context button release",
    )
    row["events"].extend(self.active_receiver().collect(0.08))
    require(
        buttons(row["events"]) == [[1, "press"], [1, "release"]]
        and not keys(row["events"]),
        "stock BTN_LEFT context did not produce exactly one click "
        "without shortcut leakage",
    )
    button_rows = [event for event in row["events"] if event["kind"] == "button"]
    row["held_duration_ms"] = (
        button_rows[1]["server_time_ms"] - button_rows[0]["server_time_ms"]
    ) & 0xFFFFFFFF
    require(row["held_duration_ms"] >= HOLD * 1000 - 20, "button hold was shortened")


def loss_and_recreation(self: "ScenarioOwner", row: CaseRow) -> None:
    """Prove graceful source loss releases held keys and first reuse works."""
    chord = ["Control_L", "F12"]
    row["source_removal_mode"] = "graceful_SIGTERM"
    self.combo(self.code("BTN_START"), pressed=True)
    try:
        self.active_receiver().until(
            row,
            lambda events: len(keys(events)) >= CHORD_LENGTH,
            "pre-disconnect held chord",
        )
        require(
            keys(row["events"]) == chord_events(chord, "press"),
            "pre-disconnect sequence differs",
        )
        row["events"].extend(self.active_receiver().collect(HOLD))
        self.stop_evmapy(graceful=True)
        wait_for(
            "shortcut source revoked after owned evmapy exit",
            lambda: (
                not any(
                    source.get("sysname") == self.shortcut_sysname
                    for source in sources(self.status())
                )
            ),
            4,
        )
        try:
            self.active_receiver().until(
                row,
                lambda events: len(keys(events)) >= FULL_CHORD_LENGTH,
                "disconnect releases",
                2,
            )
        except ProbeError:
            row["disconnect_error"] = (
                "no complete X11 release after owned shortcut source removal"
            )
        row["events"].extend(self.active_receiver().collect(0.1))
        row["held_after_disconnect"] = self.active_receiver().held()
        row["disconnect_sequence"] = keys(row["events"])
        # Graceful stock uinput destruction and transport source revocation
        # can release in different orders. Require each held key exactly
        # once, with no extra key or button events and no stuck state.
        sequence = keys(row["events"])
        row["disconnect_passed"] = (
            sequence[:2] == chord_events(chord, "press")
            and sorted(sequence[2:]) == sorted(chord_events(chord, "release"))
            and not buttons(row["events"])
            and not row["held_after_disconnect"]
        )
    finally:
        self.combo(self.code("BTN_START"), pressed=False)
    self.active_pad().close()
    self.pad = None
    self.release_pad_configuration()
    self.new_pad()
    self.start_evmapy()
    self.context("trial-recreated", {"exit": ["KEY_LEFTCTRL", "KEY_F12"]})
    # The first combo must work without a clearing cycle. A worker-only
    # release can leave the stock final uinput kernel state held, suppressing
    # this first new press. Keep that failure visible.
    recreated: ScenarioEvidence = {"events": []}
    try:
        self.held_chord(recreated, chord)
    except ProbeError as error:
        row["recreated_first_use_passed"] = False
        row["recreated_first_use_error"] = str(error)
        recreated["events"].extend(self.active_receiver().collect(0.2))
    else:
        row["recreated_first_use_passed"] = True
    finally:
        row["recreated_events"] = recreated["events"]
        row["recreated_held_duration_ms"] = recreated.get("held_duration_ms")
        row["held_after_recreated_first_use"] = self.active_receiver().held()
    require(
        row.get("recreated_first_use_passed") is True,
        "first combo after source recreation failed",
    )
    require(
        row["disconnect_passed"],
        "source removal left held state or changed disconnect event sequence",
    )


def command_release(self: "ScenarioOwner", row: CaseRow, counter: Path) -> None:
    """Observe command-on-release twice, including graceful shortcut loss."""

    def count() -> int:
        require(
            file_identity(counter) == self.owned_files[counter],
            "command counter identity changed",
        )
        data = counter.read_bytes() if counter.exists() else b""
        value = data.count(b"command\n")
        observations = row.setdefault("command_count_observations", [])
        if not observations or observations[-1] != value:
            observations.append(value)
        require(data == b"command\n" * value, "stock command wrote unexpected data")
        require(
            value <= COMMAND_RELEASES,
            "stock command executed " + str(value) + " times for two release actions",
        )
        return value

    self.combo(self.code("BTN_START"), pressed=True)
    try:
        row["events"].extend(self.active_receiver().collect(0.4))
        row["command_count_before_release"] = count()
        require(count() == 0, "stock command ran on press rather than release")
    finally:
        self.combo(self.code("BTN_START"), pressed=False)
    wait_for("stock command action on controller release", lambda: count() == 1, 3)
    row["events"].extend(self.active_receiver().collect(0.35))
    row["command_count_after_release"] = count()
    require(
        count() == 1 and not keys(row["events"]) and not buttons(row["events"]),
        "command count differs or shortcut command key leaked into X11",
    )
    # Graceful stock evmapy shutdown destroys its held shortcut keyboard.
    # Its real release is another stock hotkeygen command action, not a
    # helper-generated shortcut event. Expect exactly one execution for it.
    row["source_removal_mode"] = "graceful_SIGTERM"
    self.combo(self.code("BTN_START"), pressed=True)
    try:
        row["events"].extend(self.active_receiver().collect(0.3))
        row["command_count_while_held_again"] = count()
        require(count() == 1, "second command press executed before release")
        self.stop_evmapy(graceful=True)
        wait_for(
            "command shortcut source revocation",
            lambda: (
                not any(
                    source.get("sysname") == self.shortcut_sysname
                    for source in sources(self.status())
                )
            ),
            4,
        )
        wait_for(
            "one stock command for graceful shortcut-device release",
            lambda: count() == COMMAND_RELEASES,
            3,
        )
        row["events"].extend(self.active_receiver().collect(0.35))
        row["command_count_after_source_removal"] = count()
        require(
            count() == COMMAND_RELEASES,
            "graceful source removal did not execute exactly one "
            "additional stock command",
        )
        require(
            not keys(row["events"]) and not buttons(row["events"]),
            "command-source removal leaked a shortcut key or button",
        )
    finally:
        self.combo(self.code("BTN_START"), pressed=False)


def run_receiver_cases(self: "ScenarioOwner") -> None:
    """Execute the five shared stock receiver scenarios before destruction."""
    selected = os.environ.get("GOW_INPUT_TRIAL_CASE")
    if selected is not None and selected not in RECEIVER_CASES:
        message = "GOW_INPUT_TRIAL_CASE must name a supported receiver scenario"
        raise ProbeError(message)
    self.selected_case = selected
    self.result["selected_case"] = selected
    self.setup()
    first = ["Control_L", "F12"]
    self.context(
        "trial-chord-one",
        {"exit": ["KEY_LEFTCTRL", "KEY_F12"], "menu": ["BTN_LEFT"]},
    )
    self.case(
        "stock_combo_exit_held_and_pointer_reset",
        {
            "keys": chord_events(first, "press") + chord_events(first, "release"),
            "held_ms_minimum": HOLD * 1000 - 20,
            "pointer_reset_before_keys": [0, 0],
        },
        lambda row: self.held_chord(row, first, pointer=True),
    )
    self.case(
        "stock_context_pointer_button",
        {"buttons": [[1, "press"], [1, "release"]], "keys": []},
        self.pointer_button,
    )
    second = ["Shift_L", "F11"]
    self.context("trial-chord-two", {"exit": ["KEY_LEFTSHIFT", "KEY_F11"]})
    self.case(
        "context_switch_without_shortcut_leakage",
        {"keys": chord_events(second, "press") + chord_events(second, "release")},
        lambda row: self.held_chord(row, second),
    )
    self.context("trial-disconnect", {"exit": ["KEY_LEFTCTRL", "KEY_F12"]})
    self.case(
        "held_graceful_source_removal_and_recreation",
        {
            "press": chord_events(first, "press"),
            "release_each_once_any_order": first,
            "source_removal_mode": "graceful_SIGTERM",
            "disconnect_release_timeout_seconds": 2,
            "held_after_disconnect": [],
            "recreated_keys": chord_events(first, "press")
            + chord_events(first, "release"),
        },
        self.loss_and_recreation,
    )
    counter = self.work_directory() / "command-count"
    with counter.open("xb"):
        self.remember(counter)
    # The command itself is handled only by stock hotkeygen's release path.
    # A path created by mkdtemp under /var/run contains no shell metacharacters.
    command = "printf 'command\\n' >> " + str(counter)
    self.context("trial-command", {"exit": command})
    self.case(
        "stock_command_once_per_stock_release",
        {
            "keys": [],
            "buttons": [],
            "command_count_before_release": 0,
            "command_count_after_release": 1,
            "command_count_while_held_again": 1,
            "command_count_after_source_removal": 2,
            "source_removal_mode": "graceful_SIGTERM",
        },
        lambda row: self.command_release(row, counter),
    )
    require(
        not self.active_receiver().held(),
        "receiver still has a diagnostic key held at completion",
    )
    self.result["unexpected_receiver_event_count"] = self.active_receiver().unknown
    require(
        not self.active_receiver().unknown,
        "unexpected receiver input was discarded without recording identities",
    )
    self.result["status"] = (
        "passed" if all(row["status"] == "passed" for row in self.cases) else "failed"
    )
