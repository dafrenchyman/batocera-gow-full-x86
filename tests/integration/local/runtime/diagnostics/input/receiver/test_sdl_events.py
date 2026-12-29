"""Retain exact SDL event identity and independent keyboard-held state."""

import pytest

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    sdl_consumer as consumer,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.admission import DiagnosticError
from tests.integration.local.runtime.diagnostics.input.receiver.sdl_fixtures import (
    SDLLibrary,
    sdl_key,
)


def test_sdl_observation_retains_repeat_focus_and_independent_held_state() -> None:
    """A complete event pair cannot manufacture a neutral SDL keyboard state."""
    library = SDLLibrary()
    observed = consumer.Consumer(backend="wayland", library=library)
    observed.window = 1
    observed.mode = ProducerMode(width=320, height=240, refresh=60)
    observed.state["window_id"] = 37
    library.events.extend([sdl_key(0x300), sdl_key(0x301, repeat=1)])
    library.bits[44] = 1
    state = observed.observe()
    events = evidence.object_rows(state["events"])
    assert [(row["action"], row["repeat"]) for row in events] == [
        ("press", False),
        ("release", True),
    ]
    assert state["space_held"] is True
    assert state["focused"] is True
    library.focused = False
    library.bits[44] = 0
    state = observed.observe()
    assert state["focused"] is False
    assert state["space_held"] is False
    assert len(evidence.object_rows(state["events"])) == 2


@pytest.mark.parametrize("fault", ["window", "key"])
def test_sdl_observation_refuses_foreign_window_and_other_key_identity(
    fault: str,
) -> None:
    """Unselected input cannot be silently reduced into plausible SPACE proof."""
    library = SDLLibrary()
    observed = consumer.Consumer(backend="wayland", library=library)
    observed.window = 1
    observed.mode = ProducerMode(width=320, height=240, refresh=60)
    observed.state["window_id"] = 37
    event = sdl_key(0x300, window=99 if fault == "window" else 37)
    if fault == "key":
        event.key.keysym.scancode = 66
    library.events.append(event)
    with pytest.raises(DiagnosticError):
        observed.observe()
    assert observed.events == []
