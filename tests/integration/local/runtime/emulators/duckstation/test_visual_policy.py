"""Preserve pinned driver ordering, context preference and borrowed sessions."""

import pytest

from batocera_gow.runtime.emulators.duckstation.visual import VisualError, select_visual


class DriverDisplay:
    """Supply ordered driver responses without opening a native display."""

    def __init__(self, scenario: str = "normal") -> None:
        """Select one controlled driver outcome and retain attempted contexts."""
        self.scenario: str = scenario
        self.tried: list[tuple[int, bool, int, int]] = []
        self.closed: bool = False

    def initialize(self) -> None:
        """Leave the synthetic driver ready without allocating EGL resources."""

    def configs(self, *, es: bool) -> list[int]:
        """Return driver order with an oversized first candidate."""
        if self.scenario == "no-exact":
            return [90]
        return [40] if es else [90, 20, 30]

    def attribute(self, config: int, key: int) -> int:
        """Return native visual IDs or the candidate's component depth."""
        native_visual_attribute = 0x302E
        oversized_config = 90
        if key == native_visual_attribute:
            return {90: 0x925, 20: 0x125, 30: 0x325, 40: 0x425}[config]
        return 10 if config == oversized_config else 8

    def context_supported(
        self, config: int, *, es: bool, major: int, minor: int
    ) -> bool:
        """Record each attempt and accept desktop 4.5 or ES unless exhausted."""
        self.tried.append((config, es, major, minor))
        supported_minor = 5
        return (es or minor == supported_minor) and self.scenario != "exhausted"

    def validate(self, visual: int) -> None:
        """Reject a selected visual only for the foreign-screen scenario."""
        if self.scenario == "wrong-screen":
            message = f"Visual {visual} belongs to a different screen"
            raise VisualError(message)

    def close(self) -> None:
        """Record accidental disposal of the caller-owned driver session."""
        self.closed = True


def test_live_policy_selects_first_exact_config_not_first_or_arbitrary_depth32() -> (
    None
):
    """Prefer the first exact RGBA8 configuration and preserve version order."""
    display = DriverDisplay()
    expected_visual = 0x125
    assert select_visual(display, prefer_es=False) == expected_visual
    assert display.tried == [(20, False, 4, 6), (20, False, 4, 5)]
    assert display.closed is False


def test_live_policy_retains_existing_es_preference_and_validates_selected_screen() -> (
    None
):
    """Retain ES preference while rejecting wrong screens and exhausted contexts."""
    preferred = DriverDisplay("prefer-es")
    expected_visual = 0x425
    assert select_visual(preferred, prefer_es=True) == expected_visual
    assert preferred.tried == [(40, True, 3, 2)]
    refused = DriverDisplay("wrong-screen")
    with pytest.raises(VisualError):
        select_visual(refused, prefer_es=False)
    assert refused.closed is False
    exhausted = DriverDisplay("exhausted")
    with pytest.raises(VisualError):
        select_visual(exhausted, prefer_es=False)
    expected_attempts = 14
    assert len(exhausted.tried) == expected_attempts
    assert preferred.closed is False
    assert exhausted.closed is False


def test_live_policy_uses_driver_first_config_only_when_no_exact_rgba8_exists() -> None:
    """Fall back to driver order only when no exact RGBA8 configuration exists."""
    display = DriverDisplay("no-exact")
    expected_visual = 0x925
    assert select_visual(display, prefer_es=False) == expected_visual
    assert display.tried == [(90, False, 4, 6), (90, False, 4, 5)]
