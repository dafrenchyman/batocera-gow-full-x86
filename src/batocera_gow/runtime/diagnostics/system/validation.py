"""Read-only admission of retained original system observations and operations."""

import base64
import json
import stat
from collections.abc import Mapping, Sequence
from pathlib import Path

from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.integration_cases import CaseDefinition
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .cases import expected_steps
from .contracts import APP_UMASK, MAX_OPERATIONS, MAX_STREAM_BYTES
from .timing.validation import validate_timing_observation
from .windows_sdl.contracts import LEAVES as WINDOWS_SDL_LEAVES
from .windows_sdl.validation import (
    validate_observation as validate_windows_sdl_observation,
)
from .winebus.contracts import LEAVES as WINEBUS_LEAVES
from .winebus.validation import validate_observation as validate_winebus_observation


def validate_state_observation(
    identifier: str, name: str, observed: dict[str, object]
) -> None:
    """Require the recorded comparison/refusal, not only a named passing row."""
    if identifier in WINEBUS_LEAVES:
        validate_winebus_observation(name, observed)
        return
    if identifier.startswith("system/timing/"):
        validate_timing_observation(name, observed)
        return
    if identifier == "system/userdata-lifecycle" and name == "fresh-stock-population":
        phases = observed.get("phases")
        marker = object_record(observed.get("marker"))
        if (
            not isinstance(phases, list)
            or not phases
            or any(
                object_record(phase).get("marker_exists") is not False
                for phase in phases
            )
            or marker.get("kind") != "file"
            or not marker.get("bytes_base64")
            or not isinstance(observed.get("seed"), dict)
        ):
            message = "Fresh stock population/final-marker observations absent"
            raise ValueError(message)
        return
    if identifier in (
        "system/userdata-lifecycle",
        "system/userdata-refusals",
        "system/configuration-refusals",
    ):
        before = observed.get("before")
        if (
            not isinstance(before, dict)
            or not before
            or before != observed.get("after")
            or observed.get("equal") is not True
        ):
            message = "Required protected-state comparison absent or changed"
            raise ValueError(message)
    if identifier == "system/userdata-refusals":
        expected = observed.get("expected")
        refusal = object_record(observed.get("refusal"))
        if (
            not isinstance(expected, str)
            or not expected
            or refusal.get("class") != "RuntimeError"
            or expected not in str(refusal.get("message"))
        ):
            message = "Named production state refusal absent"
            raise ValueError(message)
    if identifier == "system/configuration-refusals" and (
        observed.get("returncode") != 1 or not observed.get("diagnostic")
    ):
        message = "Named installed configuration refusal absent"
        raise ValueError(message)


def _validate_metadata_operation(operation: dict[str, object]) -> None:
    """Require embedded raw helper facts even when parsing or behavior failed."""
    if operation.get("duckstation_metadata_entered") is not True:
        if operation.get("name") == "stock-api" and operation.get("status") == "passed":
            message = "Mandatory original DuckStation metadata record absent"
            raise ValueError(message)
        return
    metadata = object_record(operation.get("duckstation_metadata"))
    if (
        metadata.get("schema") != 1
        or metadata.get("role") != "duckstation"
        or metadata.get("requested_argv") != ["/usr/bin/duckstation-qt", "-version"]
        or operation.get("duckstation_metadata_failure") is not None
    ):
        message = "Mandatory original DuckStation metadata record absent"
        raise ValueError(message)
    for channel in ("stdout", "stderr"):
        payload = metadata.get(channel + "_base64")
        state = object_record(metadata.get(channel + "_state"))
        if (
            not isinstance(payload, str)
            or len(base64.b64decode(payload, validate=True)) > MAX_STREAM_BYTES
            or state.get("truncated") is not False
            or state.get("overflow") is not False
            or state.get("read_failed") is not False
            or state.get("eof") is not True
            or metadata.get(channel + "_eof") is not True
        ):
            message = "Mandatory original DuckStation metadata output incomplete"
            raise ValueError(message)
    identities = [metadata.get(key) for key in ("pid", "parent", "start")]
    if metadata.get("pid") is not None and (
        metadata.get("process_coverage") != "observed"
        or any(
            type(value) is not int or not isinstance(value, int) or value <= 0
            for value in identities
        )
        or metadata.get("exit_observed") is not True
        or type(metadata.get("returncode")) is not int
    ):
        message = "Owned DuckStation metadata child identity or exit absent"
        raise ValueError(message)


