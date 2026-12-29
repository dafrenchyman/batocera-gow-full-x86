"""Shared synthetic Xenia review judgments and original report operands."""

from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.audio.fixtures import audio_health

CASE = "xbox360-xenia-canary"
CAPTURES = (
    "xenia-fresh-before-input.png",
    "xenia-fresh-after-input.png",
    "xenia-cold-before-input.png",
    "xenia-cold-after-input.png",
)


def judgments() -> dict[str, object]:
    """Describe fixture-only states rather than assert an actual private title."""
    return {
        phase: {
            "rendered_content": True,
            "controller_response": True,
            "before": "Synthetic selected guest start screen",
            "after": "Synthetic selected guest profile screen",
            "response": "Start opened the profile screen",
        }
        for phase in ("fresh", "cold")
    }


def review_report() -> dict[str, object]:
    """Model already-validated coordinator rows at the public review seam."""
    captures = {CASE + "-" + name: CASE + "-" + name for name in CAPTURES}
    return {
        "schema": 1,
        "status": "passed",
        "selectors": ["xenia/canary"],
        "image": "sha256:" + "d" * 64,
        "build_id": "f" * 32,
        **ImageSelection("44", "v3", "stock-labwc").record(),
        "evidence_complete": True,
        "cleanup_complete": True,
        "service_health": {
            "wolf_id": "a" * 64,
            "wolf_started": "fixture",
            "wolf_running": True,
            "pulse_socket": True,
            "pulse_audio": audio_health(),
        },
        "cases": [
            {
                "name": CASE,
                "status": "passed",
                "visual_acceptance": "unreviewed",
                "captures": captures,
                "evidence": {"assertions_validated": True},
                "cleanup": {
                    "status": "passed",
                    "lobby_absent": True,
                    "container_absent": True,
                    "state_removed": True,
                },
            }
        ],
    }
