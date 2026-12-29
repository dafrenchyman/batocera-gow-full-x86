"""Stock context command, readiness and exact restoration operations."""

import json
import stat
import subprocess
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from .evidence import (
    COMMAND_OUTPUT_TAIL_LIMIT,
    TIMEOUT,
    CollectedEvents,
    KeySequence,
    ProbeError,
    file_identity,
    keys,
    object_record,
    require,
)

if TYPE_CHECKING:
    from .context_contract import ContextOwner


CONTEXT = Path("/var/run/hotkeygen.context")


def command(args: Sequence[str]) -> None:
    """Run a bounded stock command, retaining private output only on failure."""
    require(
        bool(args) and args[0] == "/usr/bin/hotkeygen",
        "only the stock hotkeygen executable is permitted",
    )
    # The executable is fixed above; context data remains separate argv.
    completed = subprocess.run(  # noqa: S603
        args, capture_output=True, text=True, timeout=5, check=False
    )
    if completed.returncode != 0:
        message = (
            "stock command failed: "
            + args[0]
            + " returned "
            + str(completed.returncode)
        )
        for name, output in (
            ("stdout", completed.stdout),
            ("stderr", completed.stderr),
        ):
            message += (
                f"; {name}: unit=Unicode code points, observed={len(output)}, "
                f"truncated={len(output) > COMMAND_OUTPUT_TAIL_LIMIT}, "
                f"tail={output[-COMMAND_OUTPUT_TAIL_LIMIT:]!r}"
            )
        raise ProbeError(message)


def remember_command_failure(
    self: "ContextOwner",
    name: str,
    mappings: Mapping[str, str | list[str]],
    command_error: BaseException,
) -> None:
    """Retain a failed command before observing any partial owned-state change."""
    failure: dict[str, object] = {
        "name": name,
        "command_error": str(command_error),
        "observation_status": "not-completed",
    }
    self.context_failures.append(failure)
    try:
        self.remember_context(name, mappings)
    except (InterruptedError, KeyboardInterrupt, SystemExit) as interruption:
        failure["observation_status"] = "cancelled"
        failure["observation_error"] = str(interruption)
        raise
    except (
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        subprocess.SubprocessError,
    ) as context_error:
        failure["observation_status"] = "failed"
        failure["observation_error"] = str(context_error)
        raise command_error from context_error
    else:
        failure["observation_status"] = "passed"


def context(
    self: "ContextOwner", name: str, mappings: Mapping[str, str | list[str]]
) -> None:
    """Change only the trial's context and observe stock reload via a canary."""
    self.require_context_ownership()
    self.canary += 1
    marker = "F9" if self.canary % 2 else "F10"
    updated = dict(mappings, save_state="KEY_" + marker)
    self.context_changed = True
    try:
        self.command(
            [
                "/usr/bin/hotkeygen",
                "--disable-common",
                "--new-context",
                name,
                json.dumps(updated, sort_keys=True),
            ]
        )
    except BaseException as command_error:
        self.remember_command_failure(name, updated, command_error)
        raise
    else:
        # A successful command still has to leave the requested owned state.
        self.remember_context(name, updated)
    deadline = time.monotonic() + TIMEOUT
    attempts: list[KeySequence] = []
    while time.monotonic() < deadline:
        self.active_receiver().collect(0.05)
        self.combo(self.code("BTN_NORTH"), pressed=True)
        # Wait for actual keydown before releasing, not a launch-time sleep.
        trial: CollectedEvents = {"events": []}
        try:
            self.active_receiver().until(
                trial,
                lambda events: any(
                    event["kind"] == "key" and event["action"] == "press"
                    for event in events
                ),
                "context canary",
                1.2,
            )
        except ProbeError:
            pass
        finally:
            self.combo(self.code("BTN_NORTH"), pressed=False)
        trial["events"].extend(self.active_receiver().collect(0.15))
        sequence = keys(trial["events"])
        attempts.append(sequence)
        if sequence == [[marker, "press"], [marker, "release"]]:
            self.context_barriers.append(
                {"name": name, "marker": marker, "attempt_sequences": attempts}
            )
            require(
                not self.active_receiver().held(),
                "key held after context readiness canary",
            )
            return
    message = (
        "timeout waiting for observed stock context reload "
        "and shortcut forwarding: " + name
    )
    raise ProbeError(message)


def context_actions(
    self: "ContextOwner", mappings: Mapping[str, object]
) -> dict[str, str | int | list[int]]:
    """Resolve aliases through the same stock evdev codes as hotkeygen.

    Stock treats lists as ordered event codes and KEY_ scalar strings as
    single codes. Every other scalar string is an unchanged shell command.
    """
    actions: dict[str, str | int | list[int]] = {}
    for action, value in mappings.items():
        if isinstance(value, str):
            actions[action] = self.code(value) if value.startswith("KEY_") else value
        elif isinstance(value, list):
            codes = []
            for name in value:
                if not isinstance(name, str):
                    message = "stock context event name is not a string"
                    raise ProbeError(message)
                codes.append(self.code(name))
            actions[action] = codes
        else:
            message = "stock context action is not a string or event list"
            raise ProbeError(message)
    return actions


def remember_context(
    self: "ContextOwner", name: str, mappings: Mapping[str, str | list[str]]
) -> None:
    """Pin the requested stock shortcuts, retaining exact written bytes/inode."""
    identity = file_identity(CONTEXT)
    require(stat.S_ISREG(CONTEXT.lstat().st_mode), "unsafe hotkeygen context")
    content = CONTEXT.read_bytes()
    context = object_record(json.loads(content))
    require(
        context.get("name") == name
        and self.context_actions(object_record(context.get("keys")))
        == self.context_actions(mappings),
        "stock command did not leave the requested owned context",
    )
    require(file_identity(CONTEXT) == identity, "context changed while pinning")
    self.context_identity = identity
    self.context_bytes = content


def require_context_ownership(self: "ContextOwner") -> None:
    """Refuse foreign replacement or in-place edits of the saved context."""
    try:
        current = file_identity(CONTEXT)
        content = CONTEXT.read_bytes()
    except FileNotFoundError:
        current = None
        content = None
    require(
        current == self.context_identity and content == self.context_bytes,
        "hotkeygen context changed outside the owned probe",
    )


def restore_context(self: "ContextOwner") -> None:
    """Restore saved stock shortcuts only while the context is still owned."""
    if not self.context_saved or not self.context_changed:
        return
    self.require_context_ownership()
    if self.original_context is None:
        self.command(["/usr/bin/hotkeygen", "--default-context"])
    else:
        name = self.original_context.get("name")
        if not isinstance(name, str):
            message = "saved stock context name is not a string"
            raise ProbeError(message)
        self.command(
            [
                "/usr/bin/hotkeygen",
                "--disable-common",
                "--new-context",
                name,
                json.dumps(self.original_context["keys"], sort_keys=True),
            ]
        )
    self.context_changed = False
