"""Original mutable Pulse rows and independently settled service receipts."""

from batocera_gow.common.records import record, sequence
from tests.integration.local.native.validation.audio.fixtures import LOBBY_ID, observe


def mutable_rows(response: dict[str, object], key: str) -> list[dict[str, object]]:
    """Keep typed mutable rows attached to their actual fixture response."""
    rows = [record(value) for value in sequence(response[key])]
    response[key] = rows
    return rows


def lobby_scope() -> dict[str, object]:
    """Identify a settled case independently of the Pulse samples."""
    return {
        "ownership": {
            "case_id": "owned-case",
            "lobby_id": LOBBY_ID,
            "container_id": "e" * 64,
            "state_identity": {"home": [1, 2, 16384, 1000, 1000]},
            "create_dispatched": True,
            "startup_resolved": True,
        },
        "cleanup": {
            "status": "passed",
            "errors": [],
            "state_relative": "test-runs/owned-case",
            "known_lobby_id": LOBBY_ID,
            "known_container_id": "e" * 64,
            "startup_resolved": True,
            "container_absent": True,
            "lobby_absent": True,
            "state_removed": True,
        },
    }


def service_sample(response: dict[str, object]) -> dict[str, object]:
    """Build a raw service receipt with complete original query evidence."""
    return {
        "wolf_id": "d" * 64,
        "wolf_started": "fixture-start",
        "wolf_running": True,
        "pulse_socket": True,
        "pulse_audio": observe(response),
    }
