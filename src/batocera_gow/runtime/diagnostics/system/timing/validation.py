"""Effect-free admission of original retained timing-control operands."""

import errno
import json
from pathlib import Path

from batocera_gow.runtime.display.timing_default import KEY
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.selection import ImageSelection

from .contracts import (
    BASE_POLICY,
    OWNERSHIP_STEPS,
    PRECEDENCE_STEPS,
    READER_BOUNDARIES,
    REFUSAL_BOUNDARIES,
    REFUSAL_STEPS,
    SAME_RATE_STARTUPS,
    SCOPED_RESTARTS,
)
from .evidence import file_bytes, file_metadata


def _validate_ownership(name: str, observed: dict[str, object]) -> None:  # noqa: C901 - finite ownership transitions compare bytes, journal and protected metadata together.
    if observed.get("protected_before") != observed.get(
        "protected_after"
    ) or not observed.get("protected_before"):
        message = "Timing protected state changed or absent"
        raise ValueError(message)
    states = observed.get("states")
    if not isinstance(states, list) or len(states) != (
        2 if name == "equal-user" else 3
    ):
        message = "Timing policy transitions missing"
        raise ValueError(message)
    expected_dispositions = (
        ["installed", "unchanged", "updated"]
        if name.startswith("ownership-")
        else ["preserved-user", "preserved-user"]
        if name == "equal-user"
        else ["installed", "preserved-user", "preserved-user"]
    )
    for index, raw in enumerate(states):
        state = object_record(raw)
        supplier = object_record(state.get("supplier"))
        policy = object_record(state.get("policy"))
        data = file_bytes(policy)
        journal = object_record(json.loads(file_bytes(state.get("journal"))))
        if (
            supplier.get("disposition") != expected_dispositions[index]
            or journal.get("pending") is not False
            or file_metadata(policy) != observed.get("metadata")
        ):
            message = "Timing policy disposition/journal/metadata differs"
            raise ValueError(message)
        owned = name.startswith("ownership-") or (
            name in ("edited-user", "deleted-user") and index == 0
        )
        if journal.get("owned") is not owned:
            message = "Timing policy ownership journal differs"
            raise ValueError(message)
        newline = b"\r\n" if name == "ownership-crlf" else b"\n"
        base = BASE_POLICY.replace(b"\n", newline)
        rate = 60 if index < SAME_RATE_STARTUPS else 120
        expected = base + KEY + b"=" + str(rate).encode() + newline
        if name == "equal-user":
            expected = BASE_POLICY + KEY + b"=120\n"
        elif name == "edited-user" and index > 0:
            expected = BASE_POLICY + KEY + b"=107\n"
        elif name == "deleted-user" and index > 0:
            expected = BASE_POLICY
        if data != expected:
            message = "Timing policy bytes differ"
            raise ValueError(message)
        if (
            owned
            and journal.get("line")
            != (KEY + b"=" + str(rate).encode() + newline).decode()
        ):
            message = "Timing policy journal line differs"
            raise ValueError(message)
    if (
        name.startswith("ownership-")
        and object_record(states[0])["policy"] != object_record(states[1])["policy"]
    ):
        message = "Repeated timing policy metadata changed"
        raise ValueError(message)


def _validate_refusal(name: str, observed: dict[str, object]) -> None:
    if observed.get("before") != observed.get("after") or not observed.get("before"):
        message = "Timing refusal changed protected state"
        raise ValueError(message)
    if any(
        object_record(record).get("kind") == "unavailable"
        for side in ("before", "after")
        for record in object_record(observed.get(side)).values()
    ):
        message = "Timing refusal protected-state diagnostic acquisition failed"
        raise ValueError(message)
    if name in READER_BOUNDARIES:
        inspection = object_record(observed.get("inspection"))
        problems = inspection.get("problems")
        if (
            inspection.get("agrees") is not False
            or inspection.get("configured_refresh") is not None
            or not isinstance(problems, list)
            or not any(READER_BOUNDARIES[name] in str(problem) for problem in problems)
        ):
            message = "Timing reader missed intended boundary"
            raise ValueError(message)
    else:
        error = object_record(observed.get("original_failure"))
        boundary = REFUSAL_BOUNDARIES[name]
        if boundary == "unsafe-parent":
            valid = error.get("errno") in (errno.ELOOP, errno.ENOTDIR)
        else:
            valid = boundary in str(error.get("message"))
        if not valid:
            message = "Timing supplier missed intended boundary"
            raise ValueError(message)


