"""Retained timing operands and original failed-control publication."""

import base64
import os
from collections.abc import Callable
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.observations import (
    StateComparisonError,
    file_record,
)
from batocera_gow.runtime.display.session_timing import TimingInspection
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.resources import publish_json


class TimingObservationError(StateComparisonError):
    """Carry acquired failure operands until the child publishes before cleanup."""

    def __init__(self, observed: dict[str, object], error: BaseException) -> None:
        """Keep bounded changed operands and the independently expected refusal."""
        super().__init__(
            object_record(observed.get("before")), object_record(observed.get("after"))
        )
        self.args = (str(error),)
        self.operands["expected_refusal"] = observed.get("original_failure")
        self.operands["control_failure"] = observed.get("control_failure")
        self.operands["diagnostic_failures"] = {
            side: {
                path: object_record(record)["diagnostic_failure"]
                for path, record in object_record(observed.get(side)).items()
                if "diagnostic_failure" in object_record(record)
            }
            for side in ("before", "after")
        }
        self.observed: dict[str, object] = observed


def publish_control(response: Path, action: Callable[[], dict[str, object]]) -> None:
    """Publish acquired control operands before propagating the original failure."""
    try:
        observed = action()
    except TimingObservationError as error:
        try:
            publish_json(response, error.observed)
        except (OSError, ValueError, TypeError) as publication_error:
            error.add_note(
                "Timing failure publication also failed: " + str(publication_error)
            )
        raise
    publish_json(response, observed)


def require_timing(condition: object, message: str) -> None:
    """Refuse a failed timing prerequisite with its original RuntimeError text."""
    if not condition:
        raise RuntimeError(message)


def file_bytes(record: object) -> bytes:
    """Decode the retained regular-file operand, refusing absent policy evidence."""
    value = object_record(record)
    payload = value.get("bytes_base64")
    if value.get("kind") != "file" or not isinstance(payload, str):
        message = "Timing policy/file evidence absent"
        raise ValueError(message)
    return base64.b64decode(payload, validate=True)


def timing_file_record(path: Path) -> dict[str, object]:
    """Acquire selected bytes, stable metadata and actual extended attributes."""
    observed = file_record(path)
    if observed["kind"] == "file":
        observed["xattrs"] = {
            name: base64.b64encode(os.getxattr(path, name)).decode("ascii")
            for name in os.listxattr(path)
        }
    return observed


def file_metadata(record: dict[str, object]) -> dict[str, object]:
    """Select the protected policy mode, ownership and extended attributes."""
    return {key: record[key] for key in ("mode", "uid", "gid", "xattrs")}


def inspection_record(value: TimingInspection) -> dict[str, object]:
    """Retain the selected configuration route, numeric rate and reader problems."""
    return {
        "generated_config_selected": value.generated_config_selected,
        "config_files": [str(path) for path in value.config_files],
        "configured_refresh": (
            str(value.configured_refresh)
            if value.configured_refresh is not None
            else None
        ),
        "refresh_source": str(value.refresh_source) if value.refresh_source else None,
        "problems": list(value.problems),
        "agrees": value.agrees,
    }
