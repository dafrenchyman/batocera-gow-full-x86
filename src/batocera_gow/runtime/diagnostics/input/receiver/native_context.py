"""Root-observed native stock context admission and restoration."""

import base64
import json
import os
from collections.abc import Mapping
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.shortcut.controls import POINTER_CASE

from .control import integer
from .evidence import ProbeError, object_record, require
from .native_pointer import pointer_context

if TYPE_CHECKING:
    from .native_context_contract import NativeContextOwner


def context_file(state: dict[str, object]) -> dict[str, object] | None:
    """Validate root-observed full context identity and exact encoded bytes."""
    value = state.get("context_file")
    if value is None:
        return None
    observation = object_record(value)
    raw = observation.get("bytes_base64")
    require(isinstance(raw, str), "Root context bytes observation missing")
    content = base64.b64decode(str(raw), validate=True)
    require(
        len(content) == observation.get("size")
        and json.loads(content) == observation.get("value")
        and observation.get("uid") in (0, os.getuid())
        and observation.get("nlink") == 1
        and 0 <= integer(observation.get("mode")) <= FILE_MODE_MASK
        and not integer(observation.get("mode")) & 0o022,
        "Root context identity/bytes observation is unsafe",
    )
    identity = observation.get("identity")
    require(
        isinstance(identity, list)
        and len(identity) == INODE_IDENTITY_PARTS
        and all(type(part) is int for part in identity),
        "Root context inode identity missing",
    )
    return observation


def persisted_value(observation: dict[str, object]) -> dict[str, object]:
    """Read stock44's saved context envelope without altering its pinned bytes."""
    value = object_record(observation["value"])
    return object_record(value.get("context"))


def save_initial_context(self: "NativeContextOwner", state: dict[str, object]) -> None:
    """Pin the complete live baseline, including stock common-key resolution."""
    context = object_record(state.get("context"))
    require(
        isinstance(context.get("name"), str) and isinstance(context.get("keys"), dict),
        "Initial stock live context is missing or invalid",
    )
    observation = self.context_file(state)
    include_common = (
        object_record(observation["value"]).get("include_common", True)
        if observation is not None
        else True
    )
    if not isinstance(include_common, bool):
        message = "Saved stock common-context selection is invalid"
        raise ProbeError(message)
    self.original_context = (
        self.persisted_value(observation) if observation is not None else None
    )
    self.original_include_common = include_common
    self.context_observation = observation
    self.initial_context = context
    self.context_saved = True


def require_context_ownership(self: "NativeContextOwner") -> None:
    """Reject in-place edits and foreign replacements before any SetContext."""
    require(
        self.context_file(self.stock_state()) == self.context_observation,
        "hotkeygen context changed outside the owned probe",
    )


def remember_context(
    self: "NativeContextOwner", name: str, mappings: Mapping[str, str | list[str]]
) -> None:
    """Pin root-observed persisted bytes only after actual stock shortcuts agree."""
    state = self.stock_state()
    observation = self.context_file(state)
    require(observation is not None, "Stock context file observation missing")
    if observation is None:
        return
    context = self.persisted_value(observation)
    require(
        context.get("name") == name
        and self.context_actions(object_record(context.get("keys")))
        == self.context_actions(mappings),
        "Stock command did not leave the requested owned native context",
    )
    self.context_observation = observation
    if self.selected_case == POINTER_CASE and name == "trial-chord-one":
        self.pointer_context = pointer_context(state, name)


def restore_context(self: "NativeContextOwner") -> None:
    """Restore through the app stock API and independently observe actual reset."""
    if not self.context_saved or not self.context_changed:
        return
    self.require_context_ownership()
    require(
        self.initial_context is not None,
        "Initial stock live context was not observed",
    )
    if self.original_context is None:
        self.command(["/usr/bin/hotkeygen", "--default-context"])
    else:
        self.command(
            [
                "/usr/bin/hotkeygen",
                *([] if self.original_include_common else ["--disable-common"]),
                "--new-context",
                str(self.original_context["name"]),
                json.dumps(self.original_context["keys"], sort_keys=True),
            ]
        )
    state = self.stock_state()
    live = object_record(state["context"])
    require(
        live == self.initial_context,
        "Actual stock context was not restored",
    )
    self.context_observation = self.context_file(state)
    self.context_changed = False
    self.result["context_restored"] = {
        "status": "passed",
        "context": live,
        "context_file": self.context_observation,
    }


FILE_MODE_MASK = 0o7777


INODE_IDENTITY_PARTS = 2