def _validate_winebus_substeps(
    identifier: str, substeps: Sequence[object], selection: ImageSelection
) -> None:
    wine = StockContract(selection).wine
    identity: object = None
    for raw in substeps:
        row = object_record(raw)
        name = str(row["name"])
        observed = object_record(row["observed"])
        if name == "independent-cold-boundary":
            flush = object_record(observed.get("flush"))
            if flush.get("argv") != [str(Path(wine).with_name("wineserver")), "-w"]:
                message = "Wine cold boundary used a different selected server"
                raise ValueError(message)
            continue
        if observed.get("wine") != wine:
            message = "Wine observation used a different selected interpreter"
            raise ValueError(message)
        if identifier == "system/winebus-lifecycle":
            current = observed.get("prefix_identity")
            if (
                not isinstance(current, list)
                or not current
                or any(type(value) is not int for value in current)
            ):
                message = "Compound Wine lifecycle lacks prefix identity"
                raise ValueError(message)
            if identity is None:
                identity = current
            elif current != identity:
                message = "Compound Wine lifecycle changed prefix identity"
                raise ValueError(message)


def validate_system_probe(  # noqa: C901, PLR0912, PLR0915 - retained predicates must agree before admission.
    definition: CaseDefinition,
    row: Mapping[str, object],
    probe: dict[str, object],
    *,
    directory: Path,
) -> None:
    """Admit retained private output, named boundaries and actual setup, read-only."""
    selection = ImageSelection.from_record(object_record(row.get("selection")))
    if (
        probe.get("schema") != 1
        or probe.get("case_id") != definition.id
        or probe.get("selection") != selection.record()
    ):
        message = "Retained system probe origin differs"
        raise ValueError(message)
    operations_path = directory / "system-operations.json"
    info = operations_path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_mode & 0o077
        or info.st_size > 16 * 1024 * 1024
    ):
        message = "Unsafe or oversized retained system operations"
        raise ValueError(message)
    operations = object_record(json.loads(operations_path.read_bytes())).get(
        "operations"
    )
    if (
        not isinstance(operations, list)
        or not operations
        or len(operations) > MAX_OPERATIONS
    ):
        message = "Retained system operations missing"
        raise ValueError(message)
    for raw in operations:
        operation = object_record(raw)
        _validate_metadata_operation(operation)
        original = operation.get("original_failure")
        if isinstance(original, dict):
            operands = original.get("operands")
            if (
                isinstance(operands, dict)
                and operands.get("diagnostic_truncated") is True
            ):
                message = "System refusal diagnostic clipped"
                raise ValueError(message)
        for channel in ("stdout", "stderr"):
            stream = object_record(operation.get(channel))
            payload = stream.get("bytes_base64")
            if (
                not isinstance(payload, str)
                or len(base64.b64decode(payload, validate=True)) > MAX_STREAM_BYTES
            ):
                message = "Original bounded system output absent"
                raise ValueError(message)
            if operation.get("status") == "passed" and (
                stream.get("eof") is not True or stream.get("read_failed") is not False
            ):
                message = "System operation stream incomplete"
                raise ValueError(message)
    if row.get("behavior") != "passed":
        return
    setup = object_record(probe.get("setup"))
    substeps = probe.get("substeps")
    if (
        probe.get("status") != "passed"
        or not isinstance(substeps, list)
        or probe.get("unreached") != []
    ):
        message = "System probe did not complete"
        raise ValueError(message)
    expected = expected_steps(definition.id, selection)
    if [object_record(item).get("name") for item in substeps] != list(expected) or any(
        object_record(item).get("status") != "passed"
        or not isinstance(object_record(item).get("observed"), dict)
        for item in substeps
    ):
        message = "Required named system substeps absent"
        raise ValueError(message)
    if (
        setup.get("adapter") != "device-free-system"
        or setup.get("normal_session") is not False
        or setup.get("children_reaped") is not True
        or not isinstance(setup.get("app_context"), dict)
    ):
        message = "Actual system adapter/privilege/adoption evidence absent"
        raise ValueError(message)
    context = object_record(setup.get("app_context"))
    if (
        type(setup.get("app_uid")) is not int
        or type(setup.get("app_gid")) is not int
        or context.get("uid") != setup["app_uid"]
        or context.get("gid") != setup["app_gid"]
        or context.get("groups") != [setup["app_gid"]]
        or context.get("umask") != APP_UMASK
        or context.get("no_new_privs") != "1"
        or context.get("cap_eff") != "0000000000000000"
    ):
        message = "Retained actual application context differs"
        raise ValueError(message)
    for raw in substeps:
        substep = object_record(raw)
        if definition.id in WINDOWS_SDL_LEAVES:
            validate_windows_sdl_observation(
                identifier=definition.id,
                name=str(substep["name"]),
                observed=object_record(substep["observed"]),
                selection=selection,
            )
        validate_state_observation(
            definition.id, str(substep["name"]), object_record(substep["observed"])
        )
    if definition.id in WINEBUS_LEAVES:
        _validate_winebus_substeps(definition.id, substeps, selection)
    if any(object_record(item).get("status") != "passed" for item in operations):
        message = "System operation failed despite passing report"
        raise ValueError(message)
