"""Bounded gamepad assets observations for owned emulator diagnostics."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    MAX_EVENT_CODE,
    PROFILE,
    SDL_CONTROL_COUNTS,
    SDL_MAPPING_PREFIX_FIELDS,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.api import GamepadDefinition
from batocera_gow.runtime.diagnostics.emulators.records import (
    integer,
    integer_list,
    record,
    text,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require


def gamepad_definition(path: Path) -> GamepadDefinition:
    """Read the staged suite asset, never a file adjacent to installed source."""
    value = record(json.loads(path.read_text(encoding="utf-8")))
    definition: GamepadDefinition = {
        "name": text(value["name"]),
        "buttons": integer_list(value["buttons"]),
        "axes": integer_list(value["axes"]),
        "hat": integer_list(value["hat"]),
        "expected_sdl_counts": integer_list(value["expected_sdl_counts"]),
        "bus": integer(value["bus"]),
        "vendor": integer(value["vendor"]),
        "product": integer(value["product"]),
        "version": integer(value["version"]),
        "guide_code": integer(value["guide_code"]),
        "start_code": integer(value["start_code"]),
    }
    require(
        definition["name"]
        and len(definition["expected_sdl_counts"]) == SDL_CONTROL_COUNTS
        and definition["guide_code"] in definition["buttons"]
        and definition["start_code"] in definition["buttons"]
        and all(
            0 <= code <= MAX_EVENT_CODE
            for codes in (definition["buttons"], definition["axes"], definition["hat"])
            for code in codes
        ),
        "Suite gamepad definition invalid",
    )
    return definition


def suite_profile() -> ET.Element | None:
    """Read only the suite-generated controller XML in the disposable home."""
    root = ET.parse(PROFILE)  # noqa: S314  # Fixed suite-owned generated XML, not media.
    return root.getroot().find("inputConfig")


def profile_button(profile: ET.Element | None, name: str) -> str:
    """Read a required stock-generated button binding with explicit failure."""
    if profile is None:
        message = "Stock controller profile missing"
        raise ProbeError(message)
    item = profile.find(f"input[@name='{name}']")
    if item is None:
        message = "Stock controller button missing"
        raise ProbeError(message)
    return text(item.get("id"))


def sdl_mapping_bindings(mapping: str) -> dict[str, str]:
    """Extract unambiguous mapping fields without treating a GUID as SDL proof."""
    fields = mapping.split(",")
    require(len(fields) > SDL_MAPPING_PREFIX_FIELDS, "Stock SDL mapping malformed")
    bindings = {}
    for field in fields[2:]:
        key, separator, value = field.partition(":")
        if separator:
            require(key not in bindings, "Duplicate stock SDL mapping field")
            bindings[key] = value
    return bindings
