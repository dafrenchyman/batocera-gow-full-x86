"""Native configuration refusals before any resource effect."""

import dataclasses
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from tests.integration.local.native.emulators.matrix_fixtures import matrix_config
from tests.integration.local.native.validation.coordination_fixtures import (
    config,
    execute,
)
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World


def test_retained_review_configuration_never_authorizes_native_effects(
    tmp_path: Path,
) -> None:
    """A roots-free review config cannot become a native execution grant."""
    world = World(FakeClock())
    settings = dataclasses.replace(config(), roots=None, retained_review=True)
    with pytest.raises(NativeError, match="cannot authorize session execution"):
        execute(tmp_path, world, native_config=settings)
    assert world.requests == []


def test_legacy_shipped_mrboom_admission_needs_no_external_media_roots(
    tmp_path: Path,
) -> None:
    """Allow roots-free MrBoom configuration but block Xenia before allocation."""
    settings = dataclasses.replace(
        matrix_config(), selectors=("mrboom/x11",), roots=None, mrboom_display="x11"
    )
    assert settings.roots is None
    assert settings.selectors == ("mrboom/x11",)
    world = World(FakeClock())
    xenia = dataclasses.replace(settings, selectors=("xenia/canary",))
    _, report = execute(tmp_path, world, native_config=xenia)
    row = record(sequence(report["cases"])[0])
    failure = record(row["original_failure"])
    assert row["case_id"] == "xenia/canary"
    assert row["status"] == "blocked"
    assert failure["operation"] == "case-prerequisites"
    assert failure["message"] == (
        "External media roots are required for the selected emulator"
    )
    assert record(row["cleanup"])["allocation"] == "not-started"
    assert world.effects == []


@pytest.mark.parametrize("debug", ["", "true", " 1", "1\n", "PRIVATE-POLICY"])
def test_native_debug_rejects_invalid_policy_before_effects(debug: str) -> None:
    """Direct native callers cannot defer malformed policy to application launch."""
    world = World(FakeClock())
    with pytest.raises(ValueError, match="GOW_DEBUG must be exactly 0 or 1"):
        dataclasses.replace(config(), debug=debug)
    assert world.requests == []
    assert world.effects == []


def test_native_debug_default_does_not_read_ambient_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Existing direct callers remain off even in an unrelated debug-on shell."""
    monkeypatch.setenv("GOW_DEBUG", "1")
    assert config().debug == "0"
