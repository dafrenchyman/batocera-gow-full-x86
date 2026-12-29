"""Opt-in native and Xwayland parent input regressions."""

import pytest

from .receiver import Receiver, events


@pytest.mark.runtime
def test_parent_keyboard_press_release_and_modifiers_once(
    parent_receiver: Receiver,
) -> None:
    """An ordinary modified letter reaches the actual focused app exactly once."""
    receiver = parent_receiver
    for command in ("key 42 1", "key 30 1", "key 30 0", "key 42 0"):
        receiver.send(command)
    state = receiver.observed(lambda value: len(events(value, 0x301)) >= 2)
    if receiver.backend == "wayland":
        assert [(item["code"], item["mod"]) for item in events(state, 0x300)] == [
            (42, 0),
            (30, 1),
        ]
        assert [item["code"] for item in events(state, 0x301)] == [30, 42]
    else:
        assert [(item["scancode"], item["mod"]) for item in events(state, 0x300)] == [
            (225, 1),
            (4, 1),
        ]
        assert [item["scancode"] for item in events(state, 0x301)] == [4, 225]
    assert state["held"] == []
    assert state["focused"] is True
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_pointer_button_and_scroll_once(parent_receiver: Receiver) -> None:
    """Actual pointer button and one v120 wheel detent reach native/X11 apps."""
    receiver = parent_receiver
    receiver.position()
    receiver.send("button 272 1")
    receiver.observed(lambda value: value.get("buttons") == 1)
    receiver.send("button 272 0")
    receiver.send("axis 0 120")
    state = receiver.observed(
        lambda value: bool(events(value, 0x403)) and value.get("buttons") == 0
    )
    expected_button = 272 if receiver.backend == "wayland" else 1
    assert [item["button"] for item in events(state, 0x401)] == [expected_button]
    assert [item["button"] for item in events(state, 0x402)] == [expected_button]
    assert len(events(state, 0x403)) == 1
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_absolute_and_relative_pointer_coordinates_once(
    parent_receiver: Receiver,
) -> None:
    """One native relative command must move the cursor once, not twice."""
    receiver = parent_receiver
    receiver.position()
    receiver.send("relative 15 10")
    state = receiver.observed(lambda value: value.get("pointer") == [255, 210])
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_held_key_is_neutral_after_focus_return(
    parent_receiver: Receiver,
) -> None:
    """Release while an owned sibling has focus must not stick on return."""
    receiver = parent_receiver
    code = 48 if receiver.backend == "wayland" else 5
    receiver.send("key 48 1")
    receiver.observed(lambda value: value.get("held") == [code])
    sibling = receiver.root / "unfocus"
    sibling.touch()
    receiver.observed(lambda value: value.get("focused") is False)
    receiver.send("key 48 0")
    # Wayland reports the real release at the sibling. SDL/Xwayland releases
    # held keys on focus loss; the subsequent fresh down/up below establishes
    # that the parent release was processed before focus returned.
    receiver.observed(
        lambda value: (
            value.get("held") == []
            and any(
                item.get("code" if receiver.backend == "wayland" else "scancode")
                == code
                for item in events(value, 0x301)
            )
        )
    )
    sibling.unlink()
    state = receiver.observed(lambda value: value.get("focused") is True)
    assert state["held"] == []
    prefix = len(events(state, 0x300))
    receiver.send("key 48 1")
    receiver.send("key 48 0")
    state = receiver.observed(lambda value: len(events(value, 0x300)) > prefix)
    assert state["held"] == []
    assert len(events(state, 0x300)) == prefix + 1
    assert events(state, 0x300)[-1]["mod"] == 0
    receiver.quiet(state)


@pytest.mark.runtime
def test_parent_locked_relative_motion_and_absolute_return(
    parent_receiver: Receiver,
) -> None:
    """Real child locks retain raw deltas and do not poison later absolute input."""
    receiver = parent_receiver
    receiver.position()
    lock = receiver.root / "relative"
    lock.touch()
    state = receiver.observed(lambda value: value.get("relative") is True)
    kind = 0x404 if receiver.backend == "wayland" else 0x400
    prefix = len(events(state, kind))
    receiver.send("relative 15 10")
    state = receiver.observed(lambda value: len(events(value, kind)) > prefix)
    assert [(item["xrel"], item["yrel"]) for item in events(state, kind)[prefix:]] == [
        (15, 10)
    ]
    receiver.quiet(state)
    lock.unlink()
    receiver.observed(lambda value: value.get("relative") is False)
    receiver.send("absolute 300 240")
    state = receiver.observed(lambda value: value.get("pointer") == [300, 240])
    receiver.quiet(state)
