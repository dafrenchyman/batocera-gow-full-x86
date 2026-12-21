"""Explicit operator/agent content attestations shared by retained reviewers."""

from collections.abc import Mapping

from batocera_gow.host.native_remote import NativeError, record
from batocera_gow.runtime.integration_cases import CaseDefinition
from batocera_gow.runtime.selection import ImageSelection


def _description(value: object, maximum: int = 1024) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def validate_xenia_judgments(judgments: Mapping[str, object]) -> None:
    """Require original fresh/cold render and controller-response decisions."""
    if set(judgments) != {"fresh", "cold"}:
        message = "Xenia review requires fresh/cold judgments"
        raise NativeError(message)
    for value in judgments.values():
        decision = record(value)
        if (
            set(decision)
            != {
                "rendered_content",
                "controller_response",
                "before",
                "after",
                "response",
            }
            or decision.get("rendered_content") is not True
            or decision.get("controller_response") is not True
            or any(
                not _description(decision.get(key))
                for key in ("before", "after", "response")
            )
        ):
            message = (
                "Xenia review requires actual guest rendering "
                "and defined input response"
            )
            raise NativeError(message)


def validate_xemu_judgments(judgments: Mapping[str, object]) -> None:
    """Require the selected guest, explicitly excluding BIOS-only output."""
    if (
        set(judgments) != {"selected_guest", "bios_only", "description"}
        or judgments.get("selected_guest") is not True
        or judgments.get("bios_only") is not False
        or not _description(judgments.get("description"))
    ):
        message = "Xemu review requires actual selected guest, not BIOS-only output"
        raise NativeError(message)


def validate_case_judgments(
    *,
    definition: CaseDefinition,
    selection: ImageSelection,
    judgments: Mapping[str, object],
    captures: set[str],
) -> None:
    """Require the existing case's content decisions, never infer them from prose."""
    if not definition.review(selection) or not captures:
        message = "Selected case has no required content review"
        raise NativeError(message)
    if definition.legacy_name == "xbox360-xenia-canary":
        validate_xenia_judgments(judgments)
        return
    if definition.legacy_name == "xbox-xemu":
        validate_xemu_judgments(judgments)
        return
    if set(judgments) != captures:
        message = "Every required capture needs an explicit content judgment"
        raise NativeError(message)
    mrboom = {
        "mrboom-title.png": "MrBoom title",
        "mrboom-menu-open-1.png": "RetroArch Quick Menu",
        "mrboom-menu-open-2.png": "RetroArch Quick Menu",
        "mrboom-menu-closed.png": "MrBoom title returned",
    }
    for name, value in judgments.items():
        decision = record(value)
        expected = (
            mrboom.get(name)
            if definition.legacy_name == "mrboom-mrboom"
            else "frontend menu"
        )
        if (
            set(decision) != {"accepted", "content", "description"}
            or decision.get("accepted") is not True
            or expected is None
            or decision.get("content") != expected
            or not _description(decision.get("description"), 4096)
        ):
            message = (
                "Review requires explicit expected-content attestation "
                "and observed description"
            )
            raise NativeError(message)
