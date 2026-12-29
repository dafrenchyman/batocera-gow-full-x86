"""Derive exact private qualification identities from validated native evidence."""

import json
from collections.abc import Mapping
from dataclasses import dataclass

from batocera_gow.host.native.validation.mrboom_evidence import mrboom_display_protocol
from batocera_gow.host.qualification.signatures import CaseIdentity
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.selection import ImageSelection


@dataclass(frozen=True)
class QualifiedInput:
    """A privately retained, validated exact-input qualification and replay record."""

    identity: CaseIdentity
    selection: dict[str, object]
    probe: dict[str, object]
    proof_path: str


def canonical_identity(value: object) -> str:
    """Serialize an exact backend or prerequisite identity deterministically."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def case_identity(
    name: str,
    probe: Mapping[str, object],
    image: str,
    *,
    selection: ImageSelection,
    build_id: str,
) -> CaseIdentity:
    """Derive private qualification identity from already-validated native evidence.

    Args:
        name: Exact implemented backend/renderer case.
        probe: Validated final emulator report, never a public case template.
        image: Inspected immutable image ID.
        build_id: Exact unique build identity from packaged build evidence.
        selection: Verified packaged release, CPU variant and display backend.

    Returns:
        Identity compatible with the retained selected-run qualification format.
    """
    case = emulator_case(name)
    profile = probe.get("profile")
    media = probe.get("media")
    prerequisites = probe.get("prerequisites")
    if not isinstance(profile, dict) or not isinstance(media, dict):
        msg = "Validated profile/media identity required"
        raise TypeError(msg)
    if case.backend == "duckstation":
        if not isinstance(prerequisites, dict) or not isinstance(
            prerequisites.get("bios"), dict
        ):
            msg = "Validated BIOS identity required"
            raise TypeError(msg)
        firmware = canonical_identity(prerequisites["bios"])
        variant = "duckstation-qt/" + case.renderer
    else:
        firmware = (
            canonical_identity(prerequisites)
            if case.backend in ("xemu", "xenia-canary")
            else "stock-"
            + case.system
            + (
                "-shipped-datainit-no-external-firmware"
                if case.system == "mrboom"
                else "-cartridge-route-no-external-firmware-declared"
            )
        )
        variant = canonical_identity(probe.get("backend_identity"))
        if case.system == "mrboom":
            variant = canonical_identity(
                {
                    "backend": probe.get("backend_identity"),
                    "display_protocol": mrboom_display_protocol(probe, selection),
                }
            )
    return CaseIdentity(
        name,
        case.system,
        case.backend,
        case.core,
        variant,
        str(media.get("catalog_id")),
        image,
        str(media.get("identity")),
        canonical_identity(profile),
        str(probe.get("assertions")),
        firmware,
        image_profile=selection.profile,
        build_id=build_id,
    )
