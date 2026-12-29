"""Typed private Pulse observations and admitted record shapes."""

from dataclasses import dataclass


class AudioObservationError(ValueError):
    """Configured logical audio or its independently queried proof is invalid."""


class PulseRoutePresentError(AudioObservationError):
    """A valid cleanup sample still contains the exact owned lobby route."""


@dataclass(frozen=True, slots=True)
class PulseSample:
    """An original service observation with its recorded phase and origin."""

    phase: str
    origin: str
    health: dict[str, object]


def audio_object(value: object) -> dict[str, object]:
    """Admit a string-keyed original audio observation without changing its values."""
    if not isinstance(value, dict) or any(not isinstance(k, str) for k in value):
        message = "Audio observation is not an object"
        raise AudioObservationError(message)
    return {str(key): item for key, item in value.items()}


def audio_rows(value: object) -> list[dict[str, object]]:
    """Admit original Pulse object rows in their recorded order."""
    if not isinstance(value, list):
        message = "Audio observation is not an array"
        raise AudioObservationError(message)
    return [audio_object(row) for row in value]


def audio_name(value: object) -> str:
    """Require an available whitespace-free Pulse logical name."""
    if not isinstance(value, str) or not value or any(c.isspace() for c in value):
        message = "Audio logical name is unavailable"
        raise AudioObservationError(message)
    return value
