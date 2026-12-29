"""Typed receiver evidence and owned-entry admission."""

import os
import stat
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Literal, Protocol, TypedDict, runtime_checkable

ASSET_ROOT = Path("/opt/gow-full-x86")


STATUS = Path("/run/gow-full-x86-input-transport.json")


HOLD = 0.25


TIMEOUT = 12.0


KEY_PRESS = 2


KEY_RELEASE = 3


BUTTON_PRESS = 4


BUTTON_RELEASE = 5


POINTER_MOTION = 6


IS_VIEWABLE = 2


CHORD_LENGTH = 2


FULL_CHORD_LENGTH = 4


COMMAND_RELEASES = 2


COMMAND_OUTPUT_TAIL_LIMIT = 1024


type FileIdentity = tuple[int, int, int, int]


type KeySequence = list[list[str]]


type ButtonSequence = list[list[int | str]]


class EventTiming(TypedDict):
    """Receiver timestamps use relative microseconds and X11 milliseconds."""

    at_us: int
    server_time_ms: int


class KeyEvent(EventTiming):
    """One allowlisted key transition addressed to the owned window."""

    kind: Literal["key"]
    key: str
    action: Literal["press", "release"]


class ButtonEvent(EventTiming):
    """One allowlisted pointer-button transition."""

    kind: Literal["button"]
    button: int
    action: Literal["press", "release"]


class MotionEvent(EventTiming):
    """One pointer position in root-window coordinates."""

    kind: Literal["motion"]
    x: int
    y: int


type Event = KeyEvent | ButtonEvent | MotionEvent


class CollectedEvents(TypedDict):
    """Ordered receiver events shared by collectors and scenario evidence."""

    events: list[Event]


class ScenarioEvidence(CollectedEvents, total=False):
    """Conditional observations recorded only after their scenario steps run."""

    capture: dict[str, object]
    error: str
    held_keys_during_hold: list[str]
    held_duration_ms: int
    source_removal_mode: str
    disconnect_error: str
    held_after_disconnect: list[str]
    disconnect_sequence: KeySequence
    disconnect_passed: bool
    recreated_first_use_passed: bool
    recreated_first_use_error: str
    recreated_events: list[Event]
    recreated_held_duration_ms: int | None
    held_after_recreated_first_use: list[str]
    command_count_observations: list[int]
    command_count_before_release: int
    command_count_after_release: int
    command_count_while_held_again: int
    command_count_after_source_removal: int
    pointer_observation: dict[str, object]


class CaseRow(ScenarioEvidence):
    """A selected case always records its identity, expectation and status."""

    name: str
    status: Literal["passed", "failed"]
    expected: Mapping[str, object]


@runtime_checkable
class Gamepad(Protocol):
    """The owned stock evdev device operations needed by either probe."""

    fd: int

    def write(self, event_type: int, code: int, value: int) -> None:
        """Send one event to this device."""
        ...

    def syn(self) -> None:
        """Commit queued events in their existing order."""
        ...

    def close(self) -> None:
        """Destroy this owned device and close its descriptor."""
        ...


class ProbeError(RuntimeError):
    """A required stock receiver observation or ownership check failed."""


def require(condition: object, message: str) -> None:
    """Reject an unmet diagnostic condition even under optimized Python."""
    if not condition:
        raise ProbeError(message)


def file_identity(path: Path) -> FileIdentity:
    """Identify a directory entry without following a replacement symlink."""
    info = path.lstat()
    return info.st_dev, info.st_ino, stat.S_IFMT(info.st_mode), info.st_rdev


def remove_owned(path: Path, identity: FileIdentity) -> None:
    """Unlink only a still-matching owned entry; absence is already clean."""
    try:
        require(
            file_identity(path) == identity, "cleanup identity changed: " + str(path)
        )
        path.unlink()
    except FileNotFoundError:
        return