def _validate_precedence(name: str, observed: dict[str, object]) -> None:  # noqa: C901 - generated, explicit-main and scoped-reuse routes require different original operands.
    selection = ImageSelection.from_record(object_record(observed.get("selection")))
    if (
        observed.get("scope") != "installed-stock-configure-only"
        or observed.get("python_minor") != list(selection.python_minor)
        or observed.get("game_executed") is not False
    ):
        message = "Actual selected-stock configure evidence absent"
        raise ValueError(message)
    row = object_record(observed.get("row"))
    inspection = object_record(row.get("inspection"))
    expected = {
        "global": "119",
        "system": "117",
        "folder": "115",
        "game": "113",
        "reused-generated": "107",
        "explicit-main-ordered-appends": "99",
        "scoped-system-reuse": "117",
        "scoped-folder-reuse": "115",
        "scoped-game-reuse": "113",
    }[name]
    if (
        inspection.get("configured_refresh") != expected
        or inspection.get("problems") != []
        or row.get("policy_before") != row.get("policy_after")
    ):
        message = "Actual stock timing precedence differs"
        raise ValueError(message)
    explicit = name == "explicit-main-ordered-appends"
    if inspection.get("generated_config_selected") is not (not explicit):
        message = "Actual stock main configuration route differs"
        raise ValueError(message)
    if explicit:
        files = inspection.get("config_files")
        if not isinstance(files, list) or [Path(str(path)).name for path in files] != [
            "timing-user-main.cfg",
            "mrboom.cfg",
            "MrBoom.libretro.cfg",
        ]:
            message = "Actual stock append order differs"
            raise ValueError(message)
    if observed.get("protected_before") != observed.get("protected_after"):
        message = "Stock configuration changed protected files"
        raise ValueError(message)
    if name.startswith("scoped-"):
        suppliers = observed.get("suppliers")
        repeated = observed.get("repeated")
        if (
            not isinstance(suppliers, list)
            or [object_record(item).get("disposition") for item in suppliers]
            != ["installed", "unchanged", "updated"]
            or not isinstance(repeated, list)
            or len(repeated) != len(SCOPED_RESTARTS)
        ):
            message = "Scoped stock reuse transitions absent"
            raise ValueError(message)
        for item in suppliers[1:]:
            if not object_record(item).get("problems"):
                message = "Scoped timing disagreement was hidden"
                raise ValueError(message)
        for item in [row, *[object_record(value) for value in repeated]]:
            if (
                file_bytes(item.get("generated")) != file_bytes(item.get("stock_copy"))
                or object_record(item.get("inspection")).get("configured_refresh")
                != expected
            ):
                message = "Full stock generated copy/reuse differs"
                raise ValueError(message)


def validate_timing_observation(name: str, observed: dict[str, object]) -> None:
    """Admit retained operands, never a disposition or arbitrary nonzero alone."""
    if observed.get("status", "passed") != "passed":
        message = "Timing observation retains a failed control"
        raise ValueError(message)
    if observed.get("name") != name:
        message = "Timing observation origin differs"
        raise ValueError(message)
    if name in OWNERSHIP_STEPS:
        _validate_ownership(name, observed)
    elif name in REFUSAL_STEPS:
        _validate_refusal(name, observed)
    elif name in PRECEDENCE_STEPS:
        _validate_precedence(name, observed)
    else:
        message = "Unknown timing observation"
        raise ValueError(message)