def object_record(value: object) -> dict[str, object]:
    """Validate external JSON objects without accepting non-string keys."""
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "expected a diagnostic JSON object"
        raise ProbeError(message)
    return {str(key): item for key, item in value.items()}


def object_rows(value: object) -> list[dict[str, object]]:
    """Validate a JSON array of records at its file or socket boundary."""
    if not isinstance(value, list):
        message = "expected a diagnostic JSON record array"
        raise ProbeError(message)
    return [object_record(item) for item in value]


def sources(status: Mapping[str, object]) -> list[dict[str, object]]:
    """Read validated supervisor sources, treating an absent status as empty."""
    return object_rows(status.get("sources", []))


def keys(events: Iterable[Event]) -> KeySequence:
    """Extract key transitions without changing their receiver order."""
    return [
        [event["key"], event["action"]] for event in events if event["kind"] == "key"
    ]


def buttons(events: Iterable[Event]) -> ButtonSequence:
    """Extract pointer-button transitions in their receiver order."""
    return [
        [event["button"], event["action"]]
        for event in events
        if event["kind"] == "button"
    ]


def chord_events(names: Iterable[str], action: str) -> KeySequence:
    """Build the exact ordered key transitions expected for a stock chord."""
    return [[name, action] for name in names]


def receiver_result(  # noqa: PLR0913 - the six original lists remain borrowed references, never copied state.
    *,
    cases: list[CaseRow],
    errors: list[str],
    source_records: list[dict[str, object]],
    process_records: list[dict[str, object]],
    context_barriers: list[dict[str, object]],
    context_failures: list[dict[str, object]],
) -> dict[str, object]:
    """Assemble original evidence with borrowed lists, never copies of probe state."""
    return {
        "schema": 1,
        "status": "failed",
        "cases": cases,
        "errors": errors,
        "invocation": {
            "argv": sys.argv,
            "uid": os.getuid(),
            "gid": os.getgid(),
            "wrapper": [
                "python3",
                str(ASSET_ROOT / "startup.py"),
                "--",
                str(ASSET_ROOT / "entrypoint.sh"),
                "python3",
                str(ASSET_ROOT / "transport_probe.py"),
            ],
            "environment": {
                key: os.environ.get(key)
                for key in (
                    "DISPLAY",
                    "XAUTHORITY",
                    "XDG_SESSION_TYPE",
                    "GOW_INPUT_TRIAL_RESULTS",
                    "GOW_INPUT_TRIAL_GATE",
                )
            },
        },
        "requirements": [
            "Unchanged stock Batocera evdev, evmapy, hotkeygen and libX11",
            (
                "Owned supervisor descendant, app UID, accessible /dev/uinput "
                "and input device cgroup permission"
            ),
            (
                "Diagnostic supervisor ready status with pinned final batocera "
                "hotkeys source and connected XTEST worker"
            ),
            (
                "Fresh private trial session with no evmapy daemon or "
                "controller JSON configurations"
            ),
            (
                "Authenticated DISPLAY=:0, app Xauthority and writable "
                "GOW_INPUT_TRIAL_RESULTS directory"
            ),
            (
                "Operator-created GOW_INPUT_TRIAL_GATE file after native "
                "container isolation inspection"
            ),
        ],
        "limits": [
            (
                "Synthetic session-owned controller, not physical Moonlight "
                "controller acceptance"
            ),
            (
                "Only the owned receiver and two independently pinned SDL "
                "windows are observed, never unrelated application input"
            ),
            (
                "Core X11 does not identify the original input device; "
                "an isolated idle trial session is required"
            ),
            (
                "Pointer motion uses stock hotkeygen exit reset; stock shortcut "
                "contexts have no general pointer-motion action"
            ),
            (
                "Five-case source loss is graceful SIGTERM; the separately "
                "bound eight-phase diagnostic destroys its fresh source/final"
            ),
        ],
        "sources": source_records,
        "evmapy_processes": process_records,
        "context_barriers": context_barriers,
        "context_failures": context_failures,
    }
